"""Semester-project runner (rival, slip and game experiments plus the broader report).

For the OEL use run_all.py instead."""
import argparse
from time import perf_counter

from src import visualize, world
from src.branding import team_stamp
from src.experiments import game_experiments, search_experiments, slip_control_experiments, tactical_validation
from src.report import build_report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse-results", action="store_true",
                        help="Rebuild the figures and report using existing measurements.")
    args = parser.parse_args(argv)
    started = perf_counter()
    print(team_stamp(), flush=True)
    if not args.reuse_results:
        world.main([])
    visualize.main([])
    if not args.reuse_results:
        print("Saved", search_experiments(30), flush=True)
        print("Saved", game_experiments(30), flush=True)
        print("Saved", tactical_validation(30), flush=True)
        print("Saved", slip_control_experiments(30), flush=True)
    print("Saved", build_report(), flush=True)
    print(f"Completed in {perf_counter() - started:.1f} s.", flush=True)


if __name__ == "__main__":
    main()
