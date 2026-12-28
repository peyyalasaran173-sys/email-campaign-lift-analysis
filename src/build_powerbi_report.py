"""Write the Power BI project (PBIP: TMDL model + PBIR report) into powerbi/report/.

DAX comes from powerbi/measures.dax.md, Power Query from powerbi/model_reference.md
and the theme from powerbi/theme.json, so the project cannot drift from them.
Layout follows sections 6 to 9 of the guide. One difference: the two page 2
slicers are single-select dropdowns, because the single-value slider did not load
its range from a project written outside Power BI Desktop.

    python src/build_powerbi_report.py

Running it again overwrites the generated files, including any changes made to
them in Power BI Desktop. The local data cache (.pbi/) is left alone.
"""

import json
import re
import shutil
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POWERBI = ROOT / "powerbi"
OUT = POWERBI / "report"
NAME = "email_campaign"
MODEL = OUT / f"{NAME}.SemanticModel"
REPORT = OUT / f"{NAME}.Report"

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/"
S_PBIP = SCHEMA + "pbip/pbipProperties/1.0.0/schema.json"
S_PBISM = SCHEMA + "item/semanticModel/definitionProperties/1.0.0/schema.json"
S_PBIR = SCHEMA + "item/report/definitionProperties/2.0.0/schema.json"
S_DEF = SCHEMA + "item/report/definition/"
S_VERSION = S_DEF + "versionMetadata/1.0.0/schema.json"
S_REPORT = S_DEF + "report/3.0.0/schema.json"
S_PAGES = S_DEF + "pagesMetadata/1.0.0/schema.json"
S_PAGE = S_DEF + "page/2.0.0/schema.json"
S_VISUAL = S_DEF + "visualContainer/2.4.0/schema.json"

# Power BI will not load a PBIR report without a base theme. The file ships with
# Power BI Desktop; a copy is kept in the report, as Desktop itself does.
BASE_THEME = "CY26SU12"
BASE_THEME_SOURCE = Path("/mnt/c/Program Files/Microsoft Power BI Desktop/bin/WebView2Resources/"
                         "minerva/sharedresources/BaseThemes") / f"{BASE_THEME}.json"

MENS, WOMENS, CONTROL = "Mens E-Mail", "Womens E-Mail", "No E-Mail"
ARM_COLOURS = {MENS: "#257de0", WOMENS: "#f47230", CONTROL: "#666666"}
SOURCE_COLOURS = {"Real": "#333333", "Simulated": "#bbbbbb"}


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_json(path, obj):
    write(path, json.dumps(obj, indent=2) + "\n")


def guid(key):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "email-campaign/" + key))


# ------------------------------------------------------------------ sources

def read_dax():
    """Return (calculated tables {name: dax}, measures [dict]) from measures.dax.md."""
    text = (POWERBI / "measures.dax.md").read_text(encoding="utf-8")
    head, body = text.split("\n## Measures", 1)
    tables = {}
    for block in re.findall(r"```dax\n(.*?)```", head, re.S):
        name, dax = block.split("=", 1)
        tables[name.strip()] = dax.strip("\n")
    measures = []
    for section in re.split(r"\n### ", body)[1:]:
        title = section.split("\n", 1)[0].strip()
        description = section.split("\n", 1)[1].strip().split("\n", 1)[0]
        fmt = re.search(r"- Format: `([^`]+)`", section).group(1)
        block = re.search(r"```dax\n(.*?)```", section, re.S).group(1)
        name, dax = block.split("=", 1)
        if name.strip() != title:
            raise ValueError(f"heading '{title}' does not match measure '{name.strip()}'")
        measures.append({"name": title, "description": description,
                         "format": None if fmt == "Text (none)" else fmt,
                         "dax": dax.strip("\n")})
    return tables, measures


def read_queries():
    """Return (DataFolder literal, {table: (m code, [(column, m type)])}) from the guide."""
    text = (POWERBI / "model_reference.md").read_text(encoding="utf-8")
    folder = re.search(r'name the query exactly `DataFolder`.*?\n```\n(.*?)\n```', text, re.S).group(1)
    queries = {}
    for name, code in re.findall(r"### (\w+) \([^)]*\)\n\n```m\n(.*?)```", text, re.S):
        typed = re.findall(r'\{"(\w+)", ([\w. ]+)\}', code)
        kept = re.search(r"Table\.SelectColumns\(Typed, \{(.*?)\}\)", code)
        if kept:
            types = dict(typed)
            typed = [(c, types[c]) for c in re.findall(r'"(\w+)"', kept.group(1))]
        queries[name] = (code.rstrip("\n"), typed)
    return folder.strip(), queries


# ------------------------------------------------------------------ semantic model

M_TYPES = {"Int64.Type": "int64", "type number": "double", "type text": "string"}
SORT_BY = {("dim_arm", "arm"): "arm_sort",
           ("dim_source", "data_source"): "source_sort",
           ("results_secondary", "metric_label"): "metric_sort",
           ("results_segments", "dimension_label"): "dimension_sort",
           ("results_segments", "segment_label"): "segment_sort",
           ("results_interactions", "dimension_label"): "dimension_sort"}
RELATIONSHIPS = [("fact_customers", "arm", "dim_arm"), ("results_primary", "arm", "dim_arm"),
                 ("results_secondary", "arm", "dim_arm"), ("results_segments", "arm", "dim_arm"),
                 ("results_interactions", "arm", "dim_arm"),
                 ("fact_customers", "data_source", "dim_source")]
HIDDEN = {(t, c) for t, c, _ in RELATIONSHIPS}
COLUMN_FORMATS = {("results_secondary", "lift_pp"): "0.00",
                  ("results_secondary", "ci_low_pp"): "0.00",
                  ("results_secondary", "ci_high_pp"): "0.00",
                  ("results_interactions", "p_value"): "0.000",
                  ("results_interactions", "p_bh"): "0.000",
                  ("results_scenarios", "cost_per_email"): "0.00",
                  ("results_segments", "n"): "#,0",
                  ("results_segments", "control_n"): "#,0"}
CALCULATED_COLUMNS = {"Margin Assumption": ("Margin", "double", "0%", False),
                      "Cost Assumption": ("Email cost", "double", "0.00", False),
                      "Cost Axis": ("Cost per email", "double", "0.00", False),
                      "_Measures": ("Holder", "int64", "0", True)}


def q(name):
    return name if re.fullmatch(r"[A-Za-z_]\w*", name) else "'" + name.replace("'", "''") + "'"


def indent(code, tabs):
    return "\n".join("\t" * tabs + line if line.strip() else "" for line in code.split("\n"))


def column_tmdl(table, column, kind, fmt, hidden, source):
    lines = [f"\tcolumn {q(column)}", f"\t\tdataType: {kind}"]
    if hidden:
        lines.append("\t\tisHidden")
    if fmt:
        lines.append(f"\t\tformatString: {fmt}")
    lines.append(f"\t\tlineageTag: {guid(table + '.' + column)}")
    lines.append("\t\tsummarizeBy: none")
    if source.startswith("["):
        lines.append("\t\tisNameInferred")
    lines.append(f"\t\tsourceColumn: {source}")
    if (table, column) in SORT_BY:
        lines.append(f"\t\tsortByColumn: {q(SORT_BY[table, column])}")
    return "\n".join(lines) + "\n"


def build_model():
    calc_tables, measures = read_dax()
    folder, queries = read_queries()
    shutil.rmtree(MODEL / "definition", ignore_errors=True)
    definition = MODEL / "definition"

    write_json(MODEL / "definition.pbism", {"$schema": S_PBISM, "version": "4.2", "settings": {}})
    write(definition / "database.tmdl", "database\n\tcompatibilityLevel: 1600\n")

    names = list(queries) + list(calc_tables)
    model = ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
             "\tsourceQueryCulture: en-US", "",
             "annotation __PBI_TimeIntelligenceEnabled = 0", ""]
    model += [f"ref table {q(n)}" for n in names]
    write(definition / "model.tmdl", "\n".join(model) + "\n")

    write(definition / "expressions.tmdl",
          f"expression DataFolder = {folder}\n\tlineageTag: {guid('DataFolder')}\n")

    rels = []
    for table, column, dim in RELATIONSHIPS:
        rels.append(f"relationship {guid('rel.' + table + '.' + column)}\n"
                    f"\tfromColumn: {table}.{column}\n\ttoColumn: {dim}.{column}\n")
    write(definition / "relationships.tmdl", "\n".join(rels))

    for table, (code, columns) in queries.items():
        parts = [f"table {table}\n\tlineageTag: {guid(table)}\n"]
        for column, m_type in columns:
            kind = M_TYPES[m_type.strip()]
            fmt = COLUMN_FORMATS.get((table, column)) or ("0" if kind == "int64" else None)
            hidden = column.endswith("_sort") or (table, column) in HIDDEN
            parts.append(column_tmdl(table, column, kind, fmt, hidden, column))
        parts.append(f"\tpartition {table} = m\n\t\tmode: import\n\t\tsource =\n{indent(code, 4)}\n")
        write(definition / "tables" / f"{table}.tmdl", "\n".join(parts))

    for table, dax in calc_tables.items():
        column, kind, fmt, hidden = CALCULATED_COLUMNS[table]
        parts = [f"table {q(table)}\n\tlineageTag: {guid(table)}\n"]
        if table == "_Measures":
            for m in measures:
                text = [f"\t/// {m['description']}",
                        f"\tmeasure {q(m['name'])} =", indent(m["dax"], 3)]
                if m["format"]:
                    text.append(f"\t\tformatString: {m['format']}")
                text.append(f"\t\tlineageTag: {guid('measure.' + m['name'])}")
                parts.append("\n".join(text) + "\n")
        parts.append(column_tmdl(table, column, kind, fmt, hidden, f"[{column}]"))
        parts.append(f"\tpartition {q(table)} = calculated\n\t\tmode: import\n\t\tsource =\n{indent(dax, 4)}\n")
        write(definition / "tables" / f"{table}.tmdl", "\n".join(parts))


# ------------------------------------------------------------------ report helpers

def lit(value):
    if isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, str):
        text = "'" + value.replace("'", "''") + "'"
    else:
        text = f"{value}D"
    return {"expr": {"Literal": {"Value": text}}}


def colour(value):
    return {"solid": {"color": lit(value)}}


def props(selector=None, **values):
    converted = {}
    for key, value in values.items():
        converted[key] = value if isinstance(value, dict) else lit(value)
    item = {"properties": converted}
    if selector:
        item["selector"] = selector
    return item


def field(kind, table, name):
    return {kind: {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def col(table, name, **extra):
    return {"field": field("Column", table, name), "queryRef": f"{table}.{name}",
            "nativeQueryRef": name, **extra}


def mea(name, **extra):
    return {"field": field("Measure", "_Measures", name), "queryRef": f"_Measures.{name}",
            "nativeQueryRef": name, **extra}


def in_condition(alias, column, values):
    literals = [[lit(v)["expr"]] for v in values]
    return {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": alias}},
                                               "Property": column}}],
                   "Values": literals}}


def semantic_filter(table, column, values):
    return {"Version": 2, "From": [{"Name": "t", "Entity": table, "Type": 0}],
            "Where": [{"Condition": in_condition("t", column, values)}]}


def arm_filter(*arms):
    return ("dim_arm", "arm", list(arms))


def member(table, column, value):
    """Selector for one value of a category or legend."""
    return {"data": [{"scopeId": {"Comparison": {
        "ComparisonKind": 0, "Left": field("Column", table, column),
        "Right": lit(value)["expr"]}}}]}


# the Sort / Filter buttons inside a table or matrix take the room its rows need
NO_BUTTONS = {"actionButtonSection": [{"properties": {"show": {"expr": {"Literal": {"Value": "false"}}}}}]}


class Page:
    def __init__(self, key, title):
        self.key, self.title = key, title
        self.visuals, self.interactions = [], []

    def add(self, name, kind, position, roles=None, title=None, objects=None,
            filters=None, sort=None, container_objects=None):
        x, y, w, h = position
        order = len(self.visuals) * 1000
        visual = {"visualType": kind}
        if roles:
            query = {"queryState": {role: {"projections": items} for role, items in roles.items()}}
            if sort:
                query["sortDefinition"] = {"sort": [{"field": sort["field"], "direction": "Ascending"}],
                                           "isDefaultSort": False}
            visual["query"] = query
        if objects:
            visual["objects"] = objects
        container = {"title": [props(show=False)], "subTitle": [props(show=False)]}
        if title:
            container["title"] = [props(show=True, text=title, fontSize=11, titleWrap=True)]
        visual["visualContainerObjects"] = container | (container_objects or {})
        visual["drillFilterOtherVisuals"] = True
        data = {"$schema": S_VISUAL, "name": f"{self.key}_{name}",
                "position": {"x": x, "y": y, "z": order, "width": w, "height": h, "tabOrder": order},
                "visual": visual}
        if filters:
            table, column, values = filters
            data["filterConfig"] = {"filters": [{
                "name": f"{self.key}_{name}_filter", "field": field("Column", table, column),
                "type": "Categorical", "filter": semantic_filter(table, column, values)}]}
        self.visuals.append(data)

    def text(self, name, position, *paragraphs):
        """paragraphs: (text, size in points, bold)."""
        body = []
        for value, size, bold in paragraphs:
            style = {"fontSize": f"{size}pt"}
            if bold:
                style["fontWeight"] = "bold"
            body.append({"textRuns": [{"value": value, "textStyle": style}]})
        self.add(name, "textbox", position,
                 objects={"general": [{"properties": {"paragraphs": body}}]})

    def card(self, name, position, measure, title=None, size=16, label=None):
        projection = mea(measure, **({"displayName": label} if label else {}))
        self.add(name, "card", position, {"Values": [projection]}, title,
                 objects={"labels": [props(fontSize=size, labelDisplayUnits=1)],
                          "categoryLabels": [props(show=False)],
                          "wordWrap": [props(show=True)]})

    def table(self, name, position, fields, title, filters=None, size=10, widths=None, sort=None):
        objects = {"total": [props(totals=False)],
                   "columnHeaders": [props(wordWrap=True, fontSize=size)],
                   "values": [props(wordWrap=True, fontSize=size)]}
        if widths:
            objects["columnHeaders"] = [props(wordWrap=True, fontSize=size, autoSizeColumnWidth=False)]
            objects["columnWidth"] = [props(selector={"metadata": f["queryRef"]}, value=width)
                                      for f, width in zip(fields, widths)]
        self.add(name, "tableEx", position, {"Values": fields}, title, objects, filters, sort,
                 NO_BUTTONS)

    def slicer(self, name, position, table, column, title, value, mode):
        objects = {"data": [props(mode=mode)],
                   "selection": [props(strictSingleSelect=True)],
                   "header": [props(show=False)],
                   "general": [{"properties": {"filter": {"filter": semantic_filter(table, column, [value])}}}]}
        self.add(name, "slicer", position, {"Values": [col(table, column, active=True)]}, title, objects)


def axis(**values):
    return [props(**values)]


def bar_objects(**extra):
    return {"valueAxis": axis(start=0, showAxisTitle=False), "categoryAxis": axis(showAxisTitle=False),
            "labels": [props(show=True, labelDisplayUnits=1, fontSize=9)], **extra}


def error_bar(measure, low, high):
    return props(
        selector={"data": [{"dataViewWildcard": {"matchingOption": 0}}],
                  "metadata": f"_Measures.{measure}", "highlightMatching": 1},
        errorRange={"kind": "ErrorRange", "explicit": {
            "isRelative": lit(False),
            "upperBound": {"expr": field("Measure", "_Measures", high)},
            "lowerBound": {"expr": field("Measure", "_Measures", low)}}},
    )


def error_objects(measure, low, high):
    bar = error_bar(measure, low, high)
    style = props(selector={"metadata": f"_Measures.{measure}"}, enabled=True, barShow=True,
                  barColor=colour("#191919"), barWidth=2, markerShow=True,
                  markerShape="dash", markerSize=6)
    return [bar, style]


# ------------------------------------------------------------------ pages

def page_results():
    p = Page("p1", "Results and recommendation")
    emails = arm_filter(MENS, WOMENS)
    arm = col("dim_arm", "arm", displayName="Email")
    p.text("A", (20, 4, 1240, 74),
           ("Did the emails cause extra spend? Yes for both; the case for sending is clear only for Mens", 18, True),
           ("Randomized test, 64,000 customers, two weeks after one send", 11, False))
    p.card("B", (20, 80, 820, 82), "Overall recommendation", "Recommendation (base case)", 20)
    p.card("C", (850, 80, 410, 82), "Assumption label", "Assumptions behind the recommendation", 11)
    p.add("D", "card", (20, 170, 400, 82), {"Values": [mea("Spend lift summary")]},
          "Mens E-Mail: extra spend per customer",
          {"labels": [props(fontSize=16)], "categoryLabels": [props(show=False)],
           "wordWrap": [props(show=True)]}, arm_filter(MENS))
    p.add("E", "card", (430, 170, 400, 82), {"Values": [mea("Spend lift summary")]},
          "Womens E-Mail: extra spend per customer",
          {"labels": [props(fontSize=16)], "categoryLabels": [props(show=False)],
           "wordWrap": [props(show=True)]}, arm_filter(WOMENS))
    p.card("F", (840, 170, 420, 82), "Mens vs Womens spend text", "Head to head", 9)
    p.add("G", "clusteredColumnChart", (20, 260, 500, 232),
          {"Category": [col("dim_arm", "arm", active=True)], "Y": [mea("Spend lift")]},
          "Extra spend per customer vs No E-Mail (95% CI)",
          bar_objects(
              dataPoint=[props(selector=member("dim_arm", "arm", a), fill=colour(ARM_COLOURS[a]))
                         for a in (MENS, WOMENS)],
              labels=[props(show=True, labelDisplayUnits=1, labelPrecision=2, fontSize=9,
                            labelPosition="InsideBase", color=colour("#ffffff"))],
              error=error_objects("Spend lift", "Spend lift CI low", "Spend lift CI high")),
          emails, col("dim_arm", "arm"))
    for name, x, measure, title in [("H1", 530, "Visit rate", "Visit rate by arm"),
                                    ("H2", 900, "Purchase rate", "Purchase rate by arm")]:
        p.add(name, "clusteredColumnChart", (x, 260, 360, 232),
              {"Category": [col("dim_arm", "arm", active=True)], "Y": [mea(measure)]}, title,
              bar_objects(dataPoint=[props(selector=member("dim_arm", "arm", a), fill=colour(c))
                                     for a, c in ARM_COLOURS.items()]),
              sort=col("dim_arm", "arm"))
    p.table("I", (20, 498, 620, 166),
            [arm, mea("Spend lift", displayName="Spend lift"), mea("Holm p text", displayName="Holm p"),
             mea("Profit per email", displayName="Profit"),
             mea("Profit per email CI low", displayName="Profit CI low"),
             mea("Profit per email CI high", displayName="Profit CI high"), mea("Decision")],
            "Decision per email", emails, size=9)
    p.table("J", (650, 498, 610, 166),
            [arm, col("results_secondary", "metric_label", displayName="Metric"),
             col("results_secondary", "lift_pp", displayName="Lift"),
             col("results_secondary", "ci_low_pp", displayName="CI low"),
             col("results_secondary", "ci_high_pp", displayName="CI high")],
            "Rate lifts vs No E-Mail, percentage points (secondary, unadjusted)", size=8,
            sort=col("dim_arm", "arm"))
    p.text("K", (20, 668, 1240, 44),
           ("Real customers only (64,000). 2008 data, one unnamed retailer, one send, two-week window. "
            "No unsubscribes or long-term effects. Margin and cost are assumptions.", 10, False))
    return p


def page_profit():
    p = Page("p2", "Profit and break-even")
    emails = arm_filter(MENS, WOMENS)
    p.text("A", (20, 6, 1240, 48),
           ("Profit and break-even: margin and cost are ASSUMPTIONS, not data", 20, True))
    p.slicer("B", (20, 56, 300, 84), "Margin Assumption", "Margin", "Assumed margin", 0.4, "Dropdown")
    p.slicer("C", (330, 56, 300, 84), "Cost Assumption", "Email cost", "Assumed cost per email ($)", 0.1, "Dropdown")
    p.card("D", (640, 56, 620, 80), "Assumption label", size=13)
    p.card("E", (20, 144, 1240, 60), "Overall recommendation", "Recommendation at these assumptions", 16)
    p.table("F", (20, 205, 1240, 114),
            [col("dim_arm", "arm", displayName="Email"),
             mea("Profit per email", displayName="Profit"),
             mea("Profit per email CI low", displayName="Profit CI low"),
             mea("Profit per email CI high", displayName="Profit CI high"),
             mea("Break-even cost"),
             mea("Break-even margin summary", displayName="Break-even margin"),
             mea("Break-even extra spend"), mea("Verdict"), mea("Decision")],
            "Per email (scenario)", emails, size=9)
    for name, x, arm_name in [("G", 20, MENS), ("H", 650, WOMENS)]:
        series = ["Curve profit", "Curve profit CI low", "Curve profit CI high"]
        names = ["Profit", "CI low", "CI high"]
        shade = ARM_COLOURS[arm_name]
        styles = [props(selector={"metadata": f"_Measures.{series[0]}"}, lineStyle="solid", strokeWidth=3)]
        styles += [props(selector={"metadata": f"_Measures.{s}"}, lineStyle="dashed", strokeWidth=1)
                   for s in series[1:]]
        styles.insert(0, props(showMarker=False))
        p.add(name, "lineChart", (x, 320, 610, 218),
              {"Category": [col("Cost Axis", "Cost per email", active=True)],
               "Y": [mea(s, displayName=n) for s, n in zip(series, names)]},
              f"{arm_name}: profit per email as cost changes (scenario)",
              {"categoryAxis": axis(axisType="Scalar", showAxisTitle=True),
               "valueAxis": axis(start=-0.55, end=0.7, showAxisTitle=False),
               "dataPoint": [props(selector={"metadata": f"_Measures.{s}"}, fill=colour(shade)) for s in series],
               "lineStyles": styles,
               "legend": [props(show=True, position="Top", showTitle=False)],
               "y1AxisReferenceLine": [props(selector={"id": "1"}, show=True, value=0,
                                             displayName="break-even", lineColor=colour("#191919"),
                                             style="solid", transparency=0, dataLabelShow=True,
                                             dataLabelText="Name", dataLabelColor=colour("#191919"),
                                             dataLabelHorizontalPosition="right")]},
              arm_filter(arm_name), col("Cost Axis", "Cost per email"))
    p.add("I", "pivotTable", (20, 540, 1240, 172),
          {"Rows": [col("results_scenarios", "margin_pct", active=True, displayName="Margin %")],
           "Columns": [col("results_scenarios", "cost_per_email", active=True, displayName="Cost $")],
           "Values": [mea("Grid decision")]},
          "Decisions on the grid: assumed margin % (rows) by assumed cost $ (columns). M = Mens, W = Womens",
          container_objects=NO_BUTTONS, objects={"subTotals": [props(rowSubtotals=False, columnSubtotals=False)],
           "columnHeaders": [props(fontSize=8, wordWrap=True)],
           "rowHeaders": [props(fontSize=8)],
           "values": [props(fontSize=8, wordWrap=True)],
           "grid": [props(rowPadding=0)]})
    return p


def page_segments():
    p = Page("p3", "Segments (exploratory)")
    p.text("A", (20, 6, 1240, 48),
           ("Customer segments (EXPLORATORY): no clear evidence the email works differently by segment", 18, True))
    p.slicer("B", (20, 58, 320, 74), "results_segments", "dimension_label", "Segment by",
             "Months since purchase", "Dropdown")
    p.card("C", (350, 58, 910, 74), "Interaction note", size=12)
    segment = col("results_segments", "segment_label", active=True)
    p.add("D", "clusteredColumnChart", (20, 136, 1240, 250),
          {"Category": [segment], "Series": [col("dim_arm", "arm")], "Y": [mea("Segment lift")]},
          "Exploratory: extra spend per customer (95% CI)",
          {"valueAxis": axis(showAxisTitle=False), "categoryAxis": axis(showAxisTitle=False),
           "labels": [props(show=False)], "legend": [props(show=True, position="Top", showTitle=False)],
           "dataPoint": [props(selector=member("dim_arm", "arm", a), fill=colour(ARM_COLOURS[a]))
                         for a in (MENS, WOMENS)],
           "error": error_objects("Segment lift", "Segment lift CI low", "Segment lift CI high")},
          arm_filter(MENS, WOMENS), col("results_segments", "segment_label"))
    p.table("E", (20, 390, 800, 276),
            [col("results_segments", "segment_label", displayName="Segment"),
             col("dim_arm", "arm", displayName="Email"),
             col("results_segments", "n", displayName="n"),
             col("results_segments", "control_n", displayName="control n"),
             mea("Segment lift", displayName="Lift"),
             mea("Segment lift CI low", displayName="CI low"),
             mea("Segment lift CI high", displayName="CI high")],
            "Exploratory detail", size=9, sort=col("results_segments", "segment_label"))
    p.table("F", (830, 390, 430, 278),
            [col("results_interactions", "dimension_label", displayName="Segment by"),
             col("dim_arm", "arm", displayName="Email"),
             col("results_interactions", "p_value", displayName="p"),
             col("results_interactions", "p_bh", displayName="p (BH)"),
             col("results_interactions", "differs_after_correction", displayName="Differs?")],
            "Does the lift differ across levels? (all 12 tests)", size=8,
            sort=col("results_interactions", "dimension_label"))
    p.interactions.append({"source": "p3_B", "target": "p3_F", "type": "NoFilter"})
    p.text("G", (20, 668, 1240, 46),
           ("An interval that excludes zero in one segment but not another is not evidence that the segments "
            "differ. Small segments have wide intervals. Do not target or exclude customers from these "
            "results alone.", 10, False))
    return p


def page_scale():
    p = Page("p4", "Scale check (SIMULATED)")
    p.text("A", (20, 4, 1240, 48), ("Scale check: real vs simulated customers", 20, True))
    p.text("B", (20, 54, 1240, 48), ("936,000 of 1,000,000 rows are SIMULATED. Not evidence about the emails.", 18, True))
    p.card("C", (20, 108, 400, 86), "Scale total rows", "All rows (real + simulated)", 28)
    p.card("D", (430, 108, 400, 86), "Scale simulated rows", "SIMULATED rows", 28)
    p.card("E", (840, 108, 420, 86), "Scale share simulated", "Share SIMULATED", 28)
    p.table("F", (20, 200, 1240, 194),
            [col("dim_source", "data_source", displayName="Source"),
             col("dim_arm", "arm", displayName="Email"),
             mea("Scale rows", displayName="Rows"), mea("Scale visit rate", displayName="Visit rate"),
             mea("Scale purchase rate", displayName="Purchase rate"),
             mea("Scale mean spend", displayName="Mean spend")],
            "By source and email (descriptive only)", sort=col("dim_source", "data_source"))
    for name, x, w, measure, title in [
            ("G", 20, 400, "Scale visit rate", "Visit rate: Real vs Simulated"),
            ("H", 430, 400, "Scale purchase rate", "Purchase rate: Real vs Simulated"),
            ("I", 840, 420, "Scale mean spend", "Mean spend: Real vs Simulated")]:
        p.add(name, "clusteredColumnChart", (x, 400, w, 262),
              {"Category": [col("dim_arm", "arm", active=True)],
               "Series": [col("dim_source", "data_source")], "Y": [mea(measure)]}, title,
              bar_objects(
                  dataPoint=[props(selector=member("dim_source", "data_source", s), fill=colour(c))
                             for s, c in SOURCE_COLOURS.items()],
                  labels=[props(show=True, labelDisplayUnits=1, fontSize=8)],
                  legend=[props(show=True, position="Top", showTitle=False)]),
              sort=col("dim_arm", "arm"))
    p.text("J", (20, 668, 1240, 46),
           ("Simulated customers are generated from patterns in the real 64,000, so similar rates and "
            "differences are true by construction. They check the pipeline, not the emails.", 10, False))
    return p


def build_report():
    definition = REPORT / "definition"
    shutil.rmtree(definition, ignore_errors=True)
    theme = json.loads((POWERBI / "theme.json").read_text(encoding="utf-8"))
    pages = [page_results(), page_profit(), page_segments(), page_scale()]

    write_json(REPORT / "definition.pbir", {
        "$schema": S_PBIR, "version": "4.0",
        "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    write_json(REPORT / "StaticResources" / "RegisteredResources" / "theme.json", theme)
    base = REPORT / "StaticResources" / "SharedResources" / "BaseThemes" / f"{BASE_THEME}.json"
    if not base.exists():
        base.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(BASE_THEME_SOURCE, base)
    at_import = {"visual": "2.4.0", "report": "3.0.0", "page": "2.0.0"}
    write_json(definition / "version.json", {"$schema": S_VERSION, "version": "2.0.0"})
    write_json(definition / "report.json", {
        "$schema": S_REPORT,
        "themeCollection": {
            "baseTheme": {"name": BASE_THEME, "type": "SharedResources", "reportVersionAtImport": at_import},
            "customTheme": {"name": "theme.json", "type": "RegisteredResources",
                            "reportVersionAtImport": at_import}},
        "resourcePackages": [{"name": "SharedResources", "type": "SharedResources",
                              "items": [{"name": BASE_THEME, "path": f"BaseThemes/{BASE_THEME}.json",
                                         "type": "BaseTheme"}]},
                             {"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": "theme.json", "path": "theme.json",
                                         "type": "CustomTheme"}]}]})
    write_json(definition / "pages" / "pages.json", {
        "$schema": S_PAGES, "pageOrder": [p.key for p in pages], "activePageName": pages[0].key})
    for page in pages:
        folder = definition / "pages" / page.key
        data = {"$schema": S_PAGE, "name": page.key, "displayName": page.title,
                "displayOption": "FitToPage", "width": 1280, "height": 720}
        if page.interactions:
            data["visualInteractions"] = page.interactions
        write_json(folder / "page.json", data)
        for visual in page.visuals:
            write_json(folder / "visuals" / visual["name"] / "visual.json", visual)


def main():
    build_model()
    build_report()
    write_json(OUT / f"{NAME}.pbip", {
        "$schema": S_PBIP, "version": "1.0",
        "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
        "settings": {"enableAutoRecovery": True}})
    print(f"Power BI project written to {OUT}")


if __name__ == "__main__":
    main()
