"""Rebuild everything with one command:  python run_all.py

1. Create the SIMULATED customers (see docs/06_scale_up_spec.md).
2. Build the SQLite database and SQL result files from the raw and simulated CSVs.
3. Run the statistics and sensitivity check (real rows only), and draw the charts.
4. Export the Power BI data files.
5. Execute the notebook and save its outputs.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NOTEBOOK = ROOT / "notebooks" / "email_campaign_analysis.ipynb"


def run(title, arguments, env):
    print(f"\n== {title}", flush=True)
    start = time.perf_counter()
    subprocess.run([sys.executable, *arguments], cwd=ROOT, env=env, check=True)
    print(f"   done in {time.perf_counter() - start:.1f} s", flush=True)


def main():
    start = time.perf_counter()
    notebook_env = dict(os.environ)
    notebook_env.pop("MPLBACKEND", None)  # let the notebook use its own plotting backend
    script_env = dict(notebook_env, MPLBACKEND="Agg")  # draw to files, no window needed

    run("Simulate customers", [str(ROOT / "src" / "simulate_customers.py")], script_env)
    run("Build database", [str(ROOT / "src" / "build_database.py")], script_env)
    run("Statistics and charts", [str(ROOT / "src" / "analysis.py")], script_env)
    run("Sensitivity check", [str(ROOT / "src" / "sensitivity.py")], script_env)
    run("Real vs simulated chart", [str(ROOT / "src" / "scale_chart.py")], script_env)
    run("Export Power BI data", [str(ROOT / "src" / "export_powerbi.py")], script_env)
    run("Execute notebook", ["-m", "nbconvert", "--to", "notebook", "--execute",
                             "--inplace", str(NOTEBOOK)], notebook_env)
    print(f"\nAll steps finished in {time.perf_counter() - start:.1f} s")


if __name__ == "__main__":
    main()
