"""Build the OEL-only report draft from measured results.

Use --rerun to repeat only the cost-map and search experiments first.
This does not run the semester-project rival, slip or LLM experiments.
"""
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak,
)

from src.branding import team_stamp

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output" / "pdf" / "oel_submission"
WIDTH = A4[0] - 80
STAMP = team_stamp()


def read_json(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def ci(record, scale=1):
    if not record["n"]:
        return "N/A"
    return "{:.2f} [{:.2f}, {:.2f}]".format(
        record["mean"] * scale, record["low"] * scale, record["high"] * scale
    )


def success(record):
    return f"{record['success_rate']['count']}/{record['success_rate']['n']}"


def route_figures():
    """Generate actual, stamped route images that can replace the placeholders."""
    import numpy as np
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.colors import BoundaryNorm, ListedColormap
    from matplotlib.figure import Figure
    from matplotlib.patches import Patch
    from src.config import make_problem
    from src.search import plan_route, SearchLimits
    from src.visualize import COLORS

    problem = make_problem()
    outputs = []
    for algorithm, label in (("astar", "A*"), ("greedy", "Greedy")):
        result = plan_route(problem, algorithm=algorithm, heuristic="custom",
                            limits=SearchLimits(12000, 12, None, 65), measure_memory=False)
        if result.status != "success":
            raise RuntimeError(f"Cannot plot {label}: {result.status}")
        fig = Figure(figsize=(10.4, 6.8), facecolor="white")
        FigureCanvasAgg(fig)
        ax = fig.add_axes((0.06, 0.15, 0.62, 0.73))
        ax.imshow(problem.grid, cmap=ListedColormap(COLORS),
                  norm=BoundaryNorm(np.arange(-1.5, 4.5), 5), origin="upper")
        route = [s.position for s in result.states]
        ax.plot([p[1] for p in route], [p[0] for p in route], color="#a31e35", lw=2,
                marker=".", markersize=4, zorder=3)
        for index, (r, c) in enumerate(problem.delivery_stops, 1):
            ax.scatter(c, r, color="#123f6c", s=90, edgecolors="white", zorder=5)
            ax.annotate(f"P{index}", (c, r), xytext=(6, -10), textcoords="offset points",
                        fontsize=9, weight="bold", bbox=dict(fc="white", ec="none", alpha=.85), zorder=6)
        ax.scatter(problem.start[1], problem.start[0], marker="*", s=170,
                   color="#f9c846", edgecolors="black", zorder=7)
        for gate in problem.toll_rules.gates:
            r, c = gate.position
            ax.scatter(c, r, marker="s", s=130, facecolors="none", edgecolors="#f08212", lw=2, zorder=4)
        ax.set_xlabel("Column")
        ax.set_ylabel("Row")
        ax.set_xticks(range(0, problem.grid.shape[1], 3))
        ax.set_yticks(range(0, problem.grid.shape[0], 3))
        fig.text(.07, .95, f"{label} route on city ba0a4959", size=16, weight="bold")
        fig.text(.71, .84, f"Custom heuristic\nCost: {result.total_cost:g}\nExpanded: {result.nodes_expanded}\n"
                 f"All 5 deliveries complete\n\nFog: OFF (full information)\nTolls: ON; budget 12\nFragile P2: ON; health 3\nSlip: 0; rival: OFF",
                 size=10, va="top", linespacing=1.6)
        fig.legend([Patch(color=x) for x in COLORS], ["Blocked", "Road", "Grass", "Mud", "Ford"],
                   loc="center left", bbox_to_anchor=(.7, .28), frameon=False)
        fig.text(.5, .055, STAMP, ha="center", size=8.3)
        target = OUT / f"route_{algorithm}.png"
        fig.savefig(target, dpi=170)
        fig.clear()
        outputs.append({"algorithm": algorithm, "cost": result.total_cost,
                        "nodes_expanded": result.nodes_expanded, "file": target.name})
    (OUT / "route_plot_records.json").write_text(
        json.dumps({"team_stamp": STAMP, "routes": outputs}, indent=2), encoding="utf-8")
    return outputs


def make_pages(s, world, routes):
    cfg = s["configs"]
    custom = cfg["heuristic/astar/custom"]
    ablated = cfg["heuristic/astar/custom_no_protection"]
    full = {(x["algorithm"], x["heuristic"]): x for x in s["full_city"]}
    original = full[("astar", "custom")]
    greedy = full[("greedy", "custom")]
    bench = world["benchmark"]
    weighted = [x for x in s["weighted_suboptimal_faster_examples"]
                if x["weighted"]["runtime_seconds"] < x["astar"]["runtime_seconds"]]
    if not weighted:
        raise ValueError("No measured faster, worse weighted example; inspect new results before reporting it.")
    example = weighted[0]
    a, w = example["astar"], example["weighted"]
    n = custom["success_rate"]["n"]
    check = s["consistency"]["custom"]
    memory_ids = cfg["memory_32_kib/ids/none"]
    memory_astar = cfg["memory_32_kib/astar/custom"]

    def p(text): return ("p", text)
    def h(text): return ("h", text)
    def table(headers, rows, widths=None): return ("table", headers, rows, widths)
    def box(title, text, height): return ("box", title, text, height)

    pages = []
    pages.append([
        ("title", "Autonomous Delivery Agent:<br/>Modelling and Route Planning"),
        p("<b>CS-370 Artificial Intelligence - Open Ended Lab</b><br/>"
          "Abeera Farhan (458060), Maryam Fatima (486678), Syeda Hania Batool (462945)"),
        ("note", "EDITABLE DRAFT: apply your instructor's IEEE template, replace the marked screenshot and approval fields, and retain 4-6 pages. This preview uses saved project measurements."),
        h("Abstract"),
        p(f"We model a delivery agent in the CMS-generated city ba0a4959 and compare six from-scratch search algorithms. "
          "The model includes partial observation through fog, a limited toll budget and a proposed fragile-parcel rule. "
          "Our heuristic combines a relaxed terrain route with a lower bound on protective movement. "
          f"On {n} seeded small scenarios, custom A* solved {success(custom)} cases with mean cost "
          f"{custom['total_cost']['mean']:.2f} and {custom['nodes_expanded']['mean']:.2f} expanded nodes. "
          "These comparisons use full information to isolate search performance; the fog interface is demonstrated separately. "
          "The report also examines inadmissibility, memory limits and a heuristic ablation."),
        h("I. Instance and task scope"),
        p("The generated city has 28 x 28 cells, 141 obstacles (17.98%) and depot (4,3). "
          "Stops are P1 (3,0), P2 (1,16), P3 (1,11), P4 (9,9) and P5 (11,5), using zero-based (row,column) coordinates. "
          "Road, grass, mud and ford entry costs are 2, 6, 7 and 9 respectively. "
          "The task finishes when all five parcels are delivered; returning to the depot is not required. "
          "This report covers OEL Parts A-C [1]. LLM integration, movement slips and the rival extension belong to the separate project scope."),
        h("A. Assigned and proposed twists"),
        p("<b>Fog:</b> the agent senses a Manhattan-radius-2 area and retains observed cells. Unknown cells are represented separately and estimated optimistically during planning; newly seen terrain can trigger replanning. "
          "<b>Tolls:</b> initial budget 12; entering gate (3,3) costs 3 budget units and gate (5,3) costs 2. Each entry is charged. "
          "<b>Proposed fragile parcel:</b> P2 starts with health 3. Before delivery, normal mud/ford entry loses one health; a careful action adds 3 movement-cost units and prevents that damage. Health zero is failure. "
          "<b>[Insert instructor approval date/reference for the third twist; approval is not established by the saved results.]</b>"),
        h("B. PEAS description"),
        table(["Element", "Application to this city"], [
            ["Performance", "Complete all deliveries with an intact P2 and nonnegative toll budget; minimise terrain plus careful-movement cost. Also measure expansions, runtime and memory."],
            ["Environment", "Grid streets with four terrain types, blocked cells, depot, five stops, limited-view fog and charged toll gates."],
            ["Actuators", "Move up/down/left/right; choose normal or careful movement. Entering a stop delivers its parcel when valid."],
            ["Sensors", "Current position, local fog observation and retained map, delivered set, remaining toll budget and fragile health."],
        ], [.16, .84]),
        h("C. Environment classification"),
        p("<b>Partially observable</b> because fog hides terrain; <b>deterministic</b> with slips disabled, since a true state and action determine the next state; "
          "<b>sequential</b> because moves consume budget and health; <b>static</b> terrain because no exogenous changes occur in this OEL setting; "
          "<b>discrete</b> cells, actions and resources; and <b>single-agent</b> with the rival disabled. Changing knowledge does not itself make the physical world dynamic."),
    ])
    pages.append([
        h("II. Agent and search formulation"),
        p("A model-based, goal-directed agent is suitable: retained observations support decisions under fog, the goal is complete delivery, and search chooses a low-cost feasible route. "
          "A simple reflex rule such as 'move toward the parcel normally' ignores resource history. For example, on an actual feasible route, the agent reaches (1,3) with P1 delivered, budget 9 and P2 health 1. "
          "Moving right normally into mud at (1,4) breaks P2, whereas careful movement preserves health and adds a surcharge. Identical local terrain can require different actions depending on health and delivery history."),
        p("For a fixed planning map, define state <b>s = (x, D, B, H)</b>: position x, delivered-stop set D, remaining toll budget B and fragile health H. "
          "Initial state uses the depot, any deliveries at that cell, budget 12 and health 3. Legal actions are four cardinal moves, with normal/careful variants where supported. "
          "No wrapping, obstacle entry or unaffordable gate entry is allowed. A transition updates position, delivery flags, toll budget and health. "
          "Step cost is destination-terrain cost plus any careful surcharge. Toll money constrains feasibility and is not added again to the movement objective. "
          "The goal requires every stop delivered without parcel failure. This is one delivery search problem, rather than independent point-to-point routes. "
          "Under fog, the retained observation map is additional agent memory outside the static search tuple; each replan uses its current provisional map."),
        table(["Algorithm", "Selection rule and implication"], [
            ["BFS", "FIFO frontier; minimises number of steps with equal step costs, but the terrain costs here are unequal."],
            ["UCS", "Lowest accumulated cost g; an optimal-cost reference when allowed to finish."],
            ["DLS", "Depth-first exploration up to a specified depth; may cut off or exhaust the expansion budget."],
            ["IDS", "Repeats DLS with growing depth limits; keeps little path memory but repeats work."],
            ["Greedy", "Lowest estimate h; can find a route quickly without optimal-cost assurance."],
            ["A*", "Lowest g+h; the proposed admissible heuristic guides cost-optimal search on the fixed map."],
        ], [.16, .84]),
        h("III. Proposed terrain-and-protection heuristic"),
        p("Let U be the undelivered stops and c_min the cheapest legal terrain cost. For each stop p_i, define premium q_i = c(p_i)-c_min. "
          "Create a relaxed map that reduces entry cost at delivery cells to c_min and ignores toll-budget and fragile constraints. "
          "Let d(x,y) be shortest directed entry cost in that map. Reverse Dijkstra from each stop provides these distances; a subset dynamic program minimises the visit order."),
        p("<b>h_terrain(x,U) = min over orders (i1,...,ik) of U {d(x,p_i1) + sum d(p_ij,p_i(j+1))} + sum q_i.</b><br/>"
          "For U empty this is zero. With k stops, the order dynamic program uses O(k 2^k) states and O(k^2 2^k) work; map distances use O(kV) storage."),
        p("Before fragile delivery, let Q(x) be the fewest rough entries needed to reach P2, computed by a reverse 0-1 search. "
          "Let a = floor((H-1)/damage). At most a rough entries can be unprotected while health remains positive. "
          "<b>h_protect = careful_surcharge x max(0, Q(x)-a)</b>, and zero after P2 is delivered. "
          "The proposed estimate is <b>h = h_terrain + h_protect</b> [3]."),
        h("A. Admissibility and consistency"),
        p("Split any feasible completion at first deliveries. Each segment costs at least its relaxed distance. Minimising over all stop orders cannot increase that lower bound. "
          "Each remaining stop must be entered once, so its removed premium can be added once. The protection term counts only unavoidable careful surcharges. "
          "The two terms bound separate terrain and protection costs; hence their sum never exceeds a feasible completion cost. Ignoring toll constraints only enlarges the feasible route set."),
        p("For a legal successor, prefix its relaxed covering walk with the current edge. This yields the terrain consistency inequality, with a newly delivered stop's premium paid by the actual edge. "
          "Also Q(x) <= rough_entry + Q(x'). A normal rough move reduces the unprotected allowance; a careful rough move can reduce required protection by at most one and pays its surcharge. "
          "Together h(s) <= cost(s,a) + h(s'). This applies to surviving transitions on a fixed planning graph; fog updates create a new graph. "
          f"The sampled check evaluated {check['checked']:,} transitions with {check['violations']} violations, supporting but not replacing the proof."),
    ])
    alg_rows = []
    for label, key in [("BFS", "algorithm/bfs/none"), ("UCS", "algorithm/ucs/none"),
                       ("DLS", "algorithm/dls/none"), ("IDS", "algorithm/ids/none"),
                       ("Greedy", "algorithm/greedy/custom"), ("A* custom", "heuristic/astar/custom")]:
        c = cfg[key]
        alg_rows.append([label, success(c), ci(c["total_cost"]), ci(c["nodes_expanded"]),
                         ci(c["runtime_seconds"], 1000), ci(c["peak_memory_bytes"], 1/1024)])
    pages.append([
        h("IV. Experimental method"),
        p(f"We compare the original 28 x 28 city and {n} additional CMS-seeded scenarios [2]. "
          "The additional scenarios are connected 5 x 5 crops of the original terrain with a random depot and three stops, one toll gate, budget 8 and fragile health sampled from 1, 2 or 3. "
          "A SHA-256-derived team seed plus scenario index makes their generation reproducible. These are controlled small variants, not 30 independent full-sized generated cities."),
        p("All six algorithms receive the same full-information scenarios with toll and fragile constraints enabled; fog, slips and the rival are excluded from the static search comparison. "
          "This isolates search performance and does not measure end-to-end fog exploration. Small-case limits are 3,000 expansions, 12 seconds, 64 MiB tracked memory and DLS/IDS depth 16. "
          "The original city uses 12,000 expansions and depth 65 with the same time and memory limits. A separate memory study uses 32 KiB."),
        p("Expanded nodes are states whose successors were enumerated. Runtime covers planner work, including heuristic construction. Peak memory is incremental Python allocation measured with tracemalloc, not total process RAM. "
          "For each metric we report mean and 95% Student-t confidence interval, mean +/- t(0.975,n-1) x sample_sd/sqrt(n). "
          "Cost is summarised only over solved cases; expansions, time and memory include all attempts. Thus low IDS/DLS cost does not mean they found cheaper routes on the same completed sample. "
          "Timings depend on hardware and should be regenerated on the submission laptop."),
        h("A. Vectorised cost-map construction"),
        p(f"NumPy and the Python-loop implementation produced equal maps at all 784 cells. Across {bench['rounds']} rounds of "
          f"{bench['repeats_per_round']:,} calls, median NumPy time was {bench['numpy_median_seconds']*1e6:.3f} microseconds/call "
          f"versus {bench['loop_median_seconds']*1e6:.3f} for the loop, a measured {bench['speedup']:.2f}x speedup. "
          "Both timings include equivalent validation. These are batch medians, distinct from the across-scenario means below."),
        h(f"B. Six algorithms across {n} scenarios"),
        ("caption", "TABLE I. Mean [95% CI]. Time in milliseconds; memory in KiB. Cost sample size equals the solved count."),
        table(["Algorithm", "Solved", "Cost", "Expanded", "Time (ms)", "Memory (KiB)"], alg_rows,
              [.13, .075, .185, .235, .185, .19]),
        p("UCS and custom A* have the same mean solution cost on the paired completed sample, while A* expands far fewer states. "
          "Greedy uses fewer expansions than A* but accepts higher average cost. BFS solves the small cases but is not cost-optimal because terrain costs vary. "
          "DLS and IDS often reach the expansion cap before a solution; capped attempts remain in the effort statistics."),
        h("C. Original-city comparison"),
        ("caption", "TABLE II. One original-city run per algorithm; no across-scenario CI applies to this single case. A dash means no solution within the cap."),
        table(["Algorithm", "Status", "Cost", "Expanded", "Time (ms)", "Memory (KiB)"], [
            [label, "Solved" if full[(alg, heur)]["status"] == "success" else full[(alg, heur)]["status"].replace("_", " "),
             "-" if full[(alg, heur)]["total_cost"] is None else f"{full[(alg, heur)]['total_cost']:g}",
             str(full[(alg, heur)]["nodes_expanded"]),
             f"{full[(alg, heur)]['runtime_seconds']*1000:.2f}",
             f"{full[(alg, heur)]['peak_memory_bytes']/1024:.2f}"]
            for label, alg, heur in [("BFS","bfs","none"),("UCS","ucs","none"),("DLS","dls","none"),
                                      ("IDS","ids","none"),("Greedy","greedy","custom"),("A* custom","astar","custom")]
        ], [.14, .22, .10, .15, .18, .21]),
        p(f"On ba0a4959, custom A* returns cost {original['total_cost']:g} after {original['nodes_expanded']} expansions; "
          f"Greedy returns cost {greedy['total_cost']:g} after {greedy['nodes_expanded']} expansions. "
          "BFS, UCS, DLS and IDS hit the 12,000-expansion cap without a solution in the saved run. A* with Manhattan, farthest-stop and MST baselines also reaches that cap. "
          "These outcomes demonstrate the effect of resource limits; they do not establish that those algorithms can never solve the city. "
          "The complete per-algorithm original-city measurements are retained in results/tables/search_full_city.csv."),
        ("note", "Submission machine: [record CPU, RAM, operating system and Python version when you rerun]. Saved timings describe the earlier benchmark; do not label them as new measurements until rerun."),
    ])
    heur_rows = []
    for label, name in [("Nearest Manhattan", "manhattan"), ("Farthest stop", "farthest"),
                        ("Manhattan MST", "mst"), ("Terrain only", "custom_no_protection"), ("Terrain + protection", "custom")]:
        c = cfg[f"heuristic/astar/{name}"]
        heur_rows.append([label, ci(c["nodes_expanded"]), ci(c["runtime_seconds"], 1000),
                          ci(c["peak_memory_bytes"], 1/1024)])
    pages.append([
        h("V. Heuristic comparisons and ablation"),
        p("Nearest Manhattan uses c_min times the distance to the nearest undelivered stop; farthest-stop uses the maximum distance. "
          "The MST baseline adds the nearest connection to a Manhattan minimum spanning tree over remaining stops. "
          "The terrain-only ablation removes h_protect but retains the relaxed terrain route. "
          f"All five A* variants solve {n}/{n} small cases; each has cost {ci(custom['total_cost'])}, so the cost is shared by every row of Table III."),
        ("caption", "TABLE III. A* heuristic comparison. Entries are mean [95% CI] over the same scenarios."),
        table(["Heuristic", "Expanded", "Time (ms)", "Memory (KiB)"], heur_rows, [.25, .27, .24, .24]),
        p(f"The full heuristic expands {custom['nodes_expanded']['mean']:.2f} nodes on average versus "
          f"{ablated['nodes_expanded']['mean']:.2f} for terrain alone. The paired saving is {ci(s['ablation_expansions_saved'])} nodes. "
          "Its confidence interval includes zero, so these small scenarios do not establish a clear average expansion benefit from the protection component. "
          f"On the original city it reduces expansions from {full[('astar','custom_no_protection')]['nodes_expanded']} to {original['nodes_expanded']}, "
          "but extra heuristic work can increase runtime. Reduced expansions and reduced elapsed time should therefore be assessed separately."),
        h("A. Faster inadmissible heuristic with a worse plan"),
        p(f"Weighted A* uses f = g + {example.get('weight', 2.5):g}h. Scaling an admissible estimate above one can overestimate remaining cost. "
          f"In saved scenario {a['case']}, A* finds cost {a['total_cost']:g} with {a['nodes_expanded']} expansions in {a['runtime_seconds']*1000:.3f} ms; "
          f"weighted A* finds cost {w['total_cost']:g} with {w['nodes_expanded']} expansions in {w['runtime_seconds']*1000:.3f} ms. "
          f"The measured cost gap is 100 x ({w['total_cost']:g}-{a['total_cost']:g})/{a['total_cost']:g} = {example['gap_pct']:.2f}%. "
          "This is a specific observed speed-quality tradeoff, not a claim that weighted search is always faster. "
          "The example's scenario and routes are retained with the raw summary."),
        h("B. IDS and A* under a memory limit"),
        ("caption", "TABLE IV. Limit: 32 KiB tracked Python allocation. Mean [95% CI]; cost uses successful cases only."),
        table(["Method", "Solved", "Cost", "Time (ms)", "Memory (KiB)"], [
            [label, success(cfg[key]), ci(cfg[key]["total_cost"]), ci(cfg[key]["runtime_seconds"], 1000),
             ci(cfg[key]["peak_memory_bytes"], 1/1024)]
            for label, key in [("IDS", "memory_32_kib/ids/none"), ("A* custom", "memory_32_kib/astar/custom")]
        ], [.16, .09, .25, .25, .25]),
        p(f"IDS retains less memory but repeats depth-limited exploration. In the saved run, {memory_ids['outcomes'].get('expansion_limit', 0)} IDS attempts reached the expansion cap. "
          f"Custom A* solved {memory_astar['outcomes'].get('success', 0)} cases and {memory_astar['outcomes'].get('memory_limit', 0)} reached the memory limit. The observed tradeoff is lower path-storage cost for IDS versus more repeated work; "
          "memory efficiency alone did not produce better completion rates. This limit is an instrumented allocation cap checked during search, not an operating-system RAM quota."),
    ])
    pages.append([
        h("VI. Route visualisation on the original city"),
        p("Figures 1 and 2 compare the same original city with tolls and fragile handling enabled, full information (fog off), zero slip and no rival. "
          "Use the initial planner's cost and route for this comparison. The later replay's executed cost can differ if the controller replans."),
        box("INSERT FIGURE 1: A* ROUTE", "Paste the A* / Custom route screenshot here. Show the route, planner name, initial cost and full team stamp. "
            "Alternatively insert the generated route_astar.png supplied beside this draft. Capture settings are in the separate checklist.", 190),
        ("caption", f"Fig. 1. A* with the proposed heuristic on ba0a4959. Saved original-city result: movement cost {original['total_cost']:g}, "
         f"{original['nodes_expanded']} expansions. Full-information baseline; toll and fragile constraints enabled."),
        box("INSERT FIGURE 2: GREEDY ROUTE", "Paste the Greedy / Custom route screenshot here using identical settings. "
            "Include the route, initial cost and full team stamp. Alternatively insert the generated route_greedy.png.", 190),
        ("caption", f"Fig. 2. Greedy best-first search with the proposed heuristic on the same city. Saved result: movement cost "
         f"{greedy['total_cost']:g}, {greedy['nodes_expanded']} expansions."),
        p(f"The saved Greedy route costs {greedy['total_cost']-original['total_cost']:g} more than A*, "
          f"a {100*(greedy['total_cost']/original['total_cost']-1):.2f}% increase. Greedy selects by estimated remaining cost alone, "
          "whereas A* balances the estimate against cost already spent. Keep map and rules identical when producing replacement figures."),
    ])
    pages.append([
        h("VII. Fog and twist demonstration"),
        p("The assigned fog rule changes the agent's available planning map, and the toll rule changes feasible transitions and budget state. "
          "Fragile health and careful actions affect survival and movement cost. These rules are implemented in the model rather than only being drawn on the interface."),
        box("INSERT FIGURE 3: FOG OBSERVATION (SUPPORTING EVIDENCE)",
            "Enable Fog, keep Tolls and Fragile on, set Slip to 0 and turn Interceptor off. Capture an early replay frame with hidden cells and the team stamp. "
            "This screenshot supports the assigned-twist explanation; the two route figures are the explicit visualisation requirement.", 110),
        ("caption", "Fig. 3. [After capture, identify the frame/step and explain newly observed versus still hidden terrain. Report the actual delivery, health and budget values visible in your run.]"),
        p("Fog demonstration outcome: <b>[After running, insert actual status, completed deliveries, remaining budget and fragile health. "
          "If the run fails, report the failure and cause; do not substitute full-information benchmark success.]</b>"),
        h("VIII. Reproducibility and viva readiness"),
        p("From the project directory, the following command reruns the OEL cost-map and search experiments, rebuilds the measured report tables, "
          "and generates both route-image files. It avoids the unrelated semester-project experiments. run_all.py calls this script, so python run_all.py --rerun is the single OEL command."),
        ("code", r".\.venv_local\Scripts\python.exe run_oel_report.py --rerun"),
        p("Without --rerun, the same entry point rebuilds the draft from the saved measurements. The generated route PNGs can be inserted directly; "
          "UI screenshots are manually captured equivalents using the documented settings. Raw trial tables, scenario manifests and summaries remain under results/. "
          "All report pages and generated plots carry the full team stamp. The submission also includes source code, README and requirements.txt."),
        p("For the viva, every member should explain the state, transitions, all six algorithms and the heuristic proof. "
          "Practise changing one valid stop location or twist setting and rerunning the affected demonstration within about five minutes. "
          "Record an actual timed attempt before claiming this target has been met."),
        h("IX. Limitations and conclusion"),
        p("The search measurements use small full-information variants and capped original-city runs; they are not a complete evaluation of online fog navigation. "
          "Cost averages for algorithms with failures cover different solved subsets. Confidence intervals describe variability over the retained scenarios and do not remove hardware or scenario-selection effects. "
          "The protection ablation has an uncertain average benefit on the small sample, and its extra computation can cost time."),
        p("Within this controlled setting, the terrain-aware heuristic substantially reduces search effort while matching UCS solution cost on completed small cases. "
          "The weighted example demonstrates a measurable cost penalty for faster heuristic search, while the memory study shows why low memory use can coexist with poor completion under an expansion cap. "
          "Final submission requires inserted figures, verified third-twist approval and a completed parameter-change rehearsal."),
        h("References"),
        p("[1] CS-370 Artificial Intelligence, <i>Open Ended Lab: Autonomous Delivery Agent - Modelling and Route Planning</i>, supplied assignment, pp. 1-3.<br/>"
          "[2] Group implementation and retained experiment data: src/search.py, src/experiments.py, src/scenarios.py, results/logs/search_summary.json, "
          "results/logs/world_benchmark.json and results/tables/search_trials.csv.<br/>"
          "[3] Group heuristic implementation and proof: src/heuristics.py and docs/heuristic_proof.md."),
    ])
    return pages


CSS = """
body {font-family:'Times New Roman',serif; color:#111; max-width:900px; margin:30px auto; padding:0 25px; font-size:11pt; line-height:1.22}
h1 {font-size:21pt; text-align:center} h2 {font-size:13pt; margin-top:16px; margin-bottom:6px}
p {margin:7px 0} table {border-collapse:collapse; width:100%; margin:8px 0; font-size:9.5pt}
th,td {border:1px solid #bbb; padding:6px; vertical-align:top} th {background:#eee; text-align:left}
.stamp {text-align:center; font-size:8pt; margin-top:18px} .note {font-style:italic; font-size:9pt}
.caption {font-size:9pt} .placeholder {border:1px dashed #777; background:#f8f8f8; padding:16px; margin-top:12px; box-sizing:border-box}
.placeholder p {max-width:650px} code,pre {font:9pt Consolas,monospace; white-space:pre-wrap; overflow-wrap:anywhere}
.page {margin-bottom:35px; border-bottom:1px solid #ddd; padding-bottom:15px}
@media print {body{margin:0;max-width:none;padding:0} .page{break-after:page;border:0} .page:last-child{break-after:auto} }
"""


def html_document(pages, title):
    chunks = [f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title><style>{CSS}</style></head><body>']
    for page in pages:
        chunks.append('<section class="page">')
        for block in page:
            kind = block[0]
            if kind in ("title", "h", "p", "note", "caption"):
                tag = "h1" if kind == "title" else "h2" if kind == "h" else "p"
                chunks.append(f'<{tag} class="{kind}">{block[1]}</{tag}>')
            elif kind == "code":
                chunks.append(f'<pre>{html.escape(block[1])}</pre>')
            elif kind == "table":
                chunks.append('<table><thead><tr>'+''.join(f'<th>{x}</th>' for x in block[1])+'</tr></thead><tbody>')
                chunks.extend('<tr>'+''.join(f'<td>{html.escape(str(x))}</td>' for x in row)+'</tr>' for row in block[2])
                chunks.append('</tbody></table>')
            elif kind == "box":
                chunks.append(f'<div class="placeholder" style="min-height:{block[3]}pt"><b>{block[1]}</b><p>{block[2]}</p></div>')
        chunks.append(f'<p class="stamp">{html.escape(STAMP)}</p></section>')
    chunks.append('</body></html>')
    return ''.join(chunks)


def pdf_document(pages, path, title):
    normal = ParagraphStyle("body", fontName="Times-Roman", fontSize=9.4, leading=11.5, spaceAfter=6)
    heading = ParagraphStyle("heading", parent=normal, fontName="Times-Bold", fontSize=11.5, leading=13.5, spaceBefore=6, spaceAfter=5, keepWithNext=True)
    title_style = ParagraphStyle("title", parent=normal, fontName="Times-Bold", fontSize=18, leading=21, alignment=1, spaceAfter=9)
    small = ParagraphStyle("small", parent=normal, fontSize=8.2, leading=10, spaceAfter=5)
    cell = ParagraphStyle("cell", parent=normal, fontSize=8, leading=10, spaceAfter=0)
    mono = ParagraphStyle("code", parent=normal, fontName="Courier", fontSize=8, leading=10, spaceBefore=4, spaceAfter=8)
    story = []
    for page_index, page in enumerate(pages):
        if page_index: story.append(PageBreak())
        for block in page:
            kind = block[0]
            if kind in ("title", "h", "p", "note", "caption", "code"):
                style = {"title":title_style, "h":heading, "p":normal,"note":small,"caption":small,"code":mono}[kind]
                text = html.escape(block[1]).replace("\n", "<br/>") if kind == "code" else block[1]
                story.append(Paragraph(text, style))
            elif kind == "table":
                heads, rows, ratios = block[1:]
                widths = [WIDTH*r for r in ratios] if ratios else [WIDTH/len(heads)]*len(heads)
                data = [[Paragraph(f'<b>{html.escape(str(x))}</b>', cell) for x in heads]]
                data.extend([Paragraph(html.escape(str(x)), cell) for x in row] for row in rows)
                t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
                t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor('#eeeeee')),
                    ("GRID",(0,0),(-1,-1),.35,colors.HexColor('#bbbbbb')),
                    ("VALIGN",(0,0),(-1,-1),"TOP"), ("LEFTPADDING",(0,0),(-1,-1),5),
                    ("RIGHTPADDING",(0,0),(-1,-1),5), ("TOPPADDING",(0,0),(-1,-1),5),
                    ("BOTTOMPADDING",(0,0),(-1,-1),5)]))
                story.extend([t, Spacer(1,7)])
            elif kind == "box":
                content = Paragraph(f'<b>{block[1]}</b><br/><br/>{block[2]}', normal)
                t=Table([[content]], colWidths=[WIDTH], rowHeights=[block[3]])
                t.setStyle(TableStyle([("BOX",(0,0),(-1,-1),.7,colors.grey),
                    ("BACKGROUND",(0,0),(-1,-1),colors.HexColor('#f8f8f8')),
                    ("VALIGN",(0,0),(-1,-1),"TOP"), ("TOPPADDING",(0,0),(-1,-1),14),
                    ("LEFTPADDING",(0,0),(-1,-1),14), ("RIGHTPADDING",(0,0),(-1,-1),14)]))
                story.extend([Spacer(1,5),t,Spacer(1,6)])
    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Times-Roman",7)
        canvas.drawCentredString(A4[0]/2,27,STAMP)
        canvas.drawRightString(A4[0]-40,15,str(doc.page))
        canvas.restoreState()
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=40, rightMargin=40,
                            topMargin=35, bottomMargin=42, title=title, author=STAMP)
    doc.build(story,onFirstPage=footer,onLaterPages=footer)


def capture_guide():
    command = r'.\.venv_local\Scripts\python.exe'
    return [[
        ("title", "OEL completion and screenshot checklist"),
        ("p", "Your current PDF calls this assessment OEL. This checklist covers that assessment only. You do not need an LLM, Ollama, Grok or a paid API to complete it."),
        ("h", "1. Understand what you must submit"),
        ("p", "<b>Part A:</b> NumPy cost map versus loop timing; PEAS; justified environment classification; agent type with an actual-city reflex failure example.<br/>"
         "<b>Part B:</b> BFS, UCS, DLS, IDS, Greedy and A* from scratch; one delivery-state model; own admissible heuristic and consistency check; at least two baselines; a faster inadmissible example with a cost gap; IDS versus A* under a memory cap.<br/>"
         "<b>Part C:</b> original instance plus at least 20 CMS-seeded random scenarios; means and 95% CIs for cost, expansions, runtime and peak memory; two algorithm routes; one ablation; one reproduction command.<br/>"
         "<b>Deliver:</b> source with README, requirements and run_all.py; 4-6 IEEE-format report pages; individual viva and live parameter change. Every output must show full names and CMS IDs."),
        ("h", "2. What is already present and what remains"),
        ("table", ["Already present in this workspace", "Your remaining action"], [
            ["Generated 28x28 city, NumPy/loop comparison, six search algorithms, toll and fragile state, fog memory, custom heuristic and proof.", "Read and understand them. Confirm that the instructor approved your proposed fragile-parcel twist and that it meets the group's uniqueness requirement."],
            ["Original-city comparisons and 30 seeded 5x5 scenarios, confidence intervals, consistency checks, weighted example and memory/ablation results.", "Rerun on the laptop used for submission if you need fresh timing. Be clear that the 30 extra cases are small crops and the search benchmark is full-information."],
            ["OEL-only editable report draft, PDF preview and two generated route images.", "Paste two route images or matching screenshots, add the supporting fog screenshot and actual observation, fill machine/approval fields, then apply IEEE format."],
            ["UI supports changing a stop and replaying a plan.", "Rehearse an actual change in under about five minutes and make sure every member can explain every submitted line."],
        ], [.5,.5]),
        ("h", "3. Open the project and check Python"),
        ("p", "Use PowerShell. On this laptop the working environment is .venv_local; the copied .venv points to another member's machine. You do not need to activate the environment."),
        ("code", 'Set-Location "C:\\Users\\HP\\Desktop\\AutonomousDeliveryOEL"\n'+command+' --version\n'+command+' -m pip check'),
        ("h", "4. Rebuild the report or rerun the OEL measurements"),
        ("p", "Quick rebuild uses the existing measured results and regenerates the two route plots:"),
        ("code", command+' run_oel_report.py'),
        ("p", "For fresh measurements on this laptop, use the one command below. It overwrites the existing OEL experiment summaries/tables and refreshes the draft, so back up edited copies of the report first. It may take several minutes; an unchanged terminal while the scenario loop runs does not itself mean failure."),
        ("code", command+' run_oel_report.py --rerun'),
        ("p", "The output folder is output/pdf/oel_submission. The script does not run project-only rival/slip experiments. run_all.py calls this script; the semester-project rival/slip sections and the broader report moved to run_project.py."),
    ],[
        ("h", "5. Capture the two required route figures"),
        ("code", command+' -m src.ui'),
        ("p", "Set <b>Algorithm = A*</b>, <b>Heuristic = Custom</b>, <b>Policy = One-turn forecast</b>, <b>Slip = 0</b>, <b>Fog OFF</b>, "
         "<b>Tolls ON</b>, <b>Fragile ON (P2)</b>, <b>Interceptor OFF</b>, <b>Seed = 8</b>, <b>Max states = 12000</b>, <b>Search time = 12</b>, "
         "and leave <b>Move stop</b> empty. Use the original city and default budget 12 / fragile health 3. The policy must be selected explicitly because the interface can load a project experiment's saved policy."),
        ("p", "Click <b>Plan and run route</b>. Capture the map and <b>initial planner</b> information, including the algorithm, route cost and full team stamp. "
         "If replay has obscured the original plan, use the initial frame or use the generated route image. Saved baseline A* cost is 198 with 237 expansions. "
         "Use Win+Shift+S to capture the relevant area and paste it into <b>Figure 1</b>. Keep names/CMS IDs readable."),
        ("p", "Change only <b>Algorithm = Greedy</b>, keep <b>Custom</b> and the same controls, then plan again. Capture the same area for <b>Figure 2</b>. "
         "Saved Greedy baseline cost is 226 with 47 expansions. Do not compare the replay's later executed cost with the initial planner cost. "
         "If your settings or outputs differ, use your actual values and update the matching caption; do not type the saved numbers over a different screenshot."),
        ("p", "<b>Easy alternative:</b> insert route_astar.png and route_greedy.png from the output folder directly. They are actual generated route plots with the team stamp, not simulated screenshots, and meet the route-visualisation requirement. "
         "No external image service or payment is needed."),
        ("h", "6. Capture supporting fog evidence"),
        ("p", "Return to A* / Custom. Turn <b>Fog ON</b>; keep tolls and fragile on, slip zero, interceptor off and One-turn forecast selected. Plan and replay. "
         "Capture an early frame where hidden cells are visible for <b>Figure 3</b>. In its caption, record the actual step, observed area and hidden area. "
         "Fill the report's outcome placeholder using actual status, deliveries, budget and health. Fog navigation is a separate experiment from the full-information route comparison; its cost need not be 198. "
         "A fog failure should be recorded and investigated, not replaced with a successful full-information screenshot."),
        ("h", "7. Optional evidence to keep for the viva"),
        ("p", "For a stamped console showing equal cost maps and timings, run:"),
        ("code", command+' -m src.world'),
        ("p", "This updates world_benchmark.json; rebuild the draft afterward if you want its NumPy timing paragraph to use the new measurement. "
         "A console screenshot is supporting evidence, not a substitute for the report's numeric tables. Extra screenshots can go in a separate viva folder to keep the report within 4-6 pages."),
        ("h", "8. Practise the parameter-change viva"),
        ("p", "Start a timer. With the OEL controls set, enter <b>2,1,15</b> in Move stop (numeric stop ID, row, column), then plan again. "
         "Confirm that the destination moved and inspect the new path/status. Record actual elapsed time. Clear the field before capturing original-city figures. "
         "Do not overwrite the supplied instance.json just to take screenshots. Be ready to explain why a changed stop can alter the heuristic, route cost and required careful moves."),
    ],[
        ("h", "9. Edit and submit the report"),
        ("p", "Open oel_report_draft.html in a browser to read it. To edit in Word, use Word's File > Open and select the HTML file, or copy its contents into your teacher's IEEE template. "
         "Save your working document as a new .docx so rebuilding cannot overwrite your edits. The provided PDF is a checked six-page preview, not a final IEEE-formatted submission."),
        ("p", "Replace all three figure placeholders (the third is supporting evidence), fill the instructor-approval and machine-details fields, and replace the fog-outcome placeholder with your observation. "
         "Remove draft instructions after completing them. Keep the abstract, PEAS, environment, state model, heuristic proof, all required result comparisons, limitations and references. "
         "Use tables as editable text instead of screenshots of tables. Preserve the full team identification on each figure and output."),
        ("p", "A workable IEEE allocation is: modelling and PEAS; state/algorithms and heuristic proof; experiment method and algorithm results; heuristic/memory/ablation analysis; route figures; fog evidence and conclusion. "
         "The final layout must stay within 4-6 pages. Keep the full trial CSVs in the source package rather than pasting every trial row into the report."),
        ("h", "10. Running on a friend's laptop"),
        ("p", "Copy the project source, config, team.json, instance.json, grid file, results and this new report script. Do not reuse either copied virtual environment. "
         "Install Python with tkinter support, open PowerShell in the copied project folder, then create a fresh environment. Python 3.14 is the version used by the current working environment; dependency installation needs internet access."),
        ("code", 'py -3.14 -m venv .venv_local\n'+command+' -m pip install -r requirements.txt\n'+command+' -m pip check\n'+command+' -m src.ui'),
        ("p", "To reproduce the report on that laptop, run the same run_oel_report.py --rerun command. No API key is required for the OEL. "
         "If py -3.14 is unavailable, install that Python version first and reopen PowerShell. Installing dependencies is a one-time setup; the OEL experiments themselves use local computation."),
        ("h", "Final submission check"),
        ("p", "[ ] Instructor approval for fragile twist recorded.<br/>"
         "[ ] Team names and CMS IDs correct on all outputs.<br/>"
         "[ ] Original city and extra-scenario method clearly distinguished.<br/>"
         "[ ] Cost, expansions, time and memory include 95% intervals and solved counts.<br/>"
         "[ ] Two algorithms' routes inserted and settings matched.<br/>"
         "[ ] Fog evidence and actual outcome recorded; draft placeholders removed.<br/>"
         "[ ] Report formatted in IEEE style, 4-6 pages.<br/>"
         "[ ] Source, README, requirements, run_all.py and run_oel_report.py included.<br/>"
         "[ ] One-command reproduction checked on the submission machine.<br/>"
         "[ ] Each member practised the explanation and timed live change."),
    ]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rerun", action="store_true", help="Regenerate OEL measurements before rebuilding.")
    args = parser.parse_args()
    print(STAMP, flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    if args.rerun:
        from src import world
        from src.experiments import search_experiments
        world.main([])
        print("Running 30 OEL search scenarios and the original city...", flush=True)
        print("Saved", search_experiments(30), flush=True)
    s = read_json("results/logs/search_summary.json")
    world = read_json("results/logs/world_benchmark.json")
    routes = route_figures()
    pages = make_pages(s, world, routes)
    (OUT / "oel_report_draft.html").write_text(html_document(pages, "OEL report draft"), encoding="utf-8")
    pdf_document(pages, OUT / "oel_report_draft.pdf", "Autonomous Delivery Agent: OEL report draft")
    guide = capture_guide()
    (OUT / "oel_completion_checklist.html").write_text(html_document(guide, "OEL completion checklist"), encoding="utf-8")
    pdf_document(guide, OUT / "oel_completion_checklist.pdf", "OEL completion and screenshot checklist")
    from src.oel_tables import build_tables
    build_tables()
    print("Created report draft, checklist and stamped route plots in", OUT, flush=True)


if __name__ == "__main__":
    main()
