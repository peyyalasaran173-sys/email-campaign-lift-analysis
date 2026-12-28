"""Write the executive (presentation) version of the Power BI project.

Same data and the same analysis measures as build_powerbi_report.py, with its own
page design. It writes only to powerbi/report_executive/; the plain project in
powerbi/report/ is not touched. Wording, unit and table measures come from
powerbi/measures_executive.dax.md.

The only model changes are display columns added in this copy's Power Query
(group names such as "Men's email", grid labels) and a dollar format on the two
cost axes. No source file or number changes.

    python src/build_executive_report.py

Each page function places its visuals on a 1280 x 720 canvas as (x, y, width,
height), with a 16 px margin and 12 px between cards. The pages are:
1 the answer, 2 does it pay, 3 should we target, 4 and 5 the appendix.

Running it again overwrites the generated files, including any changes made to
them in Power BI Desktop. The local data cache (.pbi/) is left alone.
"""

import json
import re
import shutil

import build_powerbi_report as base
from build_powerbi_report import (ARM_COLOURS, CONTROL, MENS, POWERBI, WOMENS, arm_filter, col, colour,
                                  field, lit, mea, member, props, write_json)

OUT = POWERBI / "report_executive"
NAME = "email_campaign_executive"
MODEL = OUT / f"{NAME}.SemanticModel"
REPORT = OUT / f"{NAME}.Report"

NAVY, CANVAS, CARD, BORDER = "#0b2545", "#eef2f7", "#ffffff", "#d5dce6"
INK, MUTED, GRID = "#16202e", "#4a5668", "#e1e6ee"
ALERT, ALERT_BG = "#8a1c1c", "#fdeeee"
FONT = "Segoe UI"
BOLD = "Segoe UI Semibold"

# The only font sizes in the report (points): one for each role.
HEADLINE = 20     # page headline
NUMBER = 28       # large figures
RECO = 16         # recommendations
TITLE = 13        # card and chart titles
BODY = 11         # body text, tables, data labels, header subtitle
NOTE = 10         # notes, axes, footers, navigation, legends, chart subtitles
AMBER = "#8a5300"  # the "test again" colour of the Decision colour measure

GROUPS = {MENS: "Men's email", WOMENS: "Women's email", CONTROL: "No email"}
FOOTER = ("Source: MineThatData email test, 2008, covering one retailer and the two weeks after a single "
          "email campaign.")
PAGE_NAMES = ["Summary", "Profitability", "Customer groups", "Method", "Statistics"]

# "How the analysis was done", page 4: (step, what was done, why)
STEPS = [
    ("1. The question",
     "Did the emails cause extra spend, or would customers have bought anyway?",
     "A sales report alone cannot separate the two."),
    ("2. Real, randomized data",
     "64,000 customers who had bought in the past year were split at random into men's email, women's email "
     "and no email.",
     "With a random split, the groups differ only by chance before the email."),
    ("3. Fairness checks",
     "Group sizes matched an equal split, and the groups looked alike before the emails went out.",
     "A lopsided split or unlike groups would make any difference unreliable."),
    ("4. Comparison with no email",
     "Average spend per customer in each email group, minus the no-email group, with a range checked a second "
     "way by resampling.",
     "All customers are counted, including non-buyers, so the comparison stays fair."),
    ("5. Profit and break-even",
     "Extra spend over two weeks, multiplied by the margin, less the cost of the email.",
     "Margin and cost are not in the data, so both are stated and can be changed."),
    ("6. Recommendation",
     "Roll out only if the extra spend is clear and estimated profit stays positive across its range.",
     "A rise in sales alone does not show that an email pays for itself."),
]
TOOLS = "Tools: SQL prepared and checked the data, Python ran the statistical tests and Power BI presents the results."
LIMITS = [
    "The data is from 2008 and one retailer, so the results may not hold today.",
    "It covers one email campaign and two weeks, so long-term effects and unsubscribes are unknown.",
    "Customer group results are exploratory: the groups are smaller and their ranges wider.",
    "The source names no currency. US dollars are assumed.",
]


# ------------------------------------------------------------------ model

def read_measures():
    """The analysis measures, then the presentation measures."""
    tables, measures = base.read_dax()
    text = (POWERBI / "measures_executive.dax.md").read_text(encoding="utf-8")
    for section in re.split(r"\n### ", text)[1:]:
        title = section.split("\n", 1)[0].strip()
        fmt = re.search(r"- Format: `([^`]+)`", section).group(1)
        name, dax = re.search(r"```dax\n(.*?)```", section, re.S).group(1).split("=", 1)
        if name.strip() != title or any(m["name"] == title for m in measures):
            raise ValueError(f"bad or duplicate measure '{title}'")
        measures.append({"name": title,
                         "description": section.split("\n", 1)[1].strip().split("\n", 1)[0],
                         "format": None if fmt == "Text (none)" else fmt, "dax": dax.strip("\n")})
    return tables, measures


def add_columns(query, columns):
    """Append text columns to a Power Query. columns: [(name, M expression)]."""
    code, typed = query
    head, last = code.rsplit("\nin\n", 1)
    step = last.strip()
    for i, (name, expression) in enumerate(columns):
        head += f',\n    Label{i} = Table.AddColumn({step}, "{name}", each {expression}, type text)'
        step = f"Label{i}"
        typed = typed + [(name, "type text")]
    return f"{head}\nin\n    {step}", typed


ORIGINAL_QUERIES = base.read_queries


def read_queries():
    folder, queries = ORIGINAL_QUERIES()
    queries["dim_arm"] = add_columns(queries["dim_arm"], [(
        "group_label", f'if [arm] = "{MENS}" then "{GROUPS[MENS]}" else if [arm] = "{WOMENS}" '
                       f'then "{GROUPS[WOMENS]}" else "{GROUPS[CONTROL]}"')])
    queries["results_segments"] = add_columns(queries["results_segments"], [(
        "segment_display", 'if [segment_label] = "Mens only" then "Men\'s products" else if '
                           '[segment_label] = "Womens only" then "Women\'s products" else if '
                           '[segment_label] = "Both" then "Men\'s and women\'s" else [segment_label]')])
    queries["results_scenarios"] = add_columns(queries["results_scenarios"], [
        ("margin_label", 'Number.ToText([margin_pct], "0", "en-US") & "%"'),
        ("cost_label", '"$" & Number.ToText([cost_per_email], "0.00", "en-US")')])
    return folder, queries


SORT_BY = {("dim_arm", "group_label"): "arm_sort",
           ("results_segments", "segment_display"): "segment_sort",
           ("results_scenarios", "margin_label"): "margin_pct",
           ("results_scenarios", "cost_label"): "cost_per_email"}
DOLLARS = {"Cost Assumption": ("Email cost", "double", "\\$0.00", False),
           "Cost Axis": ("Cost per email", "double", "\\$0.00", False)}


def build_model():
    """The original builder, with the extra measures, columns and formats swapped in."""
    tables, measures = read_measures()
    saved = base.read_dax, base.read_queries, base.MODEL, base.SORT_BY, base.CALCULATED_COLUMNS
    base.read_dax = lambda: (tables, measures)
    base.read_queries = read_queries
    base.MODEL = MODEL
    base.SORT_BY = base.SORT_BY | SORT_BY
    base.CALCULATED_COLUMNS = base.CALCULATED_COLUMNS | DOLLARS
    try:
        base.build_model()
    finally:
        base.read_dax, base.read_queries, base.MODEL, base.SORT_BY, base.CALCULATED_COLUMNS = saved


# ------------------------------------------------------------------ shared pieces

def measure_expr(name):
    return {"expr": field("Measure", "_Measures", name)}


def measure_colour(name):
    return {"solid": {"color": measure_expr(name)}}


def chrome(background=True, title=None, subtitle=None, title_size=TITLE, title_colour=INK, pad=(4, 4, 8, 8)):
    """Container settings: white rounded card with a border, or nothing at all."""
    top, bottom, left, right = pad
    out = {"background": [props(show=background, color=colour(CARD), transparency=0)],
           "border": [props(show=background, color=colour(BORDER), radius=8, width=1)],
           "dropShadow": [props(show=False)],
           "visualHeader": [props(show=False)],
           "padding": [props(top=top, bottom=bottom, left=left, right=right)],
           "title": [props(show=False)], "subTitle": [props(show=False)]}
    if title is not None:
        out["title"] = [props(show=True, text=title, fontSize=title_size, fontColor=colour(title_colour),
                              fontFamily=BOLD, titleWrap=True)]
    if subtitle is not None:
        out["subTitle"] = [props(show=True, text=subtitle, fontSize=NOTE, fontColor=colour(MUTED),
                                 fontFamily=FONT, titleWrap=True)]
    return out


class Page(base.Page):
    def place(self, name, kind, position, roles=None, objects=None, filters=None, sort=None, **card):
        self.add(name, kind, position, roles, None, objects, filters, sort)
        visual = self.visuals[-1]["visual"]
        visual["visualContainerObjects"] = chrome(**card)

    def panel(self, name, position, edge=BORDER):
        """A white card that transparent visuals sit on; same border and corners as every other card."""
        self.add(name, "textbox", position,
                 objects={"general": [{"properties": {"paragraphs": [{"textRuns": [{"value": " "}]}]}}]})
        card = chrome()
        card["border"] = [props(show=True, color=colour(edge), radius=8, width=1)]
        self.visuals[-1]["visual"]["visualContainerObjects"] = card

    def words(self, name, position, *paragraphs, background=None, align=None, pad=(0, 0, 4, 4)):
        """paragraphs: (text, size in points, colour, font)."""
        body = []
        for value, size, shade, font in paragraphs:
            paragraph = {"textRuns": [{"value": value, "textStyle": {
                "fontSize": f"{size}pt", "color": shade, "fontFamily": font}}]}
            if align:
                paragraph["horizontalTextAlignment"] = align
            body.append(paragraph)
        self.place(name, "textbox", position,
                   objects={"general": [{"properties": {"paragraphs": body}}]},
                   background=False, pad=pad)
        if background:
            self.visuals[-1]["visual"]["visualContainerObjects"]["background"] = [
                props(show=True, color=colour(background), transparency=0)]

    def figure(self, name, position, measure, size, shade=INK, arm=None, font=BOLD, background=False,
               **card):
        """One measure as large or small text. shade may be a measure name."""
        label_colour = colour(shade) if shade.startswith("#") else measure_colour(shade)
        self.place(name, "card", position, {"Values": [mea(measure)]},
                   objects={"labels": [props(fontSize=size, labelDisplayUnits=1, color=label_colour,
                                             fontFamily=font)],
                            "categoryLabels": [props(show=False)],
                            "wordWrap": [props(show=True)]},
                   filters=arm_filter(arm) if arm else None, background=background,
                   pad=(0, 0, 2, 2), **card)

    def grid_table(self, name, position, kind, roles, title, size=BODY, filters=None, sort=None,
                   extra=None, subtitle=None, padding=2):
        objects = {"columnHeaders": [props(fontSize=size, fontFamily=BOLD, fontColor=colour(NAVY),
                                           backColor=colour("#e8edf5"), wordWrap=True,
                                           columnAdjustment="growToFit", autoSizeColumnWidth=True)],
                   "values": [props(fontSize=size, fontFamily=FONT, fontColorPrimary=colour(INK),
                                    fontColorSecondary=colour(INK), backColorPrimary=colour(CARD),
                                    backColorSecondary=colour("#f6f8fb"))],
                   "grid": [props(rowPadding=padding, gridHorizontal=True, gridHorizontalColor=colour(GRID),
                                  outlineColor=colour(BORDER), textSize=size)]}
        if kind == "tableEx":
            objects["total"] = [props(totals=False)]
        else:
            objects["subTotals"] = [props(rowSubtotals=False, columnSubtotals=False)]
            objects["rowHeaders"] = [props(fontSize=size, fontFamily=FONT, fontColor=colour(INK))]
        for key, value in (extra or {}).items():
            objects[key] = objects.get(key, []) + value
        self.add(name, kind, position, roles, None, objects, filters, sort)
        visual = self.visuals[-1]["visual"]
        visual["visualContainerObjects"] = chrome(title=title, subtitle=subtitle) | {
            "stylePreset": [props(name="None")]} | base.NO_BUTTONS


def footer(p, text):
    p.words("ftr", (16, 692, 1248, 26), (text, NOTE, MUTED, FONT))


def value_axis(**values):
    return [props(labelColor=colour(MUTED), fontSize=NOTE, gridlineColor=colour(GRID), **values)]


def category_axis(**values):
    return [props(labelColor=colour(MUTED), fontSize=NOTE, **values)]


def legend():
    return [props(show=True, position="Top", showTitle=False, fontSize=NOTE, labelColor=colour(MUTED))]


def header(p, headline, subtitle):
    """Navy band: the finding as a headline, one line of context, and the page buttons.

    headline is fixed text, or a measure expression when it depends on a control. A textbox
    cannot show a measure, so the measure is then the title of an otherwise empty card
    laid over the first line.
    """
    fixed = isinstance(headline, str)
    p.words("hdr", (0, 0, 1280, 84),
            (headline if fixed else " ", HEADLINE, "#ffffff", BOLD), (subtitle, BODY, "#c9d6ea", FONT),
            background=NAVY, pad=(10, 4, 16, 596))
    if not fixed:
        p.place("head", "card", (8, 4, 678, 46), {"Values": [mea("Header spacer")]},
                objects={"labels": [props(fontSize=NOTE, color=colour(NAVY))],
                         "categoryLabels": [props(show=False)]},
                background=False, title=headline, title_size=HEADLINE, title_colour="#ffffff",
                pad=(6, 0, 8, 0))
    state = lambda name, **values: props(selector={"id": name}, **values)
    text = dict(fontSize=NOTE, fontFamily=BOLD)
    p.add("nav", "pageNavigator", (690, 24, 574, 36), objects={
        "layout": [props(orientation=lit(2), rowCount={"expr": {"Literal": {"Value": "1L"}}},
                         columnCount={"expr": {"Literal": {"Value": f"{len(PAGE_NAMES)}L"}}}, cellPadding=2)],
        "shape": [props(tileShape="rectangleRounded", roundEdge=6)],
        "fill": [props(show=True),
                 state("default", fillColor=colour("#1c3a63"), transparency=0),
                 state("hover", fillColor=colour("#2d5187"), transparency=0),
                 state("selected", fillColor=colour("#ffffff"), transparency=0)],
        "text": [props(show=True),
                 state("default", fontColor=colour("#ffffff"), **text),
                 state("hover", fontColor=colour("#ffffff"), **text),
                 state("selected", fontColor=colour(NAVY), **text)],
        "outline": [props(show=False)]})
    p.visuals[-1]["visual"]["visualContainerObjects"] = chrome(background=False, pad=(0, 0, 0, 0))


def emails_column():
    return col("dim_arm", "group_label", active=True, displayName="Email")


def group_points(*arms):
    return [props(selector=member("dim_arm", "group_label", GROUPS[a]), fill=colour(ARM_COLOURS[a]))
            for a in arms]


def by_arm_sort():
    return col("dim_arm", "group_label")


def no_cross_filtering(p):
    """Clicking a chart or table during a presentation must not change the others."""
    data = [v for v in p.visuals if "query" in v["visual"] and v["visual"]["visualType"] != "slicer"]
    sources = [v for v in data if v["visual"]["visualType"] != "card"]
    p.interactions += [{"source": s["name"], "target": t["name"], "type": "NoFilter"}
                       for s in sources for t in data if s is not t]


# ------------------------------------------------------------------ page 1: the answer

def page_summary():
    p = Page("p1", PAGE_NAMES[0])
    header(p, "Men's email more than doubled spend per customer",
           "Results from a randomized test of 64,000 customers over two weeks.")

    per = "per 1,000 customers emailed"
    kpis = [("k1", "Men's email: extra sales", "Extra sales per 1,000", MENS, per,
             "Sales confidence note"),
            ("k2", "Women's email: extra sales", "Extra sales per 1,000", WOMENS, per,
             "Sales range note"),
            ("k3", "Men's email: estimated profit", "Profit per 1,000", MENS, per,
             "Profit range note"),
            ("k4", "Men's email: break-even cost", "Break-even cost per email", MENS,
             "approximate cost per email at break-even", "Break-even range note")]
    for i, (key, label, measure, arm, unit, note) in enumerate(kpis):
        x = 16 + i * 315
        p.panel(f"{key}a", (x, 96, 303, 134))
        p.words(f"{key}b", (x + 8, 99, 287, 30), (label, TITLE, INK, BOLD), align="center")
        p.figure(f"{key}c", (x + 8, 129, 287, 51), measure, NUMBER, ARM_COLOURS[arm], arm)
        p.words(f"{key}u", (x + 8, 180, 287, 24), (unit, NOTE, MUTED, FONT), align="center")
        p.figure(f"{key}d", (x + 8, 204, 287, 24), note, NOTE, MUTED, arm, FONT)
    p.figure("asm", (16, 236, 1248, 24), "Summary assumption line", NOTE, MUTED, font=FONT)

    p.panel("da", (16, 266, 464, 282), edge=NAVY)
    p.words("db", (28, 272, 440, 30), ("Recommendation", TITLE, INK, BOLD))
    for key, arm, y in [("m", MENS, 308), ("w", WOMENS, 398)]:
        p.figure(f"d{key}1", (24, y, 448, 36), "Recommendation headline", RECO, "Decision colour", arm)
        p.figure(f"d{key}2", (28, y + 36, 440, 40), "Recommendation reason", BODY, INK, arm, FONT)
    p.figure("dx", (28, 490, 440, 50), "Email comparison sentence", NOTE, MUTED, font=FONT)

    p.panel("na", (16, 560, 464, 124))
    p.words("nb", (28, 564, 440, 118),
            ("Next steps", TITLE, INK, BOLD),
            ("1. Confirm the actual profit margin and the cost of one email.", BODY, INK, FONT),
            ("2. Roll out the men's email, keeping a comparison group that receives no email.", BODY, INK, FONT),
            ("3. Retest the women's email with a larger group of customers.", BODY, INK, FONT))

    p.place("spend", "clusteredColumnChart", (492, 266, 396, 418),
            {"Category": [emails_column()], "Y": [mea("Spend per customer")]},
            objects={"valueAxis": value_axis(start=0, show=False, gridlineShow=False, showAxisTitle=False),
                     "categoryAxis": category_axis(showAxisTitle=False, innerPadding=25),
                     "dataPoint": group_points(MENS, WOMENS, CONTROL),
                     "labels": [props(show=True, labelDisplayUnits=1, labelPrecision=2, fontSize=BODY,
                                      color=colour(INK))]},
            sort=by_arm_sort(), title="Average spend per customer",
            subtitle="Over two weeks, including customers who bought nothing.")
    for name, y, measure, label, title in [
            ("visit", 266, "Visit rate", "Share who visited", "Share who visited the website"),
            ("buy", 481, "Purchase rate", "Share who bought", "Share who made a purchase")]:
        p.place(name, "clusteredBarChart", (900, y, 364, 203),
                {"Category": [emails_column()], "Y": [mea(measure, displayName=label)]},
                objects={"valueAxis": value_axis(start=0, show=False, gridlineShow=False, showAxisTitle=False),
                         "categoryAxis": category_axis(showAxisTitle=False, innerPadding=20),
                         "dataPoint": group_points(MENS, WOMENS, CONTROL),
                         "labels": [props(show=True, labelDisplayUnits=1, fontSize=BODY, color=colour(INK))]},
                sort=by_arm_sort(), title=title)
    footer(p, FOOTER)
    no_cross_filtering(p)
    return p


# ------------------------------------------------------------------ page 2: does it pay

def page_profit():
    p = Page("p2", PAGE_NAMES[1])
    header(p, measure_expr("Profit headline"),
           "Margin and email cost were not part of the test. Change them below to see the effect.")

    for name, x, table, column, title, value in [
            ("sm", 16, "Margin Assumption", "Margin", "Assumed margin", 0.4),
            ("sc", 244, "Cost Assumption", "Email cost", "Assumed cost per email", 0.1)]:
        p.slicer(name, (x, 96, 216, 80), table, column, None, value, "Dropdown")
        visual = p.visuals[-1]["visual"]
        visual["visualContainerObjects"] = chrome(title=title, pad=(2, 2, 8, 8))
        visual["objects"]["items"] = [props(textSize=BODY, fontColor=colour(INK))]
    p.panel("ra", (472, 96, 792, 80), edge=NAVY)
    p.words("rb", (482, 97, 772, 29), ("Recommendation at the selected values", TITLE, INK, BOLD),
            align="center")
    for key, arm, x in [("rcm", MENS, 482), ("rcw", WOMENS, 868)]:
        p.figure(key, (x, 126, 386, 29), "Recommendation headline", RECO, "Decision colour", arm)
    p.figure("rd", (482, 155, 772, 20), "Selected values line", NOTE, MUTED, font=FONT)

    series = ["Curve profit per 1,000", "Curve profit per 1,000 low", "Curve profit per 1,000 high"]
    names = ["Estimated profit", "Low end of range", "High end of range"]
    subtitle = "Profit per 1,000 customers emailed. Solid line: estimate. Dashed lines: 95% confidence range."
    for name, x, arm in [("chm", 16, MENS), ("chw", 646, WOMENS)]:
        styles = [props(showMarker=False),
                  props(selector={"metadata": f"_Measures.{series[0]}"}, lineStyle="solid", strokeWidth=4)]
        styles += [props(selector={"metadata": f"_Measures.{s}"}, lineStyle="dashed", strokeWidth=2)
                   for s in series[1:]]
        p.place(name, "lineChart", (x, 188, 618, 278),
                {"Category": [col("Cost Axis", "Cost per email", active=True, displayName="Cost per email")],
                 "Y": [mea(s, displayName=n) for s, n in zip(series, names)]},
                objects={"categoryAxis": category_axis(axisType="Scalar", showAxisTitle=True,
                                                       titleText="Cost per email", titleFontSize=NOTE,
                                                       titleColor=colour(MUTED), labelPrecision=2,
                                                       labelDisplayUnits=1),
                         # holds every margin from 20% to 60% and every cost, the same on both charts
                         "valueAxis": value_axis(start=-500, end=700, showAxisTitle=False,
                                                 labelDisplayUnits=1),
                         "dataPoint": [props(selector={"metadata": f"_Measures.{s}"},
                                             fill=colour(ARM_COLOURS[arm])) for s in series],
                         "lineStyles": styles,
                         "legend": [props(show=False)],
                         "y1AxisReferenceLine": [props(
                             selector={"id": "1"}, show=True, value=0, displayName="No profit or loss",
                             lineColor=colour(INK), style="solid", width=1, transparency=0)],
                         "xAxisReferenceLine": [props(
                             selector={"id": "2"}, show=True, value=measure_expr("Break-even cost"),
                             displayName="Break-even", lineColor=colour(INK), style="dashed", width=2,
                             transparency=0, dataLabelShow=True, dataLabelText="Name",
                             dataLabelColor=colour(INK), dataLabelHorizontalPosition="left")]},
                filters=arm_filter(arm), sort=col("Cost Axis", "Cost per email"),
                title=measure_expr("Profit chart heading"), subtitle=subtitle)

    for key, arm, y in [("bm", MENS, 478), ("bw", WOMENS, 587)]:
        p.panel(f"{key}a", (16, y, 312, 97))
        p.figure(f"{key}b", (20, y, 304, 24), "Break-even card heading", TITLE, INK, arm)
        p.figure(f"{key}c", (20, y + 24, 304, 51), "Break-even cost per email", NUMBER, ARM_COLOURS[arm], arm)
        p.figure(f"{key}d", (20, y + 75, 304, 22), "Break-even margin note", NOTE, MUTED, arm, FONT)

    p.grid_table("grid", (340, 478, 924, 206), "pivotTable",
                 {"Rows": [col("results_scenarios", "margin_label", active=True, displayName="Margin")],
                  "Columns": [col("results_scenarios", "cost_label", active=True,
                                  displayName="Cost per email")],
                  "Values": [mea("Grid plain decision", displayName="Decision")]},
                 "Decision by margin (rows) and cost per email (columns)",
                 subtitle="Each cell: men's email / women's email. Green: at least one rollout. "
                          "Amber: retest at best. Grey: do not send either.",
                 padding=0,
                 extra={"values": [props(selector={"data": [{"dataViewWildcard": {"matchingOption": 1}}],
                                                   "metadata": "_Measures.Grid plain decision"},
                                         backColor=measure_colour("Grid colour"))],
                        "columnHeaders": [props(alignment="Center")]})
    footer(p, FOOTER)
    no_cross_filtering(p)
    return p


# ------------------------------------------------------------------ page 3: should we target

def page_groups():
    p = Page("p3", PAGE_NAMES[2])
    header(p, "No basis yet for targeting specific customer groups",
           "The test found no clear difference between groups in the extra spend from either email.")

    p.slicer("sl", (16, 96, 300, 80), "results_segments", "dimension_label", None,
             "Months since purchase", "Dropdown")
    visual = p.visuals[-1]["visual"]
    visual["query"]["queryState"]["Values"]["projections"][0]["displayName"] = "Customer grouping"
    visual["visualContainerObjects"] = chrome(title="Compare customers by", pad=(2, 2, 8, 8))
    visual["objects"]["items"] = [props(textSize=BODY, fontColor=colour(INK))]
    p.panel("na", (328, 96, 936, 80), edge=NAVY)
    p.figure("nb", (338, 108, 916, 56), "Group takeaway", RECO, AMBER)

    measures = ["Group extra sales", "Group extra sales low", "Group extra sales high"]
    category = col("results_segments", "segment_display", active=True, displayName="Customer group")
    p.place("seg", "clusteredColumnChart", (16, 188, 1248, 266),
            {"Category": [category], "Series": [col("dim_arm", "group_label", displayName="Email")],
             "Y": [mea(measures[0], displayName="Extra sales")]},
            objects={"valueAxis": value_axis(showAxisTitle=False, labelDisplayUnits=1),
                     "categoryAxis": category_axis(showAxisTitle=True, innerPadding=25,
                                                   titleText=measure_expr("Group axis title"),
                                                   titleFontSize=NOTE, titleColor=colour(MUTED)),
                     "labels": [props(show=False)], "legend": legend(),
                     "dataPoint": group_points(MENS, WOMENS),
                     "error": base.error_objects(*measures)},
            filters=arm_filter(MENS, WOMENS), sort=col("results_segments", "segment_display"),
            title=measure_expr("Group chart title"),
            subtitle="Compared with similar customers who received no email. Black lines: 95% confidence range.")
    p.grid_table("det", (16, 466, 1248, 218), "pivotTable",
                 {"Rows": [col("dim_arm", "group_label", active=True, displayName="Email")],
                  "Columns": [col("results_segments", "segment_display", active=True,
                                  displayName="Customer group")],
                  "Values": [mea("Group table cell", displayName="Result")]},
                 measure_expr("Group table title"),
                 filters=arm_filter(MENS, WOMENS),
                 sort=col("results_segments", "segment_display"), padding=1,
                 extra={"values": [props(wordWrap=True)], "columnHeaders": [props(alignment="Center")]})
    footer(p, FOOTER)
    no_cross_filtering(p)
    return p


# ------------------------------------------------------------------ page 4: how the analysis was done

def page_method():
    p = Page("p4", PAGE_NAMES[3])
    header(p, "Appendix: how the analysis was done",
           "Each step, and the reason for it, using real test data.")

    for i, (title, what, why) in enumerate(STEPS):
        y = 96 + i * 68
        p.panel(f"s{i}a", (16, y, 1248, 64))
        p.words(f"s{i}b", (28, y + 12, 272, 30), (title, TITLE, INK, BOLD))
        p.words(f"s{i}c", (308, y + 12, 540, 46), (what, BODY, INK, FONT))
        p.words(f"s{i}d", (884, y + 12, 368, 46), (f"Why: {why}", NOTE, MUTED, FONT))
    p.panel("toa", (16, 508, 1248, 36), edge=NAVY)
    p.words("tob", (28, 513, 1224, 28), (TOOLS, BODY, INK, FONT), align="center")
    p.panel("lia", (16, 556, 1248, 128))
    p.words("lib", (28, 562, 1224, 118), ("Limits of this test", TITLE, INK, BOLD),
            *[(f"• {line}", BODY, INK, FONT) for line in LIMITS])
    footer(p, FOOTER)
    return p


# ------------------------------------------------------------------ page 5: statistics, then data scale

def page_statistics():
    p = Page("p5", PAGE_NAMES[4])
    header(p, "Appendix: statistical results",
           "The tests behind the findings, followed by a separate data scale check.")

    email = col("dim_arm", "group_label", displayName="Email")
    p.grid_table("main", (16, 96, 616, 134), "tableEx",
                 {"Values": [email, mea("Extra spend per customer", displayName="Extra spend"),
                             mea("Extra spend range text", displayName="95% confidence range"),
                             mea("Holm p text", displayName="Adjusted p-value")]},
                 "Extra spend per customer compared with no email", filters=arm_filter(MENS, WOMENS),
                 sort=by_arm_sort(), padding=1)
    p.grid_table("rate", (16, 240, 616, 184), "tableEx",
                 {"Values": [email, col("results_secondary", "metric_label", displayName="Measure"),
                             mea("Rate difference", displayName="Difference (points)"),
                             mea("Rate range text", displayName="Range (points)")]},
                 "Visit and purchase rates compared with no email", filters=arm_filter(MENS, WOMENS),
                 sort=by_arm_sort(), padding=1)
    p.panel("vsa", (16, 434, 616, 56))
    p.figure("vsb", (74, 437, 500, 50), "Email comparison sentence", NOTE, MUTED, font=FONT)
    p.grid_table("grp", (648, 96, 616, 394), "tableEx",
                 {"Values": [col("results_interactions", "dimension_label", displayName="Customers grouped by"),
                             email,
                             mea("Group adjusted p", displayName="Adjusted p-value"),
                             col("results_interactions", "differs_after_correction",
                                 displayName="Clear difference?")]},
                 "Do the effects differ between customer groups?",
                 subtitle="Adjusted for the number of comparisons. Below 0.05 would count as clear.",
                 sort=col("results_interactions", "dimension_label"), padding=1)

    # small, separate and last: the simulated data
    p.panel("boxa", (16, 502, 1248, 182), edge=ALERT)
    p.words("boxw", (28, 506, 1224, 36),
            ("Data scale check: 936,000 of 1,000,000 rows are simulated and are not evidence about the emails.",
             TITLE, INK, BOLD), background=ALERT_BG, align="center", pad=(4, 2, 8, 8))
    for i, (key, label, measure) in enumerate([
            ("s1", "Real customers in the test", "Customers"),
            ("s2", "Simulated rows added", "Scale simulated rows"),
            ("s3", "Rows processed in total", "Scale total rows")]):
        x = 28 + i * 408
        p.words(f"{key}b", (x, 543, 408, 30), (label, TITLE, INK, BOLD), align="center")
        p.figure(f"{key}c", (x, 574, 408, 52), measure, NUMBER, NAVY)
    p.words("boxn", (28, 630, 1224, 50),
            ("Each simulated row copies a real customer's profile, is given an email group at random and takes "
             "the result of a similar real customer in that group.", NOTE, MUTED, FONT),
            ("It shows only that the reporting handles a larger file. It adds no new information.",
             NOTE, MUTED, FONT), align="center")
    footer(p, FOOTER)
    no_cross_filtering(p)
    return p


# ------------------------------------------------------------------ project

def pages():
    return [page_summary(), page_profit(), page_groups(), page_method(), page_statistics()]


def theme():
    data = json.loads((POWERBI / "theme.json").read_text(encoding="utf-8"))
    data["name"] = "Email Campaign Executive"
    data["foreground"] = INK
    data["textClasses"] = {kind: {"fontFace": face, "color": INK, "fontSize": size} for kind, face, size in
                           [("label", FONT, NOTE), ("title", BOLD, TITLE), ("header", BOLD, BODY),
                            ("callout", BOLD, NUMBER)]}
    return data


def build_report():
    definition = REPORT / "definition"
    shutil.rmtree(definition, ignore_errors=True)
    built = pages()
    version = base.BASE_THEME

    write_json(REPORT / "definition.pbir", {
        "$schema": base.S_PBIR, "version": "4.0",
        "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    write_json(REPORT / "StaticResources" / "RegisteredResources" / "theme.json", theme())
    base_theme = REPORT / "StaticResources" / "SharedResources" / "BaseThemes" / f"{version}.json"
    if not base_theme.exists():
        base_theme.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(base.BASE_THEME_SOURCE, base_theme)
    at_import = {"visual": "2.4.0", "report": "3.0.0", "page": "2.0.0"}
    write_json(definition / "version.json", {"$schema": base.S_VERSION, "version": "2.0.0"})
    write_json(definition / "report.json", {
        "$schema": base.S_REPORT,
        "themeCollection": {
            "baseTheme": {"name": version, "type": "SharedResources", "reportVersionAtImport": at_import},
            "customTheme": {"name": "theme.json", "type": "RegisteredResources",
                            "reportVersionAtImport": at_import}},
        # the filter pane would show the raw group codes, so it is hidden for presenting
        "objects": {"outspacePane": [props(visible=False, expanded=False)]},
        "resourcePackages": [{"name": "SharedResources", "type": "SharedResources",
                              "items": [{"name": version, "path": f"BaseThemes/{version}.json",
                                         "type": "BaseTheme"}]},
                             {"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": "theme.json", "path": "theme.json",
                                         "type": "CustomTheme"}]}]})
    write_json(definition / "pages" / "pages.json", {
        "$schema": base.S_PAGES, "pageOrder": [p.key for p in built], "activePageName": built[0].key})
    canvas = [props(color=colour(CANVAS), transparency=0)]
    for page in built:
        folder = definition / "pages" / page.key
        data = {"$schema": base.S_PAGE, "name": page.key, "displayName": page.title,
                "displayOption": "FitToPage", "width": 1280, "height": 720,
                "objects": {"background": canvas, "outspace": canvas}}
        if page.interactions:
            data["visualInteractions"] = page.interactions
        write_json(folder / "page.json", data)
        for visual in page.visuals:
            write_json(folder / "visuals" / visual["name"] / "visual.json", visual)


def main():
    build_model()
    build_report()
    write_json(OUT / f"{NAME}.pbip", {
        "$schema": base.S_PBIP, "version": "1.0",
        "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
        "settings": {"enableAutoRecovery": True}})
    print(f"Power BI project written to {OUT}")


if __name__ == "__main__":
    main()
