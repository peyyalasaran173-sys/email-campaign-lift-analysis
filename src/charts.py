"""Charts for the email campaign analysis, saved to reports/figures/.

Each function takes the result tables from analysis.run_analysis() and returns a
matplotlib figure. Titles are written from the numbers, so they cannot drift.
"""

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FuncFormatter

import analysis

FIGURE_DIR = analysis.ROOT / "reports" / "figures"

# Colour-blind safe blue and orange; each email keeps its colour in every chart.
COLORS = {"Mens E-Mail": "#257de0", "Womens E-Mail": "#f47230"}
MARKERS = {"Mens E-Mail": "o", "Womens E-Mail": "s"}  # so colour is not the only cue
INK = "#191919"
MUTED = "#666666"

STYLE = {
    "figure.dpi": 110, "savefig.dpi": 150, "font.size": 10,
    "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#bbbbbb", "axes.labelcolor": INK, "text.color": INK,
    "xtick.color": MUTED, "ytick.color": MUTED, "legend.frameon": False,
}

SEGMENT_NAMES = {"recency_band": "Months since purchase", "history_segment": "Past-year spend",
                 "channel": "Past channel", "zip_code": "Area",
                 "newbie": "New or established", "prior_category": "Past category"}


def money(value, digits=2):
    """Dollar text. The backslash stops matplotlib reading $ as maths."""
    sign = "-" if value < 0 else ""
    return f"{sign}\\${abs(value):.{digits}f}"


def _interval(ax, position, estimate, low, high, arm, horizontal=False, size=8, label=None):
    """Draw one estimate with its confidence interval."""
    error = [[estimate - low], [high - estimate]]
    x, y = (estimate, position) if horizontal else (position, estimate)
    ax.errorbar(x, y, **{"xerr" if horizontal else "yerr": error}, fmt=MARKERS[arm],
                color=COLORS[arm], markersize=size, linewidth=2, capsize=4, label=label)


def spend_lift_chart(results):
    table = results["stats_primary"]
    fig, ax = plt.subplots(figsize=(7.5, 4.8), layout="constrained")
    for i, row in enumerate(table.itertuples()):
        _interval(ax, i, row.spend_lift, row.ci_low, row.ci_high, row.arm)
        ax.annotate(f"{money(row.spend_lift)}\n({money(row.ci_low)} to {money(row.ci_high)})",
                    (i, row.spend_lift), xytext=(14, 0), textcoords="offset points", va="center")
    ax.axhline(0, color=MUTED, linewidth=1, linestyle="--")
    ax.set_xticks(range(len(table)), table.arm)
    ax.set_xlim(-0.5, len(table) - 0.1)
    ax.set_ylim(bottom=min(-0.05, table.ci_low.min() - 0.05), top=table.ci_high.max() * 1.1)
    ax.set_ylabel("Extra spend per customer vs No E-Mail (dollars)")
    raised = (table.ci_low > 0).all()
    title = ("Both emails raised spend per customer" if raised
             else "Extra spend per customer is not clearly positive for both emails")
    ax.set_title(title)
    ax.set_xlabel("95% Welch confidence intervals, two-week window, not adjusted for two tests",
                  color=MUTED, fontsize=9)
    return fig


def rate_lift_chart(results):
    table = results["stats_secondary"]
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 4.4), layout="constrained")
    panels = [("conversion_rate", "Purchase rate"), ("visit_rate", "Website visit rate")]
    for ax, (metric, name) in zip(axes, panels):
        rows = table[(table.metric == metric) & table.comparison.str.endswith(analysis.CONTROL)]
        for i, row in enumerate(rows.itertuples()):
            arm = row.comparison.split(" vs ")[0]
            _interval(ax, i, row.difference, row.ci_low, row.ci_high, arm)
            ax.annotate(f"+{row.difference:.2f}" if row.difference > 0 else f"{row.difference:.2f}",
                        (i, row.difference), xytext=(10, 0), textcoords="offset points", va="center")
        ax.axhline(0, color=MUTED, linewidth=1, linestyle="--")
        ax.set_xticks(range(len(rows)), [c.split(" vs ")[0] for c in rows.comparison])
        ax.set_xlim(-0.5, len(rows) - 0.5)
        ax.set_ylim(min(0, rows.ci_low.min()) - rows.ci_high.max() * 0.05, rows.ci_high.max() * 1.12)
        ax.set_title(name, fontsize=11)
        ax.set_ylabel("Lift vs No E-Mail (percentage points)")
    rates = table[table.metric.str.endswith("_rate") & table.comparison.str.endswith(analysis.CONTROL)]
    title = ("Both emails brought more visits and more purchases" if (rates.ci_low > 0).all()
             else "Visit and purchase lifts are not all clearly positive")
    fig.suptitle(f"{title} (95% CIs, secondary metrics)", fontweight="bold", fontsize=12)
    return fig


def segment_forest_chart(results):
    table = results["stats_segments"]
    levels = list(dict.fromkeys(zip(table.dimension, table.segment_value)))
    positions, headers, y, previous = {}, [], 0, None
    for dimension, value in levels:
        if dimension != previous:
            headers.append((y, SEGMENT_NAMES[dimension]))
            y += 1
            previous = dimension
        positions[(dimension, value)] = y
        y += 1

    fig, axes = plt.subplots(1, 2, figsize=(11, 10.5), sharey=True, sharex=True,
                             layout="constrained")
    overall = results["stats_primary"].set_index("arm")
    for ax, arm in zip(axes, analysis.EMAIL_ARMS):
        for row in table[table.arm == arm].itertuples():
            _interval(ax, positions[(row.dimension, row.segment_value)], row.spend_lift,
                      row.ci_low, row.ci_high, arm, horizontal=True, size=5)
        ax.axvline(0, color=MUTED, linewidth=1, linestyle="--")
        ax.axvline(overall.spend_lift[arm], color=COLORS[arm], linewidth=1, linestyle=":")
        ax.set_title(arm, fontsize=11)
        ax.set_xlabel("Extra spend per customer (dollars)")

    labels = {pos: value.split(") ")[-1].replace("$", "\\$") for (_, value), pos in positions.items()}
    labels.update(dict(headers))
    axes[0].set_yticks(sorted(labels), [labels[k] for k in sorted(labels)])
    header_positions = {pos for pos, _ in headers}
    for position, text in zip(sorted(labels), axes[0].get_yticklabels()):
        if position in header_positions:
            text.set_fontweight("bold")
            text.set_color(INK)
    axes[0].set_ylim(y - 0.4, -0.8)

    flagged = int(results["stats_interactions"].differs_after_bh.sum())
    total = len(results["stats_interactions"])
    title = ("No clear evidence that the lift differs between segments" if flagged == 0
             else f"{flagged} of {total} interaction tests suggest the lift differs by segment")
    fig.suptitle(f"EXPLORATORY: {title}\n95% CIs; dotted line = lift over all customers; "
                 f"interaction tests corrected with Benjamini-Hochberg", fontweight="bold")
    return fig


def profit_chart(results):
    """Profit per email as the cost changes, at the assumed base margin."""
    table = results["stats_primary"]
    margin = analysis.BASE_MARGIN
    max_cost = max(0.5, margin * table.ci_high.max() * 1.1)
    costs = np.linspace(0, max_cost, 200)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8), sharey=True, layout="constrained")
    for ax, row in zip(axes, table.itertuples()):
        color = COLORS[row.arm]
        ax.fill_between(costs, margin * row.ci_low - costs, margin * row.ci_high - costs,
                        color=color, alpha=0.18, linewidth=0, label="95% CI")
        ax.plot(costs, margin * row.spend_lift - costs, color=color, linewidth=2, label="Estimate")
        ax.axhline(0, color=MUTED, linewidth=1, linestyle="--")
        breakeven = margin * row.spend_lift
        ax.plot([breakeven], [0], MARKERS[row.arm], color=color, markersize=9)
        ax.annotate(f"Break-even cost {money(breakeven)}\n(CI {money(margin * row.ci_low)} to "
                    f"{money(margin * row.ci_high)})", (breakeven, 0), xytext=(0.97, 0.95),
                    textcoords="axes fraction", ha="right", va="top",
                    arrowprops={"arrowstyle": "-", "color": MUTED})
        ax.axvline(analysis.BASE_COST, color=MUTED, linewidth=1, linestyle=":")
        ax.annotate(f"assumed cost {money(analysis.BASE_COST)}", (analysis.BASE_COST, 0),
                    xycoords=("data", "axes fraction"), xytext=(4, 6),
                    textcoords="offset points", color=MUTED, fontsize=9)
        ax.set_title(row.arm, fontsize=11)
        ax.set_xlabel("Cost per email (dollars, assumed)")
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.2f}"))
        ax.legend(loc="lower left", bbox_to_anchor=(0, 0.08))
    axes[0].set_ylim(top=margin * table.ci_high.max() * 1.45)
    axes[0].set_ylabel("Extra profit per email (dollars)")
    text = " and ".join(f"{money(margin * r.spend_lift)} ({r.arm.split()[0]})"
                        for r in table.itertuples())
    fig.suptitle(f"SCENARIO at an assumed {margin:.0%} margin: an email pays for itself "
                 f"up to a cost of about {text}", fontweight="bold", fontsize=11.5)
    return fig


def sample_size_chart(results):
    baseline, sd, n_now = analysis.planning_inputs()
    mde = results["stats_mde"].set_index("metric").mde
    table = results["stats_sample_size"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), layout="constrained")
    panels = [
        ("conversion", "Purchase rate lift to detect (percentage points)",
         lambda x: analysis.n_per_arm_conversion(baseline, x / 100), f"{mde['conversion']:.2f} points"),
        ("spend", "Spend lift to detect (dollars per customer)",
         lambda x: analysis.n_per_arm_spend(x, sd), money(mde["spend"])),
    ]
    for ax, (metric, label, formula, mde_text) in zip(axes, panels):
        points = table[table.metric == metric]
        x = np.linspace(points.lift.min(), points.lift.max(), 300)
        ax.plot(x, [formula(v) for v in x], color=INK, linewidth=2)
        ax.plot(points.lift, points.n_per_arm, "o", color=INK, markersize=6)
        ax.axhline(n_now, color=MUTED, linestyle="--", linewidth=1)
        ax.plot([mde[metric]], [n_now], "D", color=INK, markerfacecolor="white", markersize=8)
        ax.annotate(f"This test: {n_now:,} per arm,\nsmallest detectable lift {mde_text}",
                    (mde[metric], n_now), xytext=(0.97, 0.80), textcoords="axes fraction",
                    ha="right", va="top", arrowprops={"arrowstyle": "-", "color": MUTED})
        ax.set_yscale("log")
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
        ax.set_xlabel(label)
        ax.set_ylabel("Customers needed per arm (log scale)")
    fig.suptitle("Halving the lift you want to detect needs about four times as many customers\n"
                 "Planning assumptions: 80% power, two-sided alpha 0.05, one comparison, "
                 "baseline from No E-Mail", fontweight="bold", fontsize=11.5)
    return fig


CHARTS = {
    "01_spend_lift": spend_lift_chart,
    "02_rate_lifts": rate_lift_chart,
    "03_segments_exploratory": segment_forest_chart,
    "04_profit_breakeven": profit_chart,
    "05_sample_size": sample_size_chart,
}


def draw(name, results):
    """Build one chart by name."""
    with plt.rc_context(STYLE):
        return CHARTS[name](results)


def save_all(results):
    """Save every chart as a PNG and return the file paths."""
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    paths = []
    for name in CHARTS:
        with plt.rc_context(STYLE):
            fig = CHARTS[name](results)
            path = FIGURE_DIR / f"{name}.png"
            fig.savefig(path, facecolor="white")
        plt.close(fig)
        paths.append(path)
    return paths
