"""Regressions for the complete, reversible OEL rival switch."""
from copy import deepcopy

import numpy as np
import pytest

from src import demo, simulator
from src.config import load_rules
from src.delivery import DeliveryProblem
from src.rival import DEFAULT_WEIGHTS
from src.search import ALGORITHMS
from src.twists import FragileRules, TollGate, TollRules


@pytest.fixture
def small_demo(monkeypatch):
    problem = DeliveryProblem(
        np.array([[0, 2, 0], [0, 0, 0]]), np.array([2, 6, 7, 9]),
        (0, 0), ((1, 0), (0, 2)), TollRules(5, (TollGate((0, 1), 2),)),
        FragileRules(2, 1, frozenset({2, 3}), 1, 3),
    )
    rules = deepcopy(load_rules())
    rules["simulation"]["planning_max_seconds"] = 2
    rules["simulation"]["planning_max_expansions"] = 5000
    rules["simulation"]["threat_detours"] = "stalled"
    rules["rival"]["enabled"] = True
    monkeypatch.setattr(demo, "load_rules", lambda: deepcopy(rules))
    monkeypatch.setattr(demo, "make_problem", lambda **kwargs: problem)
    return problem, rules


@pytest.mark.parametrize("algorithm", ALGORITHMS)
@pytest.mark.parametrize("fog", [False, True])
def test_every_planner_can_deliver_with_rival_completely_off(small_demo, monkeypatch, algorithm, fog):
    problem, configured_rules = small_demo

    def unexpected_rival_work(*args, **kwargs):
        pytest.fail("A disabled rival performed tactical work")

    for name in ("interceptor_move", "choose_competitive_action", "choose_slip_aware_action", "propose_detour"):
        monkeypatch.setattr(simulator, name, unexpected_rival_work)

    # Even an unavailable/corrupt saved rival benchmark must not affect OEL runs.
    monkeypatch.setattr(demo, "RESULTS", None)
    _, applied, plan, episode = demo.run_demo(
        algorithm, slip=0, fog=fog, rival=False, rival_period="unused",
        tactical_horizon=99, threat_detours="stalled", seed=8, max_steps=30,
    )
    assert plan.status == "success"
    assert episode["status"] == "win"
    assert episode["delivered_stops"] == [1, 2]
    assert episode["final_state"]["fragile_health"] > 0
    assert episode["final_state"]["remaining_budget"] >= 0
    assert episode["initial_rival_position"] is None
    assert all(frame["rival_position"] is None for frame in episode["trace"])
    assert episode["game_nodes"] == episode["threat_detours"] == episode["slip_tactical_overrides"] == 0
    assert episode["movement_cost"] == sum(frame["movement_cost"] for frame in episode["trace"])
    assert applied["simulation"]["threat_detours"] is False
    assert applied["simulation"]["slip_aware_tactics"] is False
    assert configured_rules["rival"]["enabled"] is True  # No permanent config edit.


def test_rival_can_be_reenabled_for_the_project(small_demo):
    _, applied, plan, episode = demo.run_demo(
        "astar", slip=0, fog=False, rival=True, rival_period=2,
        tactical_horizon=1, threat_detours=False, seed=8, max_steps=4, weights=DEFAULT_WEIGHTS,
    )
    assert plan.status == "success"
    assert applied["rival"]["enabled"] is True
    assert applied["rival"]["move_period"] == 2
    assert episode["initial_rival_position"] is not None
    assert episode["game_nodes"] > 0
    assert all(frame["rival_position"] is not None for frame in episode["trace"])


def test_active_rival_still_validates_interval_and_policy(small_demo):
    with pytest.raises(ValueError, match="positive integer"):
        demo.run_demo(rival=True, rival_period=0)
    with pytest.raises(ValueError, match="Route detours require A"):
        demo.run_demo("bfs", rival=True, threat_detours=True)


def test_disabled_simulator_ignores_supplied_rival_position(small_demo):
    problem, rules = small_demo
    rules["rival"]["enabled"] = False
    rules["rival"]["move_period"] = 0
    rules["rival"]["lookahead"] = None
    rules["slip"]["probability"] = 0
    result = simulator.simulate_episode(problem, rules, 8, rival_position=(999, 999))
    assert result["status"] == "win"
    assert result["initial_rival_position"] is None
    assert all(frame["rival_position"] is None for frame in result["trace"])


def test_ui_toggle_disables_unused_inputs_and_restores_project_controls(small_demo):
    from time import monotonic, sleep
    import tkinter as tk
    from src.ui import DeliveryUI, POLICY_LABELS

    root = tk.Tk()
    root.withdraw()  # Exercise real widgets without opening a desktop window.
    try:
        ui = DeliveryUI(root)
        assert ui.flags["rival"].get() is False
        assert ui.world_entries["Rival interval"].cget("state") == "disabled"
        assert str(ui.policy_selector.cget("state")) == "disabled"
        assert "OFF" in ui.rival_heading.cget("text")
        assert not ui.batch_scores.winfo_manager()
        assert not ui.rival_tree.winfo_manager()
        for interval in ("", "0", "unused"):
            ui.period.set(interval)
            assert ui.rival_settings() == {"rival": False}

        # Exercise the actual Run button path with the old problematic settings.
        ui.slip.set("0")
        ui.algorithm.set("bfs")
        ui.policy.set(POLICY_LABELS["escape"])
        ui.run_button.invoke()
        deadline = monotonic() + 5
        while ui.busy and monotonic() < deadline:
            root.update()
            sleep(.01)
        assert not ui.busy
        assert ui.episode is not None, ui.run_status.cget("text")
        assert ui.episode["status"] == "win"
        assert ui.episode["initial_rival_position"] is None

        ui.period.set("2")
        ui.policy.set(POLICY_LABELS["escape"])
        ui.rival_toggle.invoke()
        assert ui.episode is ui.plan is None  # Old replay was cleared.
        assert ui.flags["rival"].get() is True
        assert ui.world_entries["Rival interval"].cget("state") == "normal"
        assert str(ui.policy_selector.cget("state")) == "readonly"
        assert ui.batch_scores.winfo_manager() == "pack"
        assert ui.rival_tree.winfo_manager() == "pack"
        assert ui.rival_settings() == dict(rival=True, rival_period=2, tactical_horizon=2, threat_detours="stalled")

        ui.period.set("0")
        with pytest.raises(ValueError, match="positive whole number"):
            ui.rival_settings()
        ui.rival_toggle.invoke()
        assert ui.rival_settings() == {"rival": False}
        assert ui.policy.get() == POLICY_LABELS["escape"]
        assert "OFF" in ui.rival_heading.cget("text")
    finally:
        root.destroy()
