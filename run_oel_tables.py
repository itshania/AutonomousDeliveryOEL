"""Create the OEL tables-only PDF, HTML tables and figures. Add --rerun for fresh experiments."""
import argparse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rerun", action="store_true", help="Rerun original-city and 30 seeded experiments first.")
    args = parser.parse_args()
    if args.rerun:
        from src import world
        from src.experiments import search_experiments
        world.main([])
        search_experiments(30)
    from src.oel_tables import build_tables
    build_tables()


if __name__ == "__main__":
    main()
