r"""Numerical evidence for the custom heuristic on the fixed, fully known city.

Run: .\.venv_local\Scripts\python.exe -B run_heuristic_check.py
UCS supplies an independent optimal route. Every suffix of that route is also
optimal for its complete state, so its remaining cost is an exact h-star value.
These sampled checks support, rather than replace, docs/heuristic_proof.md.
"""
import json
import random
from datetime import datetime, timezone
from math import isfinite

from src.artifacts import write_json
from src.config import make_problem, team_seed
from src.delivery import state_record
from src.heuristics import make_heuristic
from src.search import SearchLimits, plan_route


def main():
    problem = make_problem()
    print("Running UCS on the full city; tolls and fragile rules enabled...", flush=True)
    optimal = plan_route(
        problem, algorithm="ucs", measure_memory=False,
        limits=SearchLimits(max_expansions=2_000_000, max_seconds=180,
                            memory_limit_bytes=None),
    )
    print(f"UCS: {optimal.status}, cost={optimal.total_cost}, "
          f"expanded={optimal.nodes_expanded}, seconds={optimal.runtime_seconds:.3f}", flush=True)
    if optimal.status != "success":
        raise RuntimeError("UCS did not finish; no exact-cost claim can be made.")
    heuristic = make_heuristic(problem, "custom")
    terrain = make_heuristic(problem, "custom_no_protection")
    edges = [problem.transition(s, a) for s, a in zip(optimal.states, optimal.actions)]
    assert all(edge.next_state == s for edge, s in zip(edges, optimal.states[1:]))
    assert sum(edge.movement_cost for edge in edges) == optimal.total_cost
    remaining = optimal.total_cost
    admissibility = []
    for index, state in enumerate(optimal.states):
        value = heuristic(state)
        admissibility.append({
            "step": index, "state": state_record(state), "terrain_bound": terrain(state),
            "protection_bound": value - terrain(state), "h": value,
            "h_star": remaining, "passes": value <= remaining + 1e-9,
        })
        if index < len(edges):
            remaining -= edges[index].movement_cost

    # Include the complete optimal route and reproducible random walks. Deduplicate
    # full states; check every surviving outgoing transition of each sampled state.
    states = dict.fromkeys(optimal.states)
    rng = random.Random(team_seed() ^ 0xC01151)
    state = problem.initial_state()
    for index in range(2500):
        if index % 75 == 0 or problem.is_goal(state):
            state = problem.initial_state()
        states[state] = None
        outgoing = [t for t in problem.successors(state) if not problem.is_failure(t.next_state)]
        state = rng.choice(outgoing).next_state if outgoing else problem.initial_state()
    consistency = []
    for state in states:
        for edge in problem.successors(state):
            if problem.is_failure(edge.next_state):
                continue
            old, new = heuristic(state), heuristic(edge.next_state)
            if not (isfinite(old) and isfinite(new)):
                raise RuntimeError("Non-finite estimate requires separate analysis.")
            consistency.append({
                "state": state_record(state), "next_state": state_record(edge.next_state),
                "action": edge.action.direction.value, "careful": edge.action.careful,
                "h": old, "cost": edge.movement_cost, "h_next": new,
                "rhs": edge.movement_cost + new,
                "passes": old <= edge.movement_cost + new + 1e-9,
            })
    summary = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "settings": "Full known city; fixed map; tolls ON; fragile P2 ON; rival OFF; slip 0.",
        "ucs": optimal.to_dict(include_route=False),
        "admissibility_states": len(admissibility),
        "admissibility_violations": sum(not r["passes"] for r in admissibility),
        "consistency_source_states": len(states),
        "consistency_transitions": len(consistency),
        "consistency_violations": sum(not r["passes"] for r in consistency),
        "goal_h": heuristic(optimal.states[-1]),
        "scope": "Sampled numerical validation, not exhaustive proof over every state.",
    }
    path = write_json("logs/heuristic_validation.json", {
        **summary, "admissibility_rows": admissibility, "consistency_rows": consistency,
    })
    print(json.dumps(summary, indent=2))
    print(f"Saved: {path}")
    if summary["admissibility_violations"] or summary["consistency_violations"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
