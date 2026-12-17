"""Render six readable Part B code images directly from the current source."""
import ast
import hashlib
import json
from pathlib import Path
import sys
import zipfile

from PIL import Image, ImageDraw, ImageFont
from pygments import lex
from pygments.lexers import PythonLexer
from pygments.token import Token

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.branding import team_stamp

SOURCE = ROOT / "src/search.py"
OUT = ROOT / "output/code_screenshots"
FONT_DIR = Path("C:/Windows/Fonts")
CODE = ImageFont.truetype(str(FONT_DIR / "consola.ttf"), 24)
NUMBER = ImageFont.truetype(str(FONT_DIR / "consola.ttf"), 20)
TITLE = ImageFont.truetype(str(FONT_DIR / "segoeuib.ttf"), 40)
LABEL = ImageFont.truetype(str(FONT_DIR / "segoeuib.ttf"), 24)
TEXT = ImageFont.truetype(str(FONT_DIR / "segoeui.ttf"), 22)
FOOT = ImageFont.truetype(str(FONT_DIR / "segoeui.ttf"), 19)
LINE_HEIGHT = 32


def colour(token):
    if token in Token.Comment:
        return "#536579"
    if token in Token.Keyword:
        return "#7b2f9b"
    if token in Token.Literal.String:
        return "#087347"
    if token in Token.Literal.Number:
        return "#9b5000"
    if token in Token.Name.Function or token in Token.Name.Class:
        return "#0759a8"
    if token in Token.Name.Builtin:
        return "#155e75"
    return "#172537"


def token_lines(text):
    rows = [[]]
    for token, value in lex(text, PythonLexer()):
        pieces = value.split("\n")
        for index, piece in enumerate(pieces):
            if piece:
                rows[-1].append((piece, colour(token)))
            if index < len(pieces) - 1:
                rows.append([])
    return rows


def render(spec, lines, width):
    # Exact source lines are preserved; separate blocks have explicit range labels.
    height = 228 + sum(58 + (end-start+1)*LINE_HEIGHT + 30
                       for _, start, end, _ in spec["blocks"]) + 118
    image = Image.new("RGB", (width, height), "#eef2f7")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, width, 10), fill="#255fb3")
    draw.text((46, 35), spec["title"], font=TITLE, fill="#173453")
    draw.text((48, 98), spec["description"], font=TEXT, fill="#344a62")
    draw.text((48, 139), "PART B SEARCH  /  src/search.py", font=LABEL, fill="#255fb3")
    draw.text((48, 180), "Exact source excerpts; blue rows highlight this algorithm's key logic.",
              font=TEXT, fill="#526175")
    y = 228
    for label, start, end, highlights in spec["blocks"]:
        draw.text((48, y), f"{label}  -  lines {start}-{end}", font=LABEL, fill="#173453")
        top = y + 46
        bottom = top + (end-start+1)*LINE_HEIGHT + 12
        draw.rectangle((38, top, width-38, bottom), fill="white", outline="#c8d2df", width=2)
        draw.rectangle((40, top+2, 116, bottom-2), fill="#f3f6fa")
        rows = token_lines("\n".join(lines[start-1:end])+"\n")
        for offset, line_no in enumerate(range(start, end+1)):
            line_y = top + 6 + offset*LINE_HEIGHT
            if line_no in highlights:
                draw.rectangle((40, line_y-2, width-40, line_y+LINE_HEIGHT-3), fill="#e3f0ff")
                draw.rectangle((40, line_y-2, 45, line_y+LINE_HEIGHT-3), fill="#3277c8")
            draw.text((103, line_y+1), str(line_no), font=NUMBER, fill="#61748b", anchor="ra")
            x = 133.0
            for piece, ink in rows[offset]:
                draw.text((round(x), line_y), piece, font=CODE, fill=ink)
                x += CODE.getlength(piece)
            assert x <= width-55, f"Clipped source line {line_no}"
        y = bottom + 30
    draw.line((48, y+9, width-48, y+9), fill="#c5cfdb", width=1)
    draw.text((48, y+29), "Rendered code image, not an IDE capture. Shared functions serve multiple algorithms.",
              font=FOOT, fill="#526175")
    draw.text((48, y+62), team_stamp(), font=FOOT, fill="#173453")
    target = OUT / spec["file"]
    image.save(target)
    return {"algorithm": spec["title"], "file": target.name, "width": width, "height": height,
            "source_ranges": [[a,b] for _,a,b,_ in spec["blocks"]]}


def main():
    source = SOURCE.read_text(encoding="utf-8")
    lines = source.splitlines()
    functions = {node.name:node for node in ast.parse(source).body if isinstance(node,ast.FunctionDef)}
    graph = functions["_graph_search"]
    depth = functions["_depth_search"]

    def line_of(needle):
        return next(i for i, line in enumerate(lines,1) if needle in line)

    def selected(*needles):
        return {line_of(needle) for needle in needles}

    dispatch_start = line_of('elif algorithm in ("dls", "ids"):')
    dispatch_end = line_of('multiplier = weight if algorithm == "weighted_astar" else 1.0') - 3
    multiplier = line_of('multiplier = weight if algorithm == "weighted_astar" else 1.0')
    depth_select = line_of('depths = [depth_limit] if algorithm == "dls" else range(depth_limit + 1)')
    gblock = lambda highlights: ("Shared frontier search", graph.lineno, graph.end_lineno, highlights)
    specs = [
        {"file":"01_BFS.png", "title":"BFS - Breadth-first search",
         "description":"FIFO queue: remove the oldest node and append newly discovered states.",
         "blocks":[gblock(selected('fifo = deque', 'node = fifo.popleft()',
                                    'if algorithm == "bfs" and max_cost is None:', 'if state in best:', 'fifo.append(child)'))]},
        {"file":"02_UCS.png", "title":"UCS - Uniform-cost search",
         "description":"Min-heap priority = g(n). For UCS, h(n) is zero, so the cheapest arrival is explored first.",
         "blocks":[gblock(selected('heapq.heappush(heap, (0.0', 'node = fifo.popleft()',
                                    'node.cost > best[node.state]', 'new_cost = node.cost',
                                    'elif new_cost >= best.get', 'h = 0.0 if algorithm == "ucs"',
                                    'priority = h if algorithm', 'heapq.heappush(heap, (priority'))]},
        {"file":"03_DLS.png", "title":"DLS - Depth-limited search",
         "description":"Depth-first search uses a stack, avoids active-path cycles, and stops at a fixed depth.",
         "blocks":[("DLS stack and cutoff",depth.lineno,depth.end_lineno,
                    selected('stack = [[root, None]]', 'node, iterator = stack[-1]',
                             'if state in on_path:', 'if node.depth == depth_limit:',
                             'cutoff = True', 'stack.append([_Node')),
                   ("DLS chooses one depth limit",depth_select,depth_select+4,
                    {depth_select,depth_select+4})]},
        {"file":"04_IDS.png", "title":"IDS - Iterative deepening search",
         "description":"Repeat DLS at depths 0, 1, 2, ...; the time and expansion budgets cover all iterations.",
         "blocks":[("IDS loop in plan_route()",dispatch_start,dispatch_end,
                    selected('depths = [depth_limit]', 'for depth in depths:',
                             'status, goal = _depth_search', 'if status != "cutoff":')),
                   ("DLS routine called by each iteration",depth.lineno,depth.end_lineno,
                    selected('stack = [[root, None]]', 'on_path = {initial}',
                             'if node.depth == depth_limit:', 'cutoff = True'))]},
        {"file":"05_Greedy.png", "title":"Greedy best-first search",
         "description":"Min-heap priority = h(n). Accumulated cost is recorded but does not set the priority.",
         "blocks":[gblock(selected(
             'node = fifo.popleft()', 'h = 0.0 if algorithm == "ucs"',
             'priority = h if algorithm', 'heapq.heappush(heap, (priority'
         ))]},
        {"file":"06_Astar.png", "title":"A* - A-star search",
         "description":"Min-heap priority = g(n) + h(n). Ordinary A* uses multiplier 1 for the heuristic.",
         "blocks":[gblock(selected(
                       'node.cost > best[node.state]', 'new_cost = node.cost',
                       'elif new_cost >= best.get', 'h = 0.0 if algorithm == "ucs"',
                       'priority = h if algorithm', 'heapq.heappush(heap, (priority'
                   )),
                   ("Ordinary A* versus optional Weighted A*",multiplier-1,multiplier+2,{multiplier})]},
    ]
    OUT.mkdir(parents=True,exist_ok=True)
    max_width = max(CODE.getlength(lines[i-1]) for spec in specs
                    for _,a,b,_ in spec["blocks"] for i in range(a,b+1))
    width = max(1700,round(max_width)+200)
    records = [render(spec,lines,width) for spec in specs]
    manifest = {"team_stamp":team_stamp(),"source":"src/search.py",
                "source_sha256":hashlib.sha256(source.encode()).hexdigest(),"images":records}
    (OUT / "source_index.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    (OUT / "README.txt").write_text(
        team_stamp()+"\n\nPART B SEARCH CODE IMAGES\n\n"
        "These six PNGs render exact excerpts from src/search.py with original line numbers.\n"
        "They are code images, not screenshots captured from an IDE window.\n"
        "Blue rows highlight the relevant algorithm's logic.\n\n"
        "BFS, UCS, Greedy and A* share _graph_search(), so their images show the same\n"
        "function with different rows highlighted. DLS uses _depth_search(). IDS uses\n"
        "the depth loop in plan_route() and calls that same DLS routine repeatedly.\n"
        "The screenshots show core algorithm sections, not the entire module.\n\n"
        "source_index.json records the source ranges and hash.\n"
        "The original source and algorithm behaviour have not been changed.\n",
        encoding="utf-8")
    archive = ROOT / "output/Part_B_Algorithm_Code_Images.zip"
    with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED) as bundle:
        for record in records:
            bundle.write(OUT / record["file"],record["file"])
        for name in ("README.txt","source_index.json"):
            bundle.write(OUT / name,name)
    print(team_stamp())
    for record in records:
        print(record["file"],record["width"],record["height"])
    print("Saved",archive)


if __name__ == "__main__":
    main()
