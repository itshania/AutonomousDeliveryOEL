"""Incremental evaluation runner for the local LLM dispatcher."""

import json
import time
from pathlib import Path

from src.llm.evaluation_cases import EVALUATION_CASES
from src.llm.dispatcher import dispatch_request


RESULTS_FILE = Path(__file__).with_name("evaluation_results.json")


def save_results(results):
    """Save evaluation progress immediately."""
    RESULTS_FILE.write_text(
        json.dumps(results, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def load_results():
    """Load existing results to allow resuming."""
    if RESULTS_FILE.exists():
        try:
            return json.loads(RESULTS_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            print("Existing results file could not be read.")
            return []

    return []


def run_evaluation():
    results = load_results()

    completed_ids = {
        entry["id"]
        for entry in results
        if "id" in entry
    }

    pending = [
        case for case in EVALUATION_CASES
        if case["id"] not in completed_ids
    ]

    print(f"Total cases: {len(EVALUATION_CASES)}")
    print(f"Already completed: {len(completed_ids)}")
    print(f"Remaining: {len(pending)}")
    print(f"Results file: {RESULTS_FILE}")
    print()

    for case in pending:
        print(f"Running case {case['id']}/20...")

        start_time = time.perf_counter()

        try:
            dispatcher_result = dispatch_request(case["prompt"])

            elapsed = time.perf_counter() - start_time

            tool_log = dispatcher_result.get("tool_log", [])

            actual_tools = [
                entry.get("tool")
                for entry in tool_log
            ]

            result_entry = {
                "id": case["id"],
                "difficulty": case["difficulty"],
                "prompt": case["prompt"],
                "expected_tool": case["expected_tool"],
                "actual_tools": actual_tools,
                "correct_tool": case["expected_tool"] in actual_tools,
                "tool_calls": dispatcher_result.get("tool_calls", 0),
                "dispatcher_success": dispatcher_result.get("success", False),
                "response": dispatcher_result.get("response"),
                "tool_log": tool_log,
                "dispatcher_error": dispatcher_result.get("error"),
                "response_time_seconds": round(elapsed, 3),
            }

        except Exception as exc:
            elapsed = time.perf_counter() - start_time

            result_entry = {
                "id": case["id"],
                "difficulty": case["difficulty"],
                "prompt": case["prompt"],
                "expected_tool": case["expected_tool"],
                "actual_tools": [],
                "correct_tool": False,
                "tool_calls": 0,
                "dispatcher_success": False,
                "response": None,
                "tool_log": [],
                "dispatcher_error": f"{type(exc).__name__}: {exc}",
                "response_time_seconds": round(elapsed, 3),
            }

        results.append(result_entry)
        save_results(results)

        print(
            f"Case {case['id']} saved | "
            f"Correct tool: {result_entry['correct_tool']} | "
            f"Time: {result_entry['response_time_seconds']}s"
        )
        print()

    correct = sum(
        entry.get("correct_tool", False)
        for entry in results
    )

    total = len(results)

    print("=" * 50)
    print("EVALUATION FINISHED")
    print(f"Completed: {total}/{len(EVALUATION_CASES)}")
    print(f"Correct tool selections: {correct}/{total}")

    if total:
        print(f"Tool selection accuracy: {correct / total * 100:.2f}%")

    print(f"Saved to: {RESULTS_FILE}")


if __name__ == "__main__":
    run_evaluation()