"""Chart comparing REAL and SIMULATED customers: reports/figures/06_real_vs_simulated.png.

Run:  python src/scale_chart.py     (after python src/build_database.py)

Descriptive only: no intervals or tests, and nothing here is evidence that the
emails worked.
"""

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import analysis  # noqa: E402
import charts  # noqa: E402

OUT_PNG = charts.FIGURE_DIR / "06_real_vs_simulated.png"
# Not the blue and orange of the other charts: there they mean the two emails.
# The hatch marks SIMULATED without relying on colour.
STYLES = {"Real": {"color": "#4a3aa7"},
          "Simulated": {"color": "#1baf7a", "hatch": "///", "edgecolor": "white"}}
LABELS = {"Real": "Real (64,000)", "Simulated": "Simulated (936,000, generated)"}
ARMS = [*analysis.EMAIL_ARMS, analysis.CONTROL]


def paired_bars(ax, names, values, text):
    """Two bars per name (real, simulated), each labelled with its value."""
    x = np.arange(len(names))
    for offset, source in zip([-0.2, 0.2], STYLES):
        bars = ax.bar(x + offset, values[source], width=0.37, label=LABELS[source],
                      linewidth=0, **STYLES[source])
        ax.bar_label(bars, [text.format(v) for v in values[source]], padding=2, fontsize=8)
    ax.set_xticks(x, names)
    ax.set_ylim(0, 1.16 * max(max(v) for v in values.values()))
    ax.tick_params(axis="x", length=0)


def draw():
    # Read the SQL exports: re-running the views on 1,000,000 rows from the slow
    # Windows drive would take minutes.
    shares = pd.read_csv(analysis.OUT_DIR / "scale_profile_shares.csv",
                         dtype={"level": str}).set_index(["dimension", "level"])
    metrics = pd.read_csv(analysis.OUT_DIR / "scale_arm_metrics.csv").set_index(
        ["data_source", "arm"])
    columns = {"Real": "real_share", "Simulated": "simulated_share"}

    def share(dimension, levels):
        return {source: (100 * shares.loc[dimension].loc[levels, column]).tolist()
                for source, column in columns.items()}

    def metric(column, scale):
        return {source: (scale * metrics.loc[source].loc[ARMS, column]).tolist()
                for source in columns}

    with plt.rc_context(charts.STYLE):
        fig, axes = plt.subplots(2, 2, figsize=(11, 7.8), layout="constrained")
        segments = sorted(shares.loc["history_segment"].index)
        paired_bars(axes[0, 0], ["\\$0-\n100", "\\$100-\n200", "\\$200-\n350", "\\$350-\n500",
                                 "\\$500-\n750", "\\$750-\n1,000", "\\$1,000\n+"],
                    share("history_segment", segments), "{:.0f}")
        axes[0, 0].set_title("Profile: past-year spend (% of customers)")
        categories = ["Mens only", "Womens only", "Both"]
        paired_bars(axes[0, 1], categories, share("prior_category", categories), "{:.1f}")
        axes[0, 1].set_title("Profile: past category (% of customers)")
        paired_bars(axes[1, 0], ARMS, metric("visit_rate", 100), "{:.1f}%")
        axes[1, 0].set_title("Outcome: website visit rate (%)")
        paired_bars(axes[1, 1], ARMS, metric("mean_spend", 1), "\\${:.2f}")
        axes[1, 1].set_title("Outcome: mean spend per customer (dollars)")

        axes[0, 0].legend(loc="upper right")
        fig.suptitle("Real vs SIMULATED customers: the generated rows resemble the real ones",
                     x=0.01, ha="left", fontsize=14, fontweight="bold")
        fig.supxlabel("Simulated rows are generated from the real data, not real people. Similar "
                      "outcomes are expected by construction and are not evidence about the emails.",
                      fontsize=9, color=charts.MUTED)
        fig.savefig(OUT_PNG)
    plt.close(fig)


if __name__ == "__main__":
    draw()
    print(f"Wrote {OUT_PNG}")
