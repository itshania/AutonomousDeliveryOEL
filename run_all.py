"""OEL one-command reproduction: every table and figure of the OEL report.

    python run_all.py --rerun   # rerun the cost-map benchmark, the original city
                                # and all 30 CMS-seeded scenarios, then rebuild
    python run_all.py           # rebuild tables, figures and route plots from saved results

Outputs: output/pdf/oel_submission (route plots, draft) and
output/pdf/oel_tables (all stamped tables and figures).
The semester-project experiments (rival, slip) moved to run_project.py.
"""
from run_oel_report import main

if __name__ == "__main__":
    main()
