"""Create 936,000 SIMULATED customers so the pipeline can be shown on 1,000,000 rows.

Run:  python src/simulate_customers.py

These rows are not real people. They are a pipeline and scale check, never
evidence that the emails worked. Rules: docs/06_scale_up_spec.md.

The method in one minute:
  1. Profile: pick a real customer at random (with replacement) and copy their
     "before the email" columns. Copying a whole row keeps the real links between
     columns (for example, past spend and purchase category).
  2. Spend history: move it by a few percent, keeping it inside the same
     history_segment band. Customers at the 29.99 floor stay exactly there.
  3. Arm: draw one of the three arms with equal chance, ignoring the profile,
     which is what a randomised test does.
  4. Outcomes: find real customers in the SAME arm who look alike (same recency
     band, same purchase category, same side of $200 past spend), pick one at
     random and copy their visit, conversion and spend together. So a purchase
     always has a visit, and spend is always an amount somebody really spent.

What it cannot capture:
  - No new information. Every outcome is a copy of a real one, so similar lifts
    in the simulated rows are true by construction.
  - Effects of area, channel, newbie, exact recency and finer spend levels on
    outcomes are only kept as far as they go with the three matching columns.
  - Spend amounts never seen in the real data cannot appear, and nothing about
    new kinds of customer, later dates or other retailers is represented.
"""

import shutil
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd

import build_database

ROOT = Path(__file__).resolve().parents[1]
OUT_CSV = ROOT / "data" / "simulated" / "simulated_customers.csv"

N_SIMULATED = 936_000
SEED = 42
ARMS = ["Mens E-Mail", "Womens E-Mail", "No E-Mail"]
HISTORY_FLOOR = 29.99
HISTORY_SPLIT = 200        # "look alike" means the same side of this past spend
HISTORY_JITTER = 0.05      # typical relative change in history (about 5%)
MATCH_COLUMNS = ["recency_band", "prior_category", "high_history"]
OUTCOMES = ["visit", "conversion", "spend"]
COLUMNS = [
    "customer_id", "recency", "recency_band", "history_segment", "history", "mens",
    "womens", "prior_category", "zip_code", "newbie", "channel", "arm",
    "visit", "conversion", "spend", "data_source",
]


def load_real() -> pd.DataFrame:
    """The real customers, cleaned the same way as sql/02_clean.sql."""
    # read_raw also verifies that the raw file is the expected, unchanged one.
    rows = build_database.read_raw(build_database.RAW_CSV)
    real = pd.DataFrame(rows, columns=["customer_id", *build_database.RAW_COLUMNS])
    real = real.rename(columns={"segment": "arm"})
    for column in ["recency", "mens", "womens", "newbie", "visit", "conversion"]:
        real[column] = real[column].astype(int)
    real[["history", "spend"]] = real[["history", "spend"]].astype(float)
    real["zip_code"] = real["zip_code"].replace({"Surburban": "Suburban"})
    real["recency_band"] = np.select(
        [real.recency <= 3, real.recency <= 6, real.recency <= 9],
        ["1-3", "4-6", "7-9"], default="10-12")
    real["prior_category"] = np.select(
        [(real.mens == 1) & (real.womens == 1), real.mens == 1],
        ["Both", "Mens only"], default="Womens only")
    return real


def vary_history(history: np.ndarray, segment: pd.Series, real: pd.DataFrame,
                 rng: np.random.Generator) -> np.ndarray:
    """Jitter past spend without leaving its band or creating/removing floor rows."""
    above_floor = real[real.history > HISTORY_FLOOR]
    bounds = above_floor.groupby("history_segment").history.agg(["min", "max"])
    low = segment.map(bounds["min"]).to_numpy()
    high = segment.map(bounds["max"]).to_numpy()

    moved = history * np.exp(rng.normal(0, HISTORY_JITTER, len(history)))
    # Reflect values that crossed an edge back inside (clipping would pile them up on it).
    moved = np.where(moved < low, 2 * low - moved, moved)
    moved = np.where(moved > high, 2 * high - moved, moved)
    moved = np.round(np.clip(moved, low, high), 2)
    return np.where(history == HISTORY_FLOOR, HISTORY_FLOOR, moved)


def match_key(frame: pd.DataFrame) -> pd.MultiIndex:
    """Arm plus the columns that define customers who look alike."""
    keys = frame.assign(high_history=frame.history >= HISTORY_SPLIT)
    return pd.MultiIndex.from_frame(keys[["arm", *MATCH_COLUMNS]])


def pick_donors(simulated: pd.DataFrame, real: pd.DataFrame,
                rng: np.random.Generator) -> np.ndarray:
    """For every simulated customer, the row number of a random look-alike real one."""
    cells, real_cell = np.unique(match_key(real).to_flat_index().to_numpy(),
                                 return_inverse=True)
    cell_number = {cell: i for i, cell in enumerate(cells)}
    wanted = pd.Series(match_key(simulated).to_flat_index()).map(cell_number)
    if wanted.isna().any():
        raise SystemExit("A simulated customer has no real look-alike to copy.")
    wanted = wanted.to_numpy(dtype=np.int64)

    # Real row numbers sorted by cell: each cell is one block of this list.
    by_cell = np.argsort(real_cell, kind="stable")
    size = np.bincount(real_cell)
    start = np.cumsum(size) - size
    position = (rng.random(len(simulated)) * size[wanted]).astype(np.int64)
    return by_cell[start[wanted] + position]


def simulate(n: int = N_SIMULATED, seed: int = SEED, real: pd.DataFrame = None) -> pd.DataFrame:
    """Return n simulated customers. The same seed always gives the same rows."""
    real = load_real() if real is None else real
    rng = np.random.default_rng(seed)

    # 1. Profiles: whole real rows, sampled with replacement.
    simulated = real.iloc[rng.integers(0, len(real), n)].reset_index(drop=True)
    # 2. History varied within its own band.
    simulated["history"] = vary_history(
        simulated.history.to_numpy(), simulated.history_segment, real, rng)
    # 3. Arm at random, independent of the profile.
    simulated["arm"] = np.array(ARMS, dtype=object)[rng.integers(0, len(ARMS), n)]
    # 4. Outcomes copied from a real look-alike in the same arm.
    donors = pick_donors(simulated, real, rng)
    for column in OUTCOMES:
        simulated[column] = real[column].to_numpy()[donors]

    simulated["customer_id"] = np.arange(len(real) + 1, len(real) + n + 1)
    simulated["data_source"] = "Simulated"
    return simulated[COLUMNS]


def main(out_csv: Path = OUT_CSV) -> None:
    start = time.perf_counter()
    simulated = simulate()
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    # Write on the local temporary disk (the Windows drive is slow), then copy over.
    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / out_csv.name
        simulated.to_csv(local, index=False, float_format="%.2f", lineterminator="\n")
        partial = out_csv.with_name(out_csv.name + ".partial")
        shutil.copyfile(local, partial)
        partial.replace(out_csv)
    print(f"Wrote {len(simulated):,} SIMULATED customers to {out_csv} "
          f"({out_csv.stat().st_size / 1e6:.0f} MB) in {time.perf_counter() - start:.1f} s")


if __name__ == "__main__":
    main()
