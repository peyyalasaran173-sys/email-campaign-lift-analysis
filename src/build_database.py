"""Build the SQLite database and the result CSVs from the raw Hillstrom file.

Run:  python src/build_database.py

Steps: check the raw file is the expected one, load it, run sql/01 to 08 in order
(REAL customers only), then add the SIMULATED customers with sql/09 onwards, and
write data/processed/campaign.db and one CSV per result (scale_*.csv for the
outputs that include simulated rows).
Every run starts from an empty database, so running it again is safe.
The raw file is only ever read.
"""

import csv
import hashlib
import io
import os
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_CSV = ROOT / "data" / "raw" / "hillstrom_email.csv"
SQL_DIR = ROOT / "sql"
SIMULATED_CSV = ROOT / "data" / "simulated" / "simulated_customers.csv"
LAST_REAL_SQL = 8  # files 01-08 use real rows only; 09 onwards add the simulated ones
OUT_DIR = ROOT / "data" / "processed"
EXPECTED_SHA256 = "0e5893329d8b93cefecc571777672028290ab69865718020c78c7284f291aece"

RAW_COLUMNS = [
    "recency", "history_segment", "history", "mens", "womens", "zip_code",
    "newbie", "channel", "segment", "visit", "conversion", "spend",
]

# Fixed display order for arms: the two emails, then the control.
ARM_ORDER = (
    "CASE arm WHEN 'Mens E-Mail' THEN 1 WHEN 'Womens E-Mail' THEN 2 ELSE 3 END"
)

# CSV file name -> (table or view, row order)
EXPORTS = {
    "customers_clean": ("customers", "customer_id"),
    "data_quality": ("v_data_quality", "check_order"),
    "arm_sizes": ("v_arm_sizes", ARM_ORDER),
    "covariate_balance": ("v_covariate_balance", f"covariate, {ARM_ORDER}"),
    "campaign_results": ("v_campaign_results", ARM_ORDER),
    "segment_results": (
        "v_segment_results",
        f"dimension, sort_key, segment_value, {ARM_ORDER}",
    ),
    "profit_scenarios": ("v_profit_scenarios", f"{ARM_ORDER}, margin, cost_per_email"),
    "decile_lift": ("v_decile_lift", f"value_decile, {ARM_ORDER}"),
}

# The same, for the outputs that include SIMULATED rows.
SCALE_EXPORTS = {
    "scale_data_quality": ("v_scale_data_quality", "check_order, data_source"),
    "scale_profile_shares": ("v_scale_profile_shares", "dimension, sort_key, level"),
    "scale_profile_summary": ("v_scale_profile_summary", "measure, data_source"),
    "scale_arm_metrics": ("v_scale_arm_metrics", f"data_source, {ARM_ORDER}"),
    "scale_value_concentration": ("v_scale_value_concentration", "data_source, value_decile"),
    "scale_audience": ("v_scale_audience", "data_source, channel"),
}
TIMED_INDEX = "idx_simulated_history"
TIMED_QUERY = "SELECT * FROM v_scale_audience"


def sql_files(first: int, last: int) -> list[Path]:
    """The numbered SQL files whose number lies from first to last, in order."""
    return [path for path in sorted(SQL_DIR.glob("[0-9][0-9]_*.sql"))
            if first <= int(path.name[:2]) <= last]


def read_raw(path: Path) -> list[list]:
    """Return the CSV rows (with a generated customer_id), after verifying the file."""
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        raise SystemExit(f"Raw file SHA256 mismatch: {path}\n  got {digest}")

    # A real CSV parser: history_segment values contain commas.
    reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""))
    header = next(reader)
    if header != RAW_COLUMNS:
        raise SystemExit(f"Unexpected columns: {header}")
    return [[customer_id, *row] for customer_id, row in enumerate(reader, start=1)]


def build_db(db_path: Path, rows: list[list]) -> None:
    """Create a fresh database at db_path by running the numbered SQL files."""
    connection = sqlite3.connect(db_path)
    try:
        for sql_file in sql_files(1, LAST_REAL_SQL):
            connection.executescript(sql_file.read_text(encoding="utf-8"))
            # The staging table exists after the first file; fill it before cleaning.
            if sql_file.name.startswith("01_"):
                placeholders = ",".join("?" * (len(RAW_COLUMNS) + 1))
                connection.executemany(
                    f"INSERT INTO raw_customers VALUES ({placeholders})", rows
                )
        connection.commit()
    finally:
        connection.close()


def add_simulated(db_path: Path, simulated_csv: Path) -> None:
    """Add the SIMULATED rows and the all-rows views (SQL files 09 onwards)."""
    if not simulated_csv.exists():
        raise SystemExit("Simulated data not found. Run: python src/simulate_customers.py")
    connection = sqlite3.connect(db_path)
    try:
        # This is a throw-away build on the local disk that is rebuilt if anything
        # fails, so skipping crash protection is safe and makes loading faster.
        connection.execute("PRAGMA journal_mode = OFF")
        connection.execute("PRAGMA synchronous = OFF")
        connection.execute("PRAGMA cache_size = -200000")  # up to about 200 MB of memory
        first, *rest = sql_files(LAST_REAL_SQL + 1, 99)
        connection.executescript(first.read_text(encoding="utf-8"))  # creates the table
        # Rows are streamed from the file, so memory use stays small.
        with open(simulated_csv, newline="", encoding="utf-8") as f:
            reader = csv.reader(f)
            header = next(reader)
            connection.executemany(
                f"INSERT INTO customers_simulated ({','.join(header)}) "
                f"VALUES ({','.join('?' * len(header))})", reader)
        # Indexes are built after loading, which is faster than updating them per row.
        for sql_file in rest:
            connection.executescript(sql_file.read_text(encoding="utf-8"))
        connection.commit()
    finally:
        connection.close()


def time_index(db_path: Path, out_dir: Path, repeats: int = 7) -> None:
    """Measure one selective query without and with its index, leaving the index in place.

    Timings depend on the computer and its file cache, so they differ between runs.
    """
    def run_sql(sql):
        # A new connection each time, so no query plan is reused after the index changes.
        connection = sqlite3.connect(db_path)
        try:
            rows = connection.execute(sql).fetchall()
            connection.commit()
            return rows
        finally:
            connection.close()

    def measure(label):
        plan = "; ".join(row[3] for row in run_sql(f"EXPLAIN QUERY PLAN {TIMED_QUERY}"))
        connection = sqlite3.connect(db_path)
        try:
            times = []
            for _ in range(repeats):
                start = time.perf_counter()
                connection.execute(TIMED_QUERY).fetchall()
                times.append(1000 * (time.perf_counter() - start))
        finally:
            connection.close()
        return [TIMED_QUERY, label, round(sorted(times)[repeats // 2], 1), repeats, plan]

    create_index = run_sql(
        f"SELECT sql FROM sqlite_master WHERE type = 'index' AND name = '{TIMED_INDEX}'")[0][0]
    run_sql(f"DROP INDEX {TIMED_INDEX}")
    without_index = measure("without index")
    run_sql(create_index)
    with_index = measure("with index")
    with open(out_dir / "scale_query_timings.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["query", "index", "median_ms", "runs", "query_plan"])
        writer.writerows([without_index, with_index])


def export_csvs(db_path: Path, out_dir: Path, exports: dict = EXPORTS) -> None:
    connection = sqlite3.connect(db_path)
    try:
        for name, (source, order_by) in exports.items():
            cursor = connection.execute(f"SELECT * FROM {source} ORDER BY {order_by}")
            with open(out_dir / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f, lineterminator="\n")
                writer.writerow(column[0] for column in cursor.description)
                writer.writerows(cursor)
    finally:
        connection.close()


def build(out_dir: Path = OUT_DIR, include_simulated: bool = False,
          simulated_csv: Path = SIMULATED_CSV) -> None:
    """Build the real-only database and CSVs; optionally add the simulated rows."""
    rows = read_raw(RAW_CSV)
    out_dir.mkdir(parents=True, exist_ok=True)
    # Work on the local temporary disk (the Windows drive is slow), then copy over.
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        db_path = tmp_dir / "campaign.db"
        build_db(db_path, rows)
        export_csvs(db_path, tmp_dir)
        names = ["campaign.db", *(f"{n}.csv" for n in EXPORTS)]
        if include_simulated:
            add_simulated(db_path, simulated_csv)
            export_csvs(db_path, tmp_dir, SCALE_EXPORTS)
            time_index(db_path, tmp_dir)
            names += [f"{n}.csv" for n in [*SCALE_EXPORTS, "scale_query_timings"]]
        for name in names:
            partial = out_dir / f"{name}.partial"
            shutil.copyfile(tmp_dir / name, partial)
            os.replace(partial, out_dir / name)  # no half-written outputs


if __name__ == "__main__":
    start = time.perf_counter()
    build(include_simulated=True)
    print(f"Built {OUT_DIR / 'campaign.db'} and {len(EXPORTS) + len(SCALE_EXPORTS) + 1} CSV files "
          f"in {time.perf_counter() - start:.1f} s")
