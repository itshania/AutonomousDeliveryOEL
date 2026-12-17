"""Comparison must preserve route results without allocation-profiler timeouts."""
from concurrent.futures import CancelledError
import multiprocessing
from threading import Event, Timer

import numpy as np
import pytest

from src.comparison import compare_route
from src.delivery import DeliveryProblem
from src.search import ALGORITHMS, SearchLimits, plan_route
from src.twists import FragileRules, TollGate, TollRules


def problem():
    return DeliveryProblem(
        np.array([[0, 2, 0], [0, 0, 0]]), np.array([2, 6, 7, 9]),
        (0, 0), ((1, 0), (0, 2)), TollRules(5, (TollGate((0, 1), 2),)),
        FragileRules(2, 1, frozenset({2, 3}), 1, 3),
    )


@pytest.mark.parametrize("algorithm", ALGORITHMS)
def test_comparison_matches_direct_search_and_measures_process_peak(algorithm):
    city = problem()
    limits = SearchLimits(max_seconds=5, max_expansions=5000, memory_limit_bytes=None, max_depth=12)
    direct = plan_route(city, algorithm=algorithm, limits=limits, measure_memory=False)
    measured = compare_route(city, algorithm=algorithm, heuristic="custom", limits=limits, cancelled=Event())
    result = measured.search
    assert direct.status == result.status == "success"
    assert direct.total_cost == result.total_cost
    assert direct.states == result.states
    assert direct.nodes_expanded == result.nodes_expanded
    assert not result.memory_measured  # No allocation tracing during the timed search.
    assert measured.peak_process_memory_bytes > 0


@pytest.mark.parametrize("limits,expected", [
    (SearchLimits(max_seconds=1e-12, memory_limit_bytes=None), "timeout"),
    (SearchLimits(max_expansions=1, memory_limit_bytes=None), "expansion_limit"),
])
def test_real_limits_stay_limits(limits, expected):
    row = compare_route(problem(), algorithm="bfs", heuristic="custom", limits=limits, cancelled=Event())
    assert row.search.status == expected
    assert row.search.total_cost is None


def test_closing_comparison_stops_worker():
    cancelled = Event()
    before = {p.pid for p in multiprocessing.active_children()}
    timer = Timer(.05, cancelled.set)
    timer.start()
    try:
        with pytest.raises(CancelledError):
            compare_route(problem(), algorithm="ucs", heuristic="custom", limits=SearchLimits(), cancelled=cancelled)
    finally:
        timer.cancel()
    assert {p.pid for p in multiprocessing.active_children()} <= before


def test_worker_errors_are_reported():
    with pytest.raises(RuntimeError, match="Unknown search algorithm"):
        compare_route(problem(), algorithm="bad", heuristic="custom", limits=SearchLimits(), cancelled=Event())


def test_ui_displays_all_comparisons_with_process_memory(monkeypatch):
    import tkinter as tk
    from tkinter import ttk
    from time import monotonic, sleep
    from src import ui

    limits = SearchLimits(max_seconds=5, max_expansions=5000, memory_limit_bytes=None, max_depth=12)
    monkeypatch.setattr(ui, "prepare_demo_plan", lambda **kwargs: (None, None, problem(), limits))
    root = tk.Tk()
    root.withdraw()
    try:
        dashboard = ui.DeliveryUI(root)
        dashboard.compare_planners()
        window = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
        window.withdraw()
        deadline = monotonic() + 90
        while dashboard.busy and monotonic() < deadline:
            root.update()
            sleep(.01)
        assert not dashboard.busy

        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)

        table = next(w for w in descendants(window) if isinstance(w, ttk.Treeview))
        columns = tuple(table["columns"])
        rows = [table.item(item, "values") for item in table.get_children()]
        assert len(rows) == 19
        memory_index = columns.index("Peak process (KiB)")
        assert all(float(row[memory_index].replace(",", "")) > 0 for row in rows)
        assert all(row[-1] == "Route found" for row in rows)
    finally:
        root.destroy()
