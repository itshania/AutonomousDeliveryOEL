"""Standalone OEL tables and figures, sourced from the measured experiment logs."""
import csv
import html
import json
import shutil
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, PageBreak, Image, Spacer

from src.branding import team_stamp
from src.world import ROOT

OUT = ROOT / "output/pdf/oel_tables"
ALGORITHMS = [("BFS", "algorithm/bfs/none"), ("UCS", "algorithm/ucs/none"),
              ("DLS", "algorithm/dls/none"), ("IDS", "algorithm/ids/none"),
              ("Greedy", "algorithm/greedy/custom"), ("A*", "heuristic/astar/custom"),
              ("Weighted A*", "weighted/weighted_astar/custom")]
NAMES = {"bfs": "BFS", "ucs": "UCS", "dls": "DLS", "ids": "IDS", "astar": "A*",
         "greedy": "Greedy", "weighted_astar": "Weighted A*"}
HEURISTICS = ("manhattan", "farthest", "mst", "custom_no_protection", "custom")
METRICS = (("total_cost", 1), ("nodes_expanded", 1), ("runtime_seconds", 1000),
           ("peak_memory_bytes", 1 / 1024))
METRIC_HEADERS = ["Cost", "Expanded", "Time (ms)", "Peak Python (KiB)"]


def read(name):
    return json.loads((ROOT / "results/logs" / name).read_text(encoding="utf-8"))


def number(value, scale=1):
    return "-" if value in (None, "") else f"{float(value) * scale:,.2f}"


def ci(record, scale=1):
    if not record["n"]:
        return "-"
    mean = number(record["mean"], scale)
    return mean if record["low"] is None else f"{mean} [{number(record['low'], scale)}, {number(record['high'], scale)}]"


def summary_row(label, data):
    return [label, f"{data['success_rate']['count']}/{data['success_rate']['n']}"] + [
        ci(data[key], scale) for key, scale in METRICS]


def build_sections(summary, scenarios, trials, world):
    sections = []

    def add(title, note, headers, rows, scenario=None):
        sections.append(dict(id=f"table-{len(sections)+1}", title=title, note=note,
                             headers=headers, rows=rows, scenario=scenario))

    common = ("Mean [95% Student-t CI]. Cost uses successful runs only; other metrics include all runs. "
              "Memory is tracked Python allocation, not the UI's peak process memory.")
    configs = summary["configs"]
    benchmark = world["benchmark"]
    add("Cost-map speed comparison", "Per-call times; 1,000 calls per round. Cost maps equal: "
        + str(world["cost_maps_equal"]), ["Round", "NumPy (microseconds)", "Python loop (microseconds)", "Loop / NumPy"],
        [[i + 1, number(n, 1e6), number(p, 1e6), number(p / n)] for i, (n, p) in enumerate(zip(
            benchmark["numpy_seconds_per_call"], benchmark["loop_seconds_per_call"]))] +
        [["Median", number(benchmark["numpy_median_seconds"], 1e6),
          number(benchmark["loop_median_seconds"], 1e6), number(benchmark["speedup"])]])
    add("Algorithms across all scenarios", common + " Limits: 3,000 expansions, 12 s, depth 16.",
        ["Algorithm", "Solved"] + METRIC_HEADERS,
        [summary_row(label, configs[key]) for label, key in ALGORITHMS])
    add("Original 28 x 28 city", "Single-run results; no confidence intervals. Saved benchmark limit: "
        "12,000 expansions / 12 s / depth 65. Full information; tolls and fragile rule enabled.",
        ["Algorithm", "Heuristic", "Outcome"] + METRIC_HEADERS,
        [[NAMES[r["algorithm"]], r["heuristic"], r["status"]] +
         [number(r[k], scale) for k, scale in METRICS] for r in summary["full_city"]])
    add("A* heuristic comparison", common, ["Heuristic", "Solved"] + METRIC_HEADERS,
        [summary_row(name, configs[f"heuristic/astar/{name}"]) for name in HEURISTICS])
    delta = summary["ablation_expansions_saved"]
    add("Ablation: with and without protection estimate", common + " Fragile rules stay ON in both. "
        f"Paired expansion saving (without - with): {ci(delta)}. CI includes zero.",
        ["Heuristic", "Solved"] + METRIC_HEADERS,
        [summary_row(label, configs[f"heuristic/astar/{name}"]) for label, name in
         (("With protection", "custom"), ("Without protection", "custom_no_protection"))])
    paired = {}
    for r in trials:
        if r["group"] == "heuristic" and r["heuristic"] in ("custom", "custom_no_protection"):
            paired.setdefault(int(r["case"]), {})[r["heuristic"]] = r
    add("Ablation by scenario", "Positive savings mean fewer expansions with the protection estimate.",
        ["Scenario", "Cost with", "Cost without", "Expanded with", "Expanded without", "Saved expansions"],
        [[index, a["custom"]["total_cost"], a["custom_no_protection"]["total_cost"],
          a["custom"]["nodes_expanded"], a["custom_no_protection"]["nodes_expanded"],
          int(a["custom_no_protection"]["nodes_expanded"]) - int(a["custom"]["nodes_expanded"])]
         for index, a in sorted(paired.items())])
    add("Weighted A*: worse-plan examples", "Weight multiplies the custom estimate. Gap = "
        "100 x (weighted cost - A* cost) / A* cost. Timings are observed, not guaranteed speedups.",
        ["Scenario", "Weight", "A* cost", "Weighted cost", "Gap (%)", "A* nodes", "Weighted nodes", "A* ms", "Weighted ms"],
        [[e["astar"]["case"], e.get("weight", 2.5), e["astar"]["total_cost"], e["weighted"]["total_cost"],
          number(e["gap_pct"]), e["astar"]["nodes_expanded"], e["weighted"]["nodes_expanded"],
          number(e["astar"]["runtime_seconds"], 1000), number(e["weighted"]["runtime_seconds"], 1000)]
         for e in summary["weighted_suboptimal_faster_examples"]])
    add("IDS versus A*: 32 KiB memory cap", common + " Other limits: 3,000 expansions, 12 s, depth 16. "
        "A terminating allocation may briefly exceed the cap between checks.",
        ["Algorithm", "Solved"] + METRIC_HEADERS,
        [summary_row(label, configs[key]) for label, key in
         (("IDS", "memory_32_kib/ids/none"), ("A*", "memory_32_kib/astar/custom"))])
    add("Heuristic consistency checks", "Saved sampled transitions on a fixed full-city planning graph; "
        "these numerical checks support the mathematical proof.",
        ["Heuristic", "Checked transitions", "Violations", "Maximum violation", "Infinite cases"],
        [[name, r["checked"], r["violations"], r["max_violation"], r["infinite_cases"]]
         for name, r in summary["consistency"].items()])
    add("Scenario definitions", "Zero-based IDs and (row, column) coordinates. Each case is a 5 x 5 crop "
        "with three stops; local coordinates are relative to its crop origin.",
        ["ID", "CMS-derived seed", "Crop origin", "Start", "P1 / P2 / P3", "Toll gate", "Budget", "Health"],
        [[s["index"], str(s["seed"]), str(s["crop_origin"]), str(s["start"]),
          " / ".join(str(p) for p in s["stops"]), str(s["toll_gate"]), s["budget"], s["fragile_health"]]
         for s in scenarios])
    for s in scenarios:
        index = s["index"]
        case_rows = [r for r in trials if int(r["case"]) == index]
        note = (f"Seed {s['seed']} | crop origin {s['crop_origin']} | start {s['start']} | "
                f"stops {s['stops']} | toll gate {s['toll_gate']} | budget {s['budget']} | health {s['fragile_health']}. "
                "Standard: 3,000 expansions / 12 s / depth 16 / 64 MiB. Rows marked 32 KiB use that smaller memory cap.")
        add(f"Scenario {index}: all measured runs", note,
            ["Algorithm", "Heuristic / experiment", "Outcome"] + METRIC_HEADERS + ["Depth"],
            [[NAMES[r["algorithm"]], r["heuristic"] + (" / 32 KiB" if r["group"] == "memory_32_kib" else ""),
              r["status"]] + [number(r[k], scale) for k, scale in METRICS] + [r["solution_depth"] or "-"]
             for r in case_rows], scenario=index)
    return sections


def figures(summary):
    import numpy as np
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from run_oel_report import route_figures, OUT as ROUTE_OUT
    from src import visualize

    directory = OUT / "figures"
    directory.mkdir(parents=True, exist_ok=True)
    ROUTE_OUT.mkdir(parents=True, exist_ok=True)
    routes = route_figures()
    outputs = []
    for route in routes:
        target = directory / route["file"]
        shutil.copy2(ROUTE_OUT / route["file"], target)
        outputs.append((f"{NAMES[route['algorithm']]} route: cost {route['cost']:g}, expanded {route['nodes_expanded']}", target))
    visualize.main([])
    city = directory / "city_ba0a4959.png"
    shutil.copy2(ROOT / "results/figures/city_ba0a4959.png", city)
    outputs.append(("Original city: full-information reference", city))

    def chart(filename, title, labels, records, metric_specs):
        fig = Figure(figsize=(12, 8), facecolor="white")
        FigureCanvasAgg(fig)
        axes = fig.subplots(2, 2).flat
        for ax, (key, scale) in zip(axes, metric_specs):
            values = [r[key]["mean"] * scale for r in records]
            errors = [0 if r[key]["low"] is None else (r[key]["mean"] - r[key]["low"]) * scale for r in records]
            ax.bar(np.arange(len(labels)), values, yerr=errors, capsize=3, color="#5368a9")
            ax.set_xticks(np.arange(len(labels)), labels, rotation=20, ha="right", fontsize=8)
            ax.set_title(dict(zip((k for k, _ in METRICS), METRIC_HEADERS))[key], fontsize=11)
            ax.grid(axis="y", alpha=.2)
            ax.set_axisbelow(True)
        fig.suptitle(title + " | mean and 95% CI", fontsize=15, weight="bold")
        fig.text(.5, .045, "Cost: successful runs only. Other metrics: all runs. Memory: Python allocations.", ha="center", fontsize=9)
        fig.text(.5, .018, team_stamp(), ha="center", fontsize=8)
        fig.subplots_adjust(bottom=.16, top=.9, hspace=.45, wspace=.25)
        path = directory / filename
        fig.savefig(path, dpi=160)
        outputs.append((title, path))

    configs = summary["configs"]
    chart("algorithm_comparison.png", "Algorithms on 30 seeded city crops",
          [label for label, _ in ALGORITHMS], [configs[key] for _, key in ALGORITHMS], METRICS)
    chart("heuristic_comparison.png", "A* heuristic comparison",
          ["Manhattan", "Farthest", "MST", "No protection", "Custom"],
          [configs[f"heuristic/astar/{name}"] for name in HEURISTICS], METRICS)
    chart("ablation_comparison.png", "Ablation: protection estimate (fragile rules stay enabled)",
          ["With protection", "Without protection"],
          [configs[f"heuristic/astar/{name}"] for name in ("custom", "custom_no_protection")], METRICS)
    return outputs


def write_html(sections, images):
    esc = lambda value: html.escape(str(value))
    parts = ['<!doctype html><html lang="en"><meta charset="utf-8"><title>OEL tables and figures</title>',
             '<style>body{font:15px Segoe UI,Arial,sans-serif;margin:30px;color:#20273b;background:#f4f6fb}h1{margin-bottom:8px}nav,section{background:white;padding:20px;margin:20px 0;border-radius:10px}nav a{display:inline-block;margin:5px 15px 5px 0}table{border-collapse:collapse;width:100%;font-size:13px}th{background:#283459;color:white;text-align:left}td,th{padding:9px;border:1px solid #d8ddeb}tr:nth-child(even){background:#f0f3fa}.scroll{overflow:auto}p{color:#535e75;line-height:1.5}img{max-width:100%;max-height:780px}select{padding:8px;font-size:15px}@media print{body{margin:0;background:white}nav,.filter{display:none}section{break-before:page}thead{display:table-header-group}tr{break-inside:avoid}}</style>',
             '<h1>OEL - tables and figures</h1><p>' + esc(team_stamp()) + '</p>',
             '<p>Saved measurements: original city + 30 seeded scenarios. Time/state limits are incomplete searches, not proof of no route. Individual scenario rows are single trials; confidence intervals belong to aggregate tables.</p>',
             '<nav>' + ''.join(f'<a href="#{s["id"]}">{esc(s["title"])}</a>' for s in sections if s['scenario'] is None) + '<a href="#scenarios">Individual scenarios</a><a href="#figures">Figures</a></nav>']
    filter_added = False
    for section in sections:
        if section['scenario'] is not None and not filter_added:
            parts.append('<h2 id="scenarios">Individual scenario tables</h2><label class="filter">Show scenario: <select id="pick"><option value="all">All 30</option>' +
                         ''.join(f'<option value="{i}">{i}</option>' for i in sorted(s['scenario'] for s in sections if s['scenario'] is not None)) + '</select></label>')
            filter_added = True
        attr = '' if section['scenario'] is None else f' data-scenario="{section["scenario"]}"'
        parts.append(f'<section id="{section["id"]}"{attr}><h2>{esc(section["title"])}</h2><p>{esc(section["note"])}</p><div class="scroll"><table><thead><tr>' +
                     ''.join(f'<th>{esc(x)}</th>' for x in section['headers']) + '</tr></thead><tbody>' +
                     ''.join('<tr>' + ''.join(f'<td>{esc(x)}</td>' for x in row) + '</tr>' for row in section['rows']) + '</tbody></table></div></section>')
    parts.append('<h2 id="figures">Figures</h2>')
    for title, path in images:
        parts.append(f'<section><h2>{esc(title)}</h2><img alt="{esc(title)}" src="{esc(path.relative_to(OUT).as_posix())}"></section>')
    parts.append('<script>document.getElementById("pick").addEventListener("change",e=>{document.querySelectorAll("[data-scenario]").forEach(s=>s.hidden=e.target.value!=="all"&&s.dataset.scenario!==e.target.value)})</script></html>')
    (OUT / "oel_tables.html").write_text('\n'.join(parts), encoding="utf-8")


def write_pdf(sections, images):
    width, height = landscape(A4)
    usable = width - 64
    body = ParagraphStyle("note", fontName="Helvetica", fontSize=9, leading=12, spaceAfter=12)
    heading = ParagraphStyle("heading", parent=body, fontName="Helvetica-Bold", fontSize=17, leading=21)
    cell = ParagraphStyle("cell", parent=body, fontSize=8, leading=10, spaceAfter=0)
    head = ParagraphStyle("header", parent=cell, textColor=colors.white, fontName="Helvetica-Bold")
    story = []
    for section in sections:
        if story:
            story.append(PageBreak())
        story += [Paragraph(html.escape(section['title']), heading), Paragraph(html.escape(section['note']), body)]
        count = len(section['headers'])
        widths = [usable / count] * count
        if count == 6 and section['headers'][1] == 'Solved':
            widths = [115, 45] + [(usable - 160) / 4] * 4
        elif section['headers'][0] == 'Algorithm' and count in (7, 8):
            widths = [78, 125, 105] + [(usable - 308) / (count - 3)] * (count - 3)
        elif section['headers'][0] == 'ID':
            widths = [28, 125, 65, 60, 210, 75, 50, usable - 613]
        data = [[Paragraph(html.escape(str(x)), head) for x in section['headers']]]
        data += [[Paragraph(html.escape(str(x)), cell) for x in row] for row in section['rows']]
        table = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#283459')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f0f3fa')]),
            ('GRID', (0, 0), (-1, -1), .35, colors.HexColor('#cbd2e2')),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('TOPPADDING', (0, 0), (-1, -1), 7), ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
        ]))
        story.append(table)
    from PIL import Image as PILImage
    for title, path in images:
        story += [PageBreak(), Paragraph(html.escape(title), heading), Spacer(1, 8)]
        with PILImage.open(path) as img:
            w, h = img.size
        scale = min(usable / w, (height - 135) / h)
        story.append(Image(str(path), width=w * scale, height=h * scale))

    def footer(canvas, doc):
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor('#536079'))
        canvas.drawString(32, 22, team_stamp())
        canvas.drawRightString(width - 32, 22, str(doc.page))
        canvas.drawString(32, height - 22, 'CS-370 | OEL RESULTS TABLES | FULL INFORMATION | RIVAL OFF | SLIP 0')
    SimpleDocTemplate(str(OUT / "oel_tables.pdf"), pagesize=(width, height),
                      leftMargin=32, rightMargin=32, topMargin=40, bottomMargin=36,
                      title="OEL tables and figures", author=team_stamp()).build(story, onFirstPage=footer, onLaterPages=footer)


def build_tables():
    OUT.mkdir(parents=True, exist_ok=True)
    summary = read("search_summary.json")
    scenarios = read("search_scenarios.json")["scenarios"]
    with (ROOT / "results/tables/search_trials.csv").open(encoding="utf-8", newline="") as source:
        trials = list(csv.DictReader(source))
    sections = build_sections(summary, scenarios, trials, read("world_benchmark.json"))
    images = figures(summary)
    write_html(sections, images)
    write_pdf(sections, images)
    (OUT / "tables_data.json").write_text(json.dumps({"team_stamp": team_stamp(), "sections": sections}, indent=2), encoding="utf-8")
    print(f"Created {len(sections)} tables, {len(images)} figures; {len(scenarios)} scenarios, {len(trials)} raw runs.", flush=True)
    print(f"OPEN TABLES: {OUT / 'oel_tables.html'}", flush=True)
    print(f"PDF TABLES:  {OUT / 'oel_tables.pdf'}", flush=True)
    return OUT
