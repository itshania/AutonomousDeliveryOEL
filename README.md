# Autonomous Delivery OEL

Abeera Farhan (458060) | Maryam Fatima (486678) | Syeda Hania Batool (462945)

Instance `ba0a4959` is a 28 × 28 city with five stops, an interceptor, and an assigned slip probability of 0.22. This milestone covers Parts A–C, experiment reproduction, the report draft, and a working GUI. The LLM dispatcher and its evaluation are a separate next phase.

## Run the demo

Open PowerShell in the project folder. The existing Python 3.14 virtual environment has the listed dependencies. For a fresh environment, install them with `python -m pip install -r requirements.txt`. The desktop demo uses Tkinter from standard Windows Python.

```powershell
.\.venv_local\Scripts\python.exe -m src.ui
.\.venv_local\Scripts\python.exe -m src.demo --no-rival --slip 0 --seed 8
.\.venv_local\Scripts\python.exe -m pytest -q
```

The UI has an algorithm selector, slip setting, stop override, twist switches, and replay. Leave **Enable rival** unticked for the OEL: the interface shows **RIVAL OFF - OEL**. Rival interval and strategy controls are disabled and ignored, including blank or zero interval values; no rival is spawned and no rival tactics run. Saved rival statistics are hidden in this mode. Set **Slip (0 to 1)** to `0` separately for deterministic OEL movement.

Tick **Enable rival** later for the semester project. Your interval and strategy selections are retained; use a positive interval when enabled. The switch applies to a new run and clears the previous replay, so click **Plan and run route** after changing it. It does not modify the saved configuration or remove the rival implementation. All six OEL planners remain available with the rival off; their normal depth, state and time limits still apply. Purple shows the initial provisional route. Teal shows the actual path. The pink triangle marks the rival when enabled. Green stop markers indicate delivered parcels. The CLI saves a stamped replay to `results/logs/live_demo.json`. The CLI equivalent is `python -m src.demo --no-rival --slip 0`.

The base city comes from the instructor's `instance.json` and `grid_ba0a4959.npy`. `config/demo_rules.json` holds editable assumptions for fog, tolls, protection, slipping, and the rival. See [rule decisions](assumptions.md). The demo defaults are group choices. Obtain any approval record required for the third twist.

**Max states** and **Search time (s)** set the limits for each planning attempt in the dashboard. The CLI accepts the same settings through `--planning-max-expansions` and `--planning-max-seconds`.

Under **Twists**, select the parcel beside **Fragile** and run the simulation again. P2 is the default. On the command line, use `--fragile-stop-id 3` to make P3 fragile for that run.

Click **Compare planners** under the map to test all seven route planners in one table. The table uses the current map, stops, twists and search limits. It reports the initial planning time, states expanded, route cost and outcome for each available heuristic combination.

## Reproduce the OEL (one command)

```powershell
.\.venv_local\Scripts\python.exe run_all.py --rerun
.\.venv_local\Scripts\python.exe run_all.py
```

The first command reruns the NumPy cost-map benchmark, the original 28 x 28 city and
all 30 CMS-seeded scenarios, then rebuilds every OEL table and figure: stamped tables in
`output/pdf/oel_tables` (PDF and HTML) and the A* and Greedy route plots in
`output/pdf/oel_submission`. Allow several minutes. The second command rebuilds the same
outputs from saved measurements. `run_all.py` calls `run_oel_report.py`, which also runs
`run_oel_tables.py`.

## Semester project experiments

```powershell
.\.venv_local\Scripts\python.exe run_project.py
.\.venv_local\Scripts\python.exe run_project.py --reuse-results
```

`run_project.py` (the former `run_all.py`) runs the benchmark and all 30-scenario experiment groups, including rival and slip. It writes raw CSV tables to `results/tables`, seeded scenarios and interval summaries to `results/logs`, figures to `results/figures`, and the eight-page project report to `output/pdf/oel_delivery_report.pdf`.

Study settings include 30 crops shared across all search configurations, the original five-stop city, 30 scenarios per weight profile and pruning setting, and 30 paired full-city episodes per slip probability. Costs are summarized over successful routes when discussing completion. Raw trials retain failures and resource cutoffs. Time and memory vary by machine.

The simulator now checks possible slip directions when the rival is visible.
The comparison holds the interceptor, weights, movement rules and seeds fixed
and toggles only this check. The main game summary contains the comparison on
the original 30 scenarios. A separate tactical policy validation uses 30 fresh
seeds. Use the CLI's `--no-slip-aware-tactics` switch to replay the older
decision policy, or regenerate the fresh validation with
`python -m src.experiments --section tactical`.

The optional two-turn forecast scores what the robot can do after each possible
first move, including redirects. It keeps the same fog, slip rate and
interceptor. The main report uses the default one-turn policy. To try the
two-turn policy or reproduce its separate paired comparison:

```powershell
.\.venv_local\Scripts\python.exe -m src.demo --slip 0.22 --seed 8 --tactical-horizon 2
.\.venv_local\Scripts\python.exe -m src.horizon_experiment --workers 1
```

The comparison saves its summaries and per-seed results separately under
`results/logs/tactical_horizon_2000_30.json` and `results/tables/tactical_horizon_2000_30.csv`.

The Autonomous Delivery Lab desktop dashboard also exposes the route-detour policies.
See the [results guide](docs/results_guide.md) for the difference between a
saved benchmark batch and a single replay, and for the commands to reproduce
the comparisons.

## Backend and viva

### Tables and figures without report theory

```powershell
.\.venv_local\Scripts\python.exe run_oel_tables.py
```

Open `output/pdf/oel_tables/oel_tables.html` for the scenario selector and all
tables, or `output/pdf/oel_tables/oel_tables.pdf` for the printable table book.
The command exports 40 tables (including all 30 scenario tables and 390 measured
runs) and six figures from saved measurements. It also regenerates the two
original-city route plots. Add `--rerun` to rerun the cost-map benchmark and all
30 search scenarios plus the original city before exporting. The OEL report
command now creates this table book as well. Table generation does not require
the PDF-review tools used during development.

The UI's **Compare planners** runs each initial-route search in a fresh worker,
using the same map and search limits as **Plan and run route**. Timing excludes
worker startup and does not use Python allocation tracing. **Peak process (KiB)**
is the worker's peak resident memory, including Python and imports; it is not
directly comparable with the `tracemalloc` Python-allocation peaks in experiment
logs. Time, state, and depth limits mean the search is incomplete, not that a
route does not exist. Closing the comparison cancels its active worker.

| Module | Purpose |
| --- | --- |
| `world.py`, `visualize.py` | Validate the instructor data, benchmark cost maps, and draw the stamped city |
| `state.py`, `twists.py`, `delivery.py` | Hashable resource-aware state and legal transitions |
| `observation.py` | Sense the true grid and create an optimistic planning problem from observations |
| `search.py`, `heuristics.py` | From-scratch BFS, UCS, DLS, IDS, Greedy, A*, Weighted A*, and heuristic bounds |
| `game_search.py`, `rival.py` | Deterministic Minimax, Alpha-Beta, and the interceptor model |
| `simulator.py`, `demo.py`, `ui.py` | Seeded execution, replanning, and live controls |
| `experiments.py`, `report.py` | Trial manifests, comparisons, intervals, charts, and the PDF |

The shared entry points are `DeliveryProblem`, `plan_route(problem, initial_state=None, algorithm="astar")`, and `simulate_episode(problem, rules, seed)`. The route planner's objective is terrain entry cost plus careful-movement cost. A separate toll balance constrains feasible moves. Marked failures and limits never count as delivered.

Read the [heuristic proof](docs/heuristic_proof.md) and [viva walkthrough](docs/viva.md) before the presentation. The report covers PEAS, why a reflex policy fails, comparisons, confidence intervals, ablation, failure analysis, and ethics.
