"""Six original graph-search algorithms with shared results and resource limits.

Part B guide:
    _graph_search() implements BFS, UCS, Greedy, A* and optional Weighted A*.
    _depth_search() implements DLS using an explicit stack.
    plan_route() selects the algorithm; IDS repeatedly calls DLS.

The delivery problem supplies legal moves, costs and the goal test. This file
decides which state to explore next. A state includes position, delivered
parcels, toll budget and fragile health, so one cell can represent many states.
deque and heapq are queue containers; the search logic is implemented here.

Expanded means a node whose successors were enumerated; generated includes all
returned transitions (even duplicates). FIFO counters break equal heap priorities.
tracemalloc reports incremental Python allocation peaks, not total process RSS.
"""
from collections import deque
from dataclasses import asdict, dataclass, field
import heapq
from itertools import count
from math import isfinite
from time import perf_counter
import tracemalloc

from src.heuristics import make_heuristic
from src.state import Action, DeliveryState

ALGORITHMS = ("bfs", "ucs", "dls", "ids", "greedy", "astar", "weighted_astar")
HEURISTIC_ALGORITHMS = ("greedy", "astar", "weighted_astar")


@dataclass(frozen=True)
class SearchLimits:
    """Resource budgets for one planning call, including all IDS iterations."""

    max_expansions: int = 100000
    max_seconds: float = 10.0
    memory_limit_bytes: int | None = 64 * 1024 * 1024
    max_depth: int = 100

    def __post_init__(self):
        if type(self.max_expansions) is not int or self.max_expansions < 1:
            raise ValueError("max_expansions must be positive.")
        if not isfinite(self.max_seconds) or self.max_seconds <= 0:
            raise ValueError("max_seconds must be positive and finite.")
        if self.memory_limit_bytes is not None and (type(self.memory_limit_bytes) is not int or self.memory_limit_bytes < 1):
            raise ValueError("memory_limit_bytes must be positive or None.")
        if type(self.max_depth) is not int or self.max_depth < 0:
            raise ValueError("max_depth must be nonnegative.")


@dataclass
class SearchResult:
    """A route and its measurements, or a reason why search stopped."""

    status: str
    algorithm: str
    heuristic: str
    states: list[DeliveryState] = field(default_factory=list)
    actions: list[Action] = field(default_factory=list)
    total_cost: float | None = None
    toll_used: int = 0
    nodes_expanded: int = 0
    nodes_generated: int = 0
    path_cycles_skipped: int = 0
    runtime_seconds: float = 0.0
    peak_memory_bytes: int = 0
    memory_measured: bool = True
    iterations: list[dict] = field(default_factory=list)

    @property
    def solution_depth(self):
        # Depth counts actions, not movement cost: different terrain has different costs.
        return len(self.actions) if self.status == "success" else None

    def to_dict(self, include_route=True):
        # Convert states and actions into ordinary records for saved experiment logs.
        from src.delivery import state_record
        result = asdict(self)
        result["solution_depth"] = self.solution_depth
        result["states"] = [state_record(state) for state in self.states] if include_route else []
        result["actions"] = [{"direction": action.direction.value, "careful": action.careful}
                             for action in self.actions] if include_route else []
        return result


@dataclass(slots=True)
class _Node:
    """One search-tree entry; parent links let us recover the final route."""

    state: DeliveryState
    parent: object = None
    transition: object = None
    cost: float = 0.0  # g(n): accumulated cost from the starting state.
    depth: int = 0  # Number of actions from the start; the root has depth zero.


class _LimitReached(Exception):
    # Stop nested searches cleanly without misreporting a limit as "unreachable".
    pass


class _Tracker:
    """Measure work and check the time, memory and expansion budgets."""

    def __init__(self, limits, measure_memory):
        self.limits = limits
        self.started = perf_counter()
        self.expanded = self.generated = 0
        # A memory cap requires measurement even when optional profiling is disabled.
        self.measure = measure_memory or limits.memory_limit_bytes is not None
        self.owns_trace = self.measure and not tracemalloc.is_tracing()
        if self.owns_trace:
            tracemalloc.start()
        self.baseline = tracemalloc.get_traced_memory()[0] if self.measure else 0
        if self.measure:
            tracemalloc.reset_peak()

    def peak(self):
        return max(0, tracemalloc.get_traced_memory()[1] - self.baseline) if self.measure else 0

    def check(self, *, expanding=False):
        # These are stopping limits, not promises that a route will be found within them.
        if perf_counter() - self.started >= self.limits.max_seconds:
            raise _LimitReached("timeout")
        if self.limits.memory_limit_bytes is not None and self.peak() > self.limits.memory_limit_bytes:
            raise _LimitReached("memory_limit")
        if expanding and self.expanded >= self.limits.max_expansions:
            raise _LimitReached("expansion_limit")


def _graph_search(problem, initial, algorithm, heuristic, tracker, weight, max_cost, entry_penalty):
    """Share transition handling while choosing a different frontier order."""

    # A unique counter breaks equal heap priorities in insertion order and avoids
    # trying to compare _Node objects when two priorities are equal.
    serial = count()
    root = _Node(initial)
    # Track the cheapest accepted arrival at each complete delivery state.
    # Ordinary BFS instead treats membership in this dictionary as "already seen".
    best = {initial: 0.0}
    # BFS uses a first-in-first-out queue. The other algorithms use a min-heap.
    fifo = deque([root])
    heap = []
    if algorithm != "bfs":
        heapq.heappush(heap, (0.0, next(serial), root))
    tracker.generated += 1
    cost_pruned = False
    while fifo if algorithm == "bfs" else heap:
        tracker.check()
        node = fifo.popleft() if algorithm == "bfs" else heapq.heappop(heap)[2]
        # A cheaper route may have been inserted after this heap entry was created.
        if algorithm != "bfs" and node.cost > best[node.state]:
            continue
        # Test a selected node before expanding it. A goal requires all deliveries.
        if problem.is_goal(node.state):
            return "success", node
        tracker.check(expanding=True)
        transitions = problem.successors(node.state)
        # Count generated transitions even if they are later rejected as duplicates
        # or parcel failures, so the experiment records the actual work performed.
        tracker.expanded += 1
        tracker.generated += len(transitions)
        for transition in transitions:
            state = transition.next_state
            if problem.is_failure(state):
                continue
            # Terrain entry and any careful-movement surcharge contribute to g(n).
            new_cost = node.cost + transition.movement_cost
            if entry_penalty is not None:
                # Optional project extension: an extra route-exposure cost for A*.
                new_cost += entry_penalty(state)
            if max_cost is not None and new_cost > max_cost:
                cost_pruned = True
                continue
            # BFS ordinarily keeps the first (minimum-depth) visit. Under a
            # cost constraint a cheaper later arrival must also be explored.
            if algorithm == "bfs" and max_cost is None:
                if state in best:
                    continue
            elif new_cost >= best.get(state, float("inf")):
                # This arrival cannot improve the cost already recorded for this state.
                continue
            best[state] = new_cost
            child = _Node(state, node, transition, new_cost, node.depth + 1)
            if algorithm == "bfs":
                # Appending at the back and removing at the front explores by depth.
                fifo.append(child)
            else:
                # h(n) estimates remaining cost. UCS has no heuristic (h = 0).
                # UCS: g; Greedy: h; A*: g + h; Weighted A*: g + weight*h.
                # plan_route() passes weight = 1 for ordinary A*.
                h = 0.0 if algorithm == "ucs" else heuristic(state)
                priority = h if algorithm == "greedy" else new_cost + weight * h
                heapq.heappush(heap, (priority, next(serial), child))
    # An empty frontier means all allowed alternatives were exhausted. If a cost
    # cap removed branches, report that restriction rather than proving unreachable.
    return ("cost_limit" if cost_pruned else "unreachable"), None


def _depth_search(problem, initial, depth_limit, tracker, max_cost):
    """Iterative stack implementation of DLS: only the current path is marked."""
    root = _Node(initial)
    # Each stack frame holds a node and an iterator over its remaining children.
    # This reproduces recursive depth-first search without Python recursion limits.
    stack = [[root, None]]
    # Unlike a global visited set, this only rejects cycles on the active path.
    # A state may be revisited through a different branch or at a different depth.
    on_path = {initial}
    tracker.generated += 1
    cutoff = cost_pruned = False
    while stack:
        tracker.check()
        node, iterator = stack[-1]
        if iterator is None:
            # The goal test happens before the depth cutoff, so a goal exactly at
            # the allowed depth can still be accepted.
            if problem.is_goal(node.state):
                return "success", node
            tracker.check(expanding=True)
            transitions = problem.successors(node.state)
            tracker.expanded += 1
            tracker.generated += len(transitions)
            iterator = iter(transitions)
            stack[-1][1] = iterator
        transition = next(iterator, None)
        if transition is None:
            # No children remain: backtrack and allow other branches to use this state.
            on_path.remove(node.state)
            stack.pop()
            continue
        state = transition.next_state
        if state in on_path:
            tracker.path_cycles_skipped += 1
            continue
        if problem.is_failure(state):
            continue
        cost = node.cost + transition.movement_cost
        if max_cost is not None and cost > max_cost:
            cost_pruned = True
            continue
        if node.depth == depth_limit:
            # We found a viable continuation but cannot descend beyond this depth.
            # "cutoff" tells IDS that another, deeper iteration might help.
            cutoff = True
            on_path.remove(node.state)
            stack.pop()
            continue
        on_path.add(state)
        # Explore this child immediately; the parent's iterator remembers where to resume.
        stack.append([_Node(state, node, transition, cost, node.depth + 1), None])
    return ("cutoff" if cutoff else "cost_limit" if cost_pruned else "unreachable"), None


def plan_route(problem, initial_state=None, algorithm="astar", heuristic="custom", *,
               limits=None, depth_limit=None, weight=1.7, max_cost=None, measure_memory=True,
               _prepared_heuristic=None, _entry_penalty=None):
    """Run one planner and return a SearchResult for the UI or experiments.

    initial_state permits replanning after movement or a new fog observation.
    max_cost limits route cost; max_expansions limits search effort instead.
    A prepared heuristic may be reused when the simulator's planning map is unchanged.
    """

    # Validate caller settings before starting the timed search.
    if algorithm not in ALGORITHMS:
        raise ValueError(f"Unknown search algorithm: {algorithm}")
    if _entry_penalty is not None and (algorithm != "astar" or max_cost is not None):
        raise ValueError("Route exposure costs require A* without a movement-cost cap.")
    if not isfinite(weight) or weight <= 1:
        raise ValueError("Weighted A* weight must be finite and greater than one.")
    if max_cost is not None and (not isfinite(max_cost) or max_cost < 0):
        raise ValueError("max_cost must be finite and nonnegative.")
    limits = SearchLimits() if limits is None else limits
    depth_limit = limits.max_depth if depth_limit is None else depth_limit
    if type(depth_limit) is not int or depth_limit < 0:
        raise ValueError("depth_limit must be a nonnegative integer.")
    initial = problem.initial_state() if initial_state is None else initial_state
    problem.validate_state(initial)
    # Start timing before heuristic construction so its preparation cost is included.
    tracker = _Tracker(limits, measure_memory)
    tracker.path_cycles_skipped = 0
    uses_heuristic = algorithm in HEURISTIC_ALGORITHMS
    # BFS, UCS, DLS and IDS ignore the UI's heuristic selection.
    result = SearchResult("unreachable", algorithm, heuristic if uses_heuristic else "none", memory_measured=tracker.measure)
    goal = None
    try:
        h = (_prepared_heuristic if uses_heuristic and _prepared_heuristic is not None
             else make_heuristic(problem, heuristic if uses_heuristic else "zero"))
        if problem.is_failure(initial):
            result.status = "failed_state"
        elif algorithm in ("dls", "ids"):
            # DLS searches once at the chosen limit. IDS tries depths 0, 1, 2, ...
            # and starts a fresh depth-first traversal each time. The shared tracker
            # keeps cumulative work and time: budgets do not reset between depths.
            depths = [depth_limit] if algorithm == "dls" else range(depth_limit + 1)
            for depth in depths:
                before = tracker.expanded
                try:
                    status, goal = _depth_search(problem, initial, depth, tracker, max_cost)
                except _LimitReached as error:
                    result.iterations.append({"depth": depth, "expanded": tracker.expanded - before,
                                              "status": str(error)})
                    raise
                result.iterations.append({"depth": depth, "expanded": tracker.expanded - before, "status": status})
                result.status = status
                if status != "cutoff":
                    # A found goal, exhausted search or cost restriction ends deepening.
                    break
        else:
            # Only Weighted A* scales h above one; this can sacrifice optimal cost.
            multiplier = weight if algorithm == "weighted_astar" else 1.0
            result.status, goal = _graph_search(problem, initial, algorithm, h, tracker, multiplier,
                                                max_cost, _entry_penalty)
        if goal is not None:
            result.total_cost = goal.cost
            # Toll spending is a separate resource from terrain/careful movement cost.
            result.toll_used = initial.remaining_budget - goal.state.remaining_budget
            cursor = goal
            # Follow parent links from goal to start, then reverse both lists so
            # the simulator can replay the actions in their original order.
            while cursor is not None:
                result.states.append(cursor.state)
                if cursor.transition is not None:
                    result.actions.append(cursor.transition.action)
                    if _entry_penalty is not None:
                        # Report actual movement cost, excluding the optional search penalty.
                        result.total_cost -= _entry_penalty(cursor.state)
                cursor = cursor.parent
            result.states.reverse()
            result.actions.reverse()
    except _LimitReached as error:
        # Preserve "timeout", "memory_limit" or "expansion_limit" for honest reporting.
        result.status = str(error)
    finally:
        # Record effort for unsuccessful searches too; failures still use resources.
        result.nodes_expanded = tracker.expanded
        result.nodes_generated = tracker.generated
        result.path_cycles_skipped = tracker.path_cycles_skipped
        result.runtime_seconds = perf_counter() - tracker.started
        result.peak_memory_bytes = tracker.peak()
        if tracker.owns_trace:
            # Leave tracing enabled if it was started by an external caller.
            tracemalloc.stop()
    return result
