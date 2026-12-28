"""Offline checks for the executive Power BI project. Power BI Desktop is not opened.

    python src/check_executive_report.py

1. Recomputes, from the CSV files in powerbi/data/, the value each measure should show,
   and writes them to powerbi/executive_expected_values.json (used by the Desktop check).
2. Validates the report JSON against Microsoft's published schemas (needs internet).
3. Loads the TMDL model with the library shipped with Power BI Desktop (no window).
4. Checks the page layout: margins, overlaps, gaps and estimated text fit.
5. Scans every visible word for jargon, raw group codes and inconsistent labels.
6. Allows only the six font sizes, rejects fixed text that a control could make wrong, and
   checks every rounded "at least" figure across all margin and cost settings.
"""

import csv
import json
import math
import re
import struct
import subprocess
import sys
import urllib.request
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POWERBI = ROOT / "powerbi"
DATA = POWERBI / "data"
OUT = POWERBI / "report_executive"
REPORT = OUT / "email_campaign_executive.Report"
MODEL = OUT / "email_campaign_executive.SemanticModel"
EXPECTED = POWERBI / "executive_expected_values.json"
FONTS = Path("/mnt/c/Windows/Fonts")
POWERSHELL = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"

MENS, WOMENS, NONE = "Mens E-Mail", "Womens E-Mail", "No E-Mail"
NAMES = {MENS: "Men's email", WOMENS: "Women's email", NONE: "No email"}
SEGMENTS = {"Mens only": "Men's products", "Womens only": "Women's products", "Both": "Men's and women's"}
MARGIN, COST = 0.40, 0.10
MARGINS, COSTS = range(20, 61), range(1, 51)          # the two controls, in percent and cents
LIVE_PAIRS = [(0.4, 0.10), (0.24, 0.04), (0.2, 0.50), (0.6, 0.01), (0.6, 0.50), (0.2, 0.25), (0.6, 0.10),
              (0.4, 0.25), (0.4, 0.01)]
SIZES = {10, 11, 13, 16, 20, 28}                      # one size for each role; see the build script
HEADLINE, TITLE, NOTE = 20, 13, 10
problems = []


def check(condition, message):
    if not condition:
        problems.append(message)


def rows(name):
    with open(DATA / f"{name}.csv", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


# ------------------------------------------------------------------ 1. expected values

def money(value, places=0):
    return ("-" if value < 0 and round(abs(value), places) else "") + f"${abs(value):,.{places}f}"


class Truth:
    """The same rules the DAX applies, written again in Python from the exported files."""

    def __init__(self):
        self.primary = {r["arm"]: {k: float(v) for k, v in r.items() if k != "arm"} for r in rows("results_primary")}
        totals = {}
        with open(DATA / "fact_customers.csv", encoding="utf-8", newline="") as handle:
            for r in csv.DictReader(handle):
                t = totals.setdefault((r["data_source"], r["arm"]), [0, 0, 0, 0.0])
                t[0] += 1
                t[1] += int(r["visit"])
                t[2] += int(r["conversion"])
                t[3] += float(r["spend"])
        self.totals = totals

    def lift(self, arm):
        p = self.primary[arm]
        return p["spend_lift"], p["ci_low"], p["ci_high"]

    def profit(self, arm, margin=MARGIN, cost=COST):
        return tuple(margin * x - cost for x in self.lift(arm))

    def decision(self, arm, margin=MARGIN, cost=COST):
        estimate, low, _ = self.profit(arm, margin, cost)
        if estimate <= 0:
            return "Send not"
        ok = self.lift(arm)[0] > 0 and self.primary[arm]["p_holm"] < 0.05 and low > 0
        return "Send" if ok else "Test again"

    def headline(self, arm, margin=MARGIN, cost=COST):
        words = {"Send": "roll out", "Test again": "retest before rollout", "Send not": "do not send"}
        return f"{NAMES[arm]}: {words[self.decision(arm, margin, cost)]}"

    def reason(self, arm, margin=MARGIN, cost=COST):
        estimate, low, _ = self.profit(arm, margin, cost)
        d = self.decision(arm, margin, cost)
        if d == "Send":
            return "Estimated profit stays positive across the whole range."
        if d == "Send not":
            return "Estimated profit is zero or below at these values."
        if low > 0:
            return "Estimated profit is positive, but the result needs a larger test."
        return f"Estimated profit is positive, but a {'small ' if abs(low) < estimate else ''}loss is possible."

    def required_percent(self, arm, cents):
        """Lowest whole-percent margin that covers the cost, in exact arithmetic."""
        return math.ceil(Fraction(cents) / Fraction(str(self.primary[arm]["spend_lift"])))

    def margin_note(self, arm, cost=COST):
        percent = self.required_percent(arm, round(cost * 100))
        if percent > 100:
            return f"Cannot break even at ${cost:.2f} per email."
        return f"Needs at least a {percent}% margin at ${cost:.2f} per email."

    def break_even(self, arm, margin=MARGIN):
        return money(margin * self.lift(arm)[0], 2)

    def chart_heading(self, arm, margin=MARGIN):
        return f"{NAMES[arm]}: breaks even at about {self.break_even(arm, margin)} per email"

    def profit_headline(self, margin=MARGIN):
        return f"At {margin:.0%} margin, men's break-even cost is about {self.break_even(MENS, margin)}"

    def selected(self, margin=MARGIN, cost=COST):
        text = f"Assumes a {margin:.0%} margin and ${cost:.2f} per email."
        if all(self.decision(a, margin, cost) == "Send" for a in (MENS, WOMENS)):
            best = "men's" if self.profit(MENS, margin, cost)[0] >= self.profit(WOMENS, margin, cost)[0] else "women's"
            text += f" Both qualify, and the {best} email has the higher estimated profit."
        return text


def expected_values():
    """[{id, measure, filters (DAX), format, value}]"""
    truth = Truth()
    out = []

    def add(measure, value, fmt=None, arm=None, extra=(), tag=None):
        filters = ([f'dim_arm[arm] = "{arm}"'] if arm else []) + list(extra)
        key = "|".join([measure, NAMES.get(arm, "")] + ([tag] if tag else []))
        out.append({"id": key, "measure": measure, "filters": filters, "format": fmt, "value": value})

    m0, m2, m3 = "$#,0;-$#,0", "$#,0.00;-$#,0.00", "$#,0.000;-$#,0.000"
    for arm in (MENS, WOMENS, NONE):
        n, visits, buyers, spend = truth.totals["Real", arm]
        add("Customers", f"{n:,}", "#,0", arm)
        add("Spend per customer", money(spend / n, 2), m2, arm)
        add("Mean spend", money(spend / n, 3), m3, arm)
        add("Visit rate", f"{visits / n:.2%}", "0.00%", arm)
        add("Purchase rate", f"{buyers / n:.2%}", "0.00%", arm)
    for arm in (MENS, WOMENS):
        lift, low, high = truth.lift(arm)
        profit, p_low, p_high = truth.profit(arm)
        n, *_, spend = truth.totals["Real", arm]
        base_n, *_, base_spend = truth.totals["Real", NONE]
        check(abs(spend / n - base_spend / base_n - lift) < 1e-9, f"lift from customers differs for {arm}")
        for measure, value, fmt in [
                ("Spend lift", money(lift, 3), m3), ("Spend lift CI low", money(low, 3), m3),
                ("Spend lift CI high", money(high, 3), m3), ("Profit per email", money(profit, 3), m3),
                ("Break-even cost", money(MARGIN * lift, 3), m3),
                ("Extra spend per customer", money(lift, 2), m2),
                ("Extra spend range text", f"{money(low, 2)} to {money(high, 2)}", None),
                ("Extra sales per 1,000", money(lift * 1000), m0),
                ("Extra sales per 1,000 low", money(low * 1000), m0),
                ("Extra sales per 1,000 high", money(high * 1000), m0),
                ("Profit per 1,000", money(profit * 1000), m0),
                ("Break-even cost per email", money(MARGIN * lift, 2), m2),
                ("Sales confidence note", f"95% confidence range: {money(low * 1000)} to {money(high * 1000)}", None),
                ("Sales range note", f"Range: {money(low * 1000)} to {money(high * 1000)}", None),
                ("Profit range note", f"Range: {money(p_low * 1000)} to {money(p_high * 1000)}", None),
                ("Break-even range note", f"Range: {money(MARGIN * low, 2)} to {money(MARGIN * high, 2)}", None),
                ("Recommendation headline", truth.headline(arm), None),
                ("Recommendation reason", truth.reason(arm), None),
                ("Decision colour", {"Send": "#1b6e3a", "Test again": "#8a5300"}[truth.decision(arm)], None),
                ("Profit chart heading", truth.chart_heading(arm), None),
                ("Break-even card heading", f"{NAMES[arm]}: approx. break-even", None),
                ("Break-even margin note", truth.margin_note(arm), None),
                ("Holm p text", "< 0.0001" if truth.primary[arm]["p_holm"] < 0.0001
                 else f"{truth.primary[arm]['p_holm']:.4f}", None)]:
            add(measure, value, fmt, arm)
        for suffix, value in [("", profit), (" low", p_low), (" high", p_high)]:
            add("Curve profit per 1,000" + suffix, money(value * 1000), m0, arm,
                [f"'Cost Axis'[Cost per email] = {COST}"])

    add("Summary assumption line", "Profit and break-even figures assume a 40% margin and $0.10 per email. "
        "Extra sales are compared with customers who received no email.")
    add("Selected values line", truth.selected())
    add("Profit headline", truth.profit_headline())
    add("Header spacer", " ")
    diff = next(r for r in rows("results_head_to_head") if r["metric"] == "mean_spend")
    add("Email comparison sentence",
        f"The men's email brought in {money(float(diff['difference']) * 1000)} more per 1,000 customers than the "
        f"women's email (range {money(float(diff['ci_low']) * 1000)} to {money(float(diff['ci_high']) * 1000)}).")
    add("Overall recommendation", "Send Mens E-Mail")

    # the two controls on page 2: the pairs tried on screen
    colours = {"Send": "#1b6e3a", "Test again": "#8a5300", "Send not": "#44505f"}
    for margin, cost in LIVE_PAIRS:
        using = [f"'Margin Assumption'[Margin] = {margin}", f"'Cost Assumption'[Email cost] = {cost}"]
        tag = f"{margin:.0%} {cost:.2f}"
        add("Selected values line", truth.selected(margin, cost), extra=using, tag=tag)
        add("Profit headline", truth.profit_headline(margin), extra=using, tag=tag)
        for arm in (MENS, WOMENS):
            for measure, value, fmt in [
                    ("Recommendation headline", truth.headline(arm, margin, cost), None),
                    ("Recommendation reason", truth.reason(arm, margin, cost), None),
                    ("Decision colour", colours[truth.decision(arm, margin, cost)], None),
                    ("Profit chart heading", truth.chart_heading(arm, margin), None),
                    ("Break-even cost per email", truth.break_even(arm, margin), m2),
                    ("Break-even cost", money(margin * truth.lift(arm)[0], 3), m3),
                    ("Break-even margin note", truth.margin_note(arm, cost), None)]:
                add(measure, value, fmt, arm, using, tag)
    # and every single setting of each control, for the figures that are rounded
    for cents in COSTS:
        for arm in (MENS, WOMENS):
            add("Break-even margin note", truth.margin_note(arm, cents / 100), None, arm,
                [f"'Cost Assumption'[Email cost] = {cents / 100}"], f"every cost {cents}")
    for percent in MARGINS:
        using = [f"'Margin Assumption'[Margin] = {percent / 100}"]
        add("Profit headline", truth.profit_headline(percent / 100), extra=using, tag=f"every margin {percent}")
        for arm in (MENS, WOMENS):
            add("Profit chart heading", truth.chart_heading(arm, percent / 100), None, arm, using,
                f"every margin {percent}")

    words = {"Send": "Roll out", "Test again": "Retest", "Do not send": "Do not send"}
    for r in rows("results_scenarios"):
        margin, cost = int(r["margin_pct"]), float(r["cost_per_email"])
        for arm, column in ((MENS, "mens_decision"), (WOMENS, "womens_decision")):
            rule = truth.decision(arm, margin / 100, cost).replace("Send not", "Do not send")
            check(rule == r[column], f"grid {margin}% ${cost}: {column} is {r[column]}, rule gives {rule}")
        pick = [f"results_scenarios[margin_pct] = {margin}", f"results_scenarios[cost_per_email] = {cost}"]
        add("Grid plain decision", f"{words[r['mens_decision']]} / {words[r['womens_decision']]}", extra=pick,
            tag=f"{margin}% {cost:.2f}")
        both = (r["mens_decision"], r["womens_decision"])
        shade = "#dcefe0" if "Send" in both else "#fbeccb" if "Test again" in both else "#e6e9ee"
        add("Grid colour", shade, extra=pick, tag=f"{margin}% {cost:.2f}")

    for r in rows("results_segments"):
        lift, low, high = (float(r[k]) for k in ("spend_lift", "ci_low", "ci_high"))
        pick = [f'results_segments[dimension_label] = "{r["dimension_label"]}"',
                f'results_segments[segment_label] = "{r["segment_label"]}"']
        for suffix, value in [("", lift), (" low", low), (" high", high)]:
            add("Group extra sales" + suffix, money(value * 1000), m0, r["arm"], pick, r["segment_label"])
        add("Group table cell", f"{money(lift * 1000)}\n{money(low * 1000)} to {money(high * 1000)}\n"
            f"{int(r['n']):,} emailed", arm=r["arm"], extra=pick, tag=r["segment_label"])
    interactions = rows("results_interactions")
    passed = sum(r["differs_after_correction"] == "Yes" for r in interactions)
    check(passed == 0, "a group comparison passed: the page 3 headline would be wrong")
    add("Group takeaway", f"None of the {len(interactions)} group comparisons was clear enough to act on. "
        "Test any targeting idea first.")
    for grouping in dict.fromkeys(r["dimension_label"] for r in rows("results_segments")):
        pick = [f'results_segments[dimension_label] = "{grouping}"']
        phrase = "new or established customers" if grouping == "New or established" else grouping.lower()
        tag = None if grouping == "Months since purchase" else grouping    # untagged: the starting value
        add("Group axis title", grouping, extra=pick, tag=tag)
        add("Group chart title", f"Extra sales per 1,000 customers emailed, by {phrase}", extra=pick, tag=tag)
        add("Group table title", f"Extra sales per 1,000, with range and number emailed, by {phrase}",
            extra=pick, tag=tag)
    for r in interactions:
        add("Group adjusted p", f"{float(r['p_bh']):.2f}", "0.00", r["arm"],
            [f'results_interactions[dimension_label] = "{r["dimension_label"]}"'], r["dimension_label"])
    for r in rows("results_secondary"):
        pick = [f'results_secondary[metric_label] = "{r["metric_label"]}"']
        add("Rate difference", f"{float(r['lift_pp']):.2f}", "0.00", r["arm"], pick, r["metric_label"])
        add("Rate range text", f"{float(r['ci_low_pp']):.2f} to {float(r['ci_high_pp']):.2f}", None, r["arm"], pick,
            r["metric_label"])

    real = sum(t[0] for (source, _), t in truth.totals.items() if source == "Real")
    total = sum(t[0] for t in truth.totals.values())
    add("Customers", f"{real:,}", "#,0")
    add("Scale total rows", f"{total:,}", "#,0")
    add("Scale simulated rows", f"{total - real:,}", "#,0")
    check((real, total) == (64000, 1000000), f"row counts are {real} real of {total}")
    return out


def check_documented(values):
    """Every `quoted` expected value in the measures file must be one we recomputed."""
    text = (POWERBI / "measures_executive.dax.md").read_text(encoding="utf-8")
    count = 0
    for section in re.split(r"\n### ", text)[1:]:
        name = section.split("\n", 1)[0].strip()
        known = [v["value"] for v in values if v["measure"] == name]
        check(known, f"no recomputed value for measure '{name}'")
        for quoted in re.findall(r"`([^`]+)`", re.search(r"- Expected: (.*)", section).group(1)):
            count += 1
            check(any(quoted in value for value in known), f"'{name}': documented {quoted} not recomputed")
    return count


# ------------------------------------------------------------------ 2 and 3. schemas and model

def check_schemas():
    import warnings

    import jsonschema
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    cache = {}

    def get(uri):
        uri = uri.split("#")[0]
        if uri not in cache:
            url = uri.replace("https://developer.microsoft.com/json-schemas/",
                              "https://raw.githubusercontent.com/microsoft/json-schemas/main/")
            with urllib.request.urlopen(url, timeout=30) as response:
                cache[uri] = json.load(response)
            cache[uri].pop("$id", None)
        return cache[uri]

    count, exceptions = 0, []
    for path in OUT.rglob("*"):
        if path.suffix not in (".json", ".pbir", ".pbism", ".pbip") or {".pbi", "StaticResources"} & set(path.parts):
            continue
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        schema = get(data["$schema"])
        resolver = jsonschema.RefResolver(data["$schema"], schema, handlers={"https": get})
        errors = list(jsonschema.validators.validator_for(schema)(schema, resolver=resolver).iter_errors(data))
        count += 1
        # Desktop writes this property and needs it to hide the Sort and Filter buttons in tables,
        # but the published schema does not list it.
        known = [e for e in errors if "'actionButtonSection' was unexpected" in e.message]
        exceptions.extend([path.parent.name] * len(known))
        for error in [e for e in errors if e not in known][:3]:
            problems.append(f"schema {path.relative_to(OUT)}: {error.message[:200]}")
    return count, exceptions


def check_tmdl():
    folder = subprocess.run(["wslpath", "-w", str(MODEL / "definition")], capture_output=True, text=True).stdout.strip()
    script = (r"Add-Type -Path 'C:\Program Files\Microsoft Power BI Desktop\bin\Microsoft.PowerBI.Tabular.dll';"
              f"try {{ $d=[Microsoft.AnalysisServices.Tabular.TmdlSerializer]::DeserializeDatabaseFromFolder('{folder}');"
              "\"OK tables=$($d.Model.Tables.Count) measures=$(($d.Model.Tables|%{$_.Measures.Count}|measure -sum).Sum) "
              "relationships=$($d.Model.Relationships.Count)\" } catch { $_.Exception.ToString() }")
    result = subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", script], cwd="/mnt/c",
                            capture_output=True, text=True, errors="replace").stdout.strip()
    check(result.startswith("OK"), f"TMDL: {result[:600]}")
    return result


# ------------------------------------------------------------------ 4 and 5. layout and words

class Font:
    """Advance widths read straight from a TrueType file."""

    def __init__(self, filename):
        data = (FONTS / filename).read_bytes()
        tables = {}
        for i in range(struct.unpack(">H", data[4:6])[0]):
            tag, _, offset, _ = struct.unpack(">4sIII", data[12 + 16 * i:28 + 16 * i])
            tables[tag.decode()] = offset
        word = lambda at: struct.unpack(">H", data[at:at + 2])[0]
        self.units = word(tables["head"] + 18)
        count = word(tables["hhea"] + 34)
        widths = [word(tables["hmtx"] + 4 * i) for i in range(count)]
        cmap = tables["cmap"]
        for i in range(word(cmap + 2)):
            sub = cmap + struct.unpack(">I", data[cmap + 8 + 8 * i:cmap + 12 + 8 * i])[0]
            if word(sub) == 4:
                break
        seg = word(sub + 6) // 2
        self.widths = {}
        for s in range(seg):
            end, start = word(sub + 14 + 2 * s), word(sub + 16 + 2 * seg + 2 * s)
            delta, at = word(sub + 16 + 4 * seg + 2 * s), sub + 16 + 6 * seg + 2 * s
            step = word(at)
            for code in range(start, min(end, 0x2200) + 1):
                glyph = (code + delta) % 65536 if not step else word(at + step + 2 * (code - start))
                self.widths[code] = widths[min(glyph, count - 1)]

    def width(self, text, points):
        return sum(self.widths.get(ord(c), self.units // 2) for c in text) / self.units * points * 4 / 3


def wrapped(font, text, points, width):
    """Number of lines after word wrapping, whether one word alone is too wide, and whether
    a wrapped paragraph ends with a single word on its own line."""
    lines, long_word, widow = 0, False, False
    for part in text.split("\n"):
        current, used = "", 1
        for word in part.split(" "):
            trial = f"{current} {word}".strip()
            if font.width(trial, points) <= width:
                current = trial
            else:
                long_word |= font.width(word, points) > width
                used += bool(current)
                current = word
        lines += used
        widow |= used > 1 and " " not in current
    return lines, long_word, widow


def literal(node):
    value = node["expr"]["Literal"]["Value"]
    return value[1:-1].replace("''", "'") if value.startswith("'") else value


def prop(objects, name, key, default=None):
    for item in objects.get(name, []):
        if key in item["properties"]:
            return item["properties"][key]
    return default


def number(objects, name, key, default):
    node = prop(objects, name, key)
    return float(literal(node).rstrip("DL")) if node else default


def load_pages():
    pages = []
    definition = REPORT / "definition" / "pages"
    for key in json.loads((definition / "pages.json").read_text())["pageOrder"]:
        meta = json.loads((definition / key / "page.json").read_text())
        visuals = [json.loads(p.read_text()) for p in (definition / key / "visuals").glob("*/visual.json")]
        pages.append((meta["displayName"], sorted(visuals, key=lambda v: v["position"]["z"])))
    return pages


def lookup(values, measure, filters):
    """The expected text of a measure shown under a visual's filter."""
    arm = next(iter(filters), None) if len(filters) == 1 else None
    hits = [v for v in values if v["measure"] == measure and v["id"] == f"{measure}|{NAMES.get(arm, '')}"]
    return hits[0]["value"] if hits else None


def visual_filters(data):
    out = []
    for f in data.get("filterConfig", {}).get("filters", []):
        out += [x[0]["Literal"]["Value"][1:-1] for x in f["filter"]["Where"][0]["Condition"]["In"]["Values"]]
    return out


def title_of(values, data, key):
    """(text, points) for each title or subtitle a visual shows."""
    container = data["visual"].get("visualContainerObjects", {})
    if not prop(container, key, "show") or literal(prop(container, key, "show")) != "true":
        return []
    node = prop(container, key, "text")
    size = number(container, key, "fontSize", 10)
    if "Measure" in node["expr"]:
        return [(lookup(values, node["expr"]["Measure"]["Property"], visual_filters(data)), size)]
    return [(literal(node), size)]


def box(data):
    p = data["position"]
    return p["x"], p["y"], p["width"], p["height"]


def inside(a, b):
    return a[0] >= b[0] and a[1] >= b[1] and a[0] + a[2] <= b[0] + b[2] and a[1] + a[3] <= b[1] + b[3]


def overlap(a, b):
    return min(a[0] + a[2], b[0] + b[2]) > max(a[0], b[0]) and min(a[1] + a[3], b[1] + b[3]) > max(a[1], b[1])


def check_layout(pages, values):
    regular, bold = Font("segoeui.ttf"), Font("seguisb.ttf")
    report = []
    for page, visuals in pages:
        boxes = {v["name"]: box(v) for v in visuals}
        for name, b in boxes.items():
            check(b[0] >= 0 and b[1] >= 0 and b[0] + b[2] <= 1280 and b[1] + b[3] <= 720, f"{name} leaves the page")
        outer = {n: b for n, b in boxes.items() if not any(m != n and inside(b, o) for m, o in boxes.items())}
        names = sorted(boxes)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                A, B = boxes[a], boxes[b]
                check(not overlap(A, B) or inside(A, B) or inside(B, A), f"{a} and {b} partly overlap")
        children = [n for n in boxes if n not in outer]
        for i, a in enumerate(children):
            for b in children[i + 1:]:
                check(not overlap(boxes[a], boxes[b]), f"{a} and {b} overlap inside a card")

        body = {n: b for n, b in outer.items() if 84 <= b[1] < 690}
        left, right = min(b[0] for b in body.values()), 1280 - max(b[0] + b[2] for b in body.values())
        check((left, right) == (16, 16), f"{page}: side margins {left} and {right}")
        gaps = []
        for a, A in body.items():
            for axis, other in ((0, 1), (1, 0)):
                after = [B[axis] - A[axis] - A[axis + 2] for b, B in body.items() if b != a
                         and B[axis] >= A[axis] + A[axis + 2]
                         and min(A[other] + A[other + 2], B[other] + B[other + 2]) > max(A[other], B[other])]
                if after:
                    gaps.append(min(after))
        cells = [(x, y) for x in range(16, 1264, 2) for y in range(96, 684, 2)]
        bare = sum(not any(b[0] <= x < b[0] + b[2] and b[1] <= y < b[1] + b[3] for b in body.values())
                   for x, y in cells) / len(cells)
        check(min(gaps) >= 4 and max(gaps) <= 16, f"{page}: gaps between cards {sorted(set(gaps))}")
        check(bare < 0.09, f"{page}: {bare:.0%} of the body is bare background")

        tightest = []
        for data in visuals:
            name, visual = data["name"], data["visual"]
            kind, objects = visual["visualType"], visual.get("objects", {})
            container = visual.get("visualContainerObjects", {})
            x, y, w, h = box(data)
            pad = {k: number(container, "padding", k, 0) for k in ("top", "bottom", "left", "right")}
            inner = w - pad["left"] - pad["right"] - 8
            if kind == "textbox":
                need = pad["top"] + pad["bottom"] + 4
                for paragraph in objects["general"][0]["properties"]["paragraphs"]:
                    run = paragraph["textRuns"][0]
                    style = run.get("textStyle")
                    if not style:
                        continue
                    size = float(style["fontSize"][:-2])
                    font = bold if style["fontFamily"].endswith("Semibold") else regular
                    lines, long_word, widow = wrapped(font, run["value"], size, inner)
                    check(not long_word, f"{name}: a word does not fit the width")
                    check(not widow, f"{name}: a single word is left on the last line: {run['value']}")
                    need += lines * size * 4 / 3 * 1.34
                if need > 4 + pad["top"] + pad["bottom"]:
                    check(need + 1 <= h, f"{name}: text needs {need:.0f}px, box is {h}px")
                    tightest.append((h - need, name))
            elif kind == "card":
                measure = visual["query"]["queryState"]["Values"]["projections"][0]["field"]["Measure"]["Property"]
                text = lookup(values, measure, visual_filters(data))
                if text is None:
                    problems.append(f"{name}: no expected text for {measure}")
                    continue
                size = number(objects, "labels", "fontSize", 12)
                family = prop(objects, "labels", "fontFamily")
                font = bold if family and literal(family).endswith("Semibold") else regular
                lines, long_word, widow = wrapped(font, text, size, inner - 4)
                check(not widow, f"{name}: a single word is left on the last line: {text}")
                need = lines * size * 4 / 3 * 1.34 + pad["top"] + pad["bottom"]
                for shown, points in title_of(values, data, "title"):     # the headline card
                    title_lines, _, _ = wrapped(bold, shown, points, inner)
                    check(title_lines == 1, f"{name}: title wraps: {shown}")
                    need = points * 4 / 3 * 1.34 + pad["top"] + pad["bottom"]
                check(not long_word and need <= h, f"{name}: '{text}' needs {need:.0f}px in {w}x{h}")
                tightest.append((h - need, name))
            elif kind != "pageNavigator":
                head = 0
                for key in ("title", "subTitle"):
                    for text, size in title_of(values, data, key):
                        lines, _, _ = wrapped(bold if key == "title" else regular, text, size, inner)
                        check(lines == 1, f"{name}: {key} wraps onto {lines} lines: {text}")
                        head += lines * size * 4 / 3 * 1.34 + 2
                if kind in ("tableEx", "pivotTable"):
                    size = number(objects, "values", "fontSize", 10)
                    spacing = number(objects, "grid", "rowPadding", 2)
                    line = size * 4 / 3 * 1.34
                    count, per_row, header_lines = table_shape(name)
                    need = head + (header_lines * line + 2 * spacing + 6) + count * (per_row * line + 2 * spacing + 2) + 8
                    need += 24 if per_row > 1 else 0     # measured in Desktop for the three-line cells
                    check(need <= h, f"{name}: table needs about {need:.0f}px, box is {h}px")
                    tightest.append((h - need, name))
        report.append(f"{page}: {len(visuals)} visuals, margins {left}/{right}, gaps {sorted(set(gaps))}, "
                      f"bare background {bare:.1%}, tightest spare height "
                      + ", ".join(f"{n} {s:.0f}px" for s, n in sorted(tightest)[:3]))
    return report


def table_shape(name):
    """(rows, text lines per row, header lines) of each table."""
    return {"p2_grid": (5, 1, 1), "p3_det": (2, 3, 1), "p5_main": (2, 1, 2), "p5_rate": (4, 1, 2),
            "p5_grp": (12, 1, 1)}[name]


def visible_words(values, pages):
    """{page: [(visual, text)]} for everything a viewer can read."""
    segments = [SEGMENTS.get(r["segment_label"], r["segment_label"]) for r in rows("results_segments")]
    out = {}
    for page, visuals in pages:
        found = out.setdefault(page, [("page button", page)])
        for data in visuals:
            name, visual = data["name"], data["visual"]
            objects = visual.get("objects", {})
            for key in ("title", "subTitle"):
                found += [(name, text) for text, _ in title_of(values, data, key)]
            if visual["visualType"] == "textbox":
                found += [(name, p["textRuns"][0]["value"]) for p in objects["general"][0]["properties"]["paragraphs"]
                          if p["textRuns"][0]["value"].strip()]
                continue
            for role in visual.get("query", {}).get("queryState", {}).values():
                for p in role["projections"]:
                    if visual["visualType"] == "card":
                        measure = p["field"]["Measure"]["Property"]
                        found.append((name, lookup(values, measure, visual_filters(data))))
                    elif visual["visualType"] != "slicer":
                        found.append((name, p.get("displayName", p["nativeQueryRef"])))
            for key, field_name in (("y1AxisReferenceLine", "displayName"), ("xAxisReferenceLine", "displayName"),
                                    ("categoryAxis", "titleText")):
                node = prop(objects, key, field_name)
                if node:
                    if "Measure" in node["expr"]:
                        found.append((name, lookup(values, node["expr"]["Measure"]["Property"], [])))
                    else:
                        found.append((name, literal(node)))
        found += [(page, v) for v in NAMES.values() if page != "Method"]
    out["Customer groups"] += [("group label", s) for s in segments]
    out["Profitability"] += [("grid", v["value"]) for v in values if v["measure"] == "Grid plain decision"]
    out["Profitability"] += [("after a control change", v["value"]) for v in values
                             if v["measure"] in ("Recommendation headline", "Selected values line",
                                                 "Profit headline", "Break-even margin note")]
    out["Customer groups"] += [("table cell", v["value"]) for v in values if v["measure"] == "Group table cell"]
    return out


BANNED = [r"\bscenarios?\b", r"\bCI\b", r"\barms?\b", r"\blift\b", r"pays? back", r"\binterval", r"\bMens\b",
          r"\bWomens\b", r"E-Mail", r"\bsegments?\b", r"roll-out", r"—", r"game.?chang", r"\bmassive\b", r"\bhuge\b", r"unlock", r"leverage"]
ALLOWED_CAPITALS = {"SQL"}


def check_words(words):
    total = 0
    for page, found in words.items():
        for name, text in found:
            total += 1
            if text is None:
                problems.append(f"{page} {name}: text unknown")
                continue
            for pattern in BANNED:
                flags = 0 if pattern == r"\bCI\b" else re.I
                check(not re.search(pattern, text, flags), f"{page} {name}: banned '{pattern}' in: {text}")
            shouting = set(re.findall(r"\b[A-Z]{3,}\b", text)) - ALLOWED_CAPITALS
            check(not shouting, f"{page} {name}: capitals {shouting}")
        confidence = [t for _, t in found if t and "confidence range" in t]
        check(len(set(confidence)) <= 1, f"{page}: confidence level named more than once: {confidence}")
        if page in ("Summary", "Profitability", "Customer groups"):
            check(not any(t and "simulated" in t.lower() for _, t in found), f"{page}: mentions simulated rows")
    return total


# ------------------------------------------------------------------ 6. sizes, fixed text, rounding

def font_sizes(node, key=""):
    """Every font size written anywhere inside a JSON object."""
    if isinstance(node, dict):
        if key in ("fontSize", "textSize", "titleFontSize"):
            yield float(literal(node).rstrip("DL")) if "expr" in node else None
            return
        for name, child in node.items():
            yield from font_sizes(child, name)
    elif isinstance(node, list):
        for child in node:
            yield from font_sizes(child, key)
    elif key in ("fontSize", "textSize", "titleFontSize"):
        yield float(str(node).removesuffix("pt"))


def check_fonts(pages):
    used = {}
    for page, visuals in pages:
        for data in visuals:
            found = set(font_sizes(data))
            check(found <= SIZES, f"{data['name']}: font sizes {sorted(found - SIZES, key=str)} are not allowed")
            used.setdefault(page, set()).update(found)
            container = data["visual"].get("visualContainerObjects", {})
            for key, allowed in (("title", {TITLE}), ("subTitle", {NOTE})):
                if prop(container, key, "show") and literal(prop(container, key, "show")) == "true":
                    if data["name"].endswith("_head"):
                        allowed = {HEADLINE}
                    size = number(container, key, "fontSize", None)
                    check(size in allowed, f"{data['name']}: {key} size is {size}")
    theme = json.loads((REPORT / "StaticResources" / "RegisteredResources" / "theme.json").read_text())
    found = set(font_sizes(theme))
    check(found <= SIZES, f"theme: font sizes {sorted(found - SIZES, key=str)} are not allowed")
    return "; ".join(f"{page} {', '.join(f'{s:g}' for s in sorted(v))}" for page, v in used.items())


# money, a percentage (other than the confidence level) or a break-even figure depends on a control
DEPENDENT = [r"\$\s?\d", r"\d(?:\.\d+)?\s?%(?! confidence)", r"\d+ cents?\b"]


def static_texts(pages):
    """(visual, text) for text typed into the report rather than produced by a measure."""
    for _, visuals in pages:
        for data in visuals:
            name, visual = data["name"], data["visual"]
            objects, container = visual.get("objects", {}), visual.get("visualContainerObjects", {})
            if visual["visualType"] == "textbox":
                for paragraph in objects["general"][0]["properties"]["paragraphs"]:
                    yield name, " ".join(run["value"] for run in paragraph["textRuns"])
            for source, keys, field_name in ((container, ("title", "subTitle"), "text"),
                                             (objects, ("y1AxisReferenceLine", "xAxisReferenceLine"), "displayName"),
                                             (objects, ("categoryAxis", "valueAxis"), "titleText")):
                for key in keys:
                    node = prop(source, key, field_name)
                    if node and "Literal" in node["expr"]:
                        yield name, literal(node)


def check_static_text(pages):
    total = 0
    for name, text in static_texts(pages):
        total += 1
        for pattern in DEPENDENT:
            check(not re.search(pattern, text), f"{name}: fixed text holds a figure a control can change: {text}")
    return total


def check_rounding(values):
    """Every rounded figure must stay true at every setting of the two controls."""
    truth = Truth()
    dax = (POWERBI / "measures_executive.dax.md").read_text(encoding="utf-8")
    check("ROUNDUP ( ROUND ( Required * 100, 6 ), 0 )" in dax, "the margin note no longer rounds its minimum up")
    for arm in (MENS, WOMENS):
        lift = truth.primary[arm]["spend_lift"]
        exact = Fraction(str(lift))
        for cents in COSTS:
            percent = truth.required_percent(arm, cents)
            check(percent * exact >= cents, f"{arm} {cents}c: a {percent}% margin does not cover the cost")
            check((percent - 1) * exact < cents, f"{arm} {cents}c: {percent}% is not the lowest margin")
            # the DAX steps, applied to the same binary numbers
            mirrored = math.ceil(round(cents / 100 / lift * 100, 6))
            check(mirrored == percent, f"{arm} {cents}c: the DAX rounding gives {mirrored}%, not {percent}%")
    # exact whole percentages must not be pushed up by a binary remainder
    for percent in range(1, 101):
        for lift in (0.5, 0.7, 1.1, 1.3):
            cost = percent * lift / 100
            check(math.ceil(round(cost / lift * 100, 6)) == percent, f"{percent}% at lift {lift} rounds wrongly")
    # a break-even cost rounded to the cent can exceed the true figure, so it must be worded as approximate
    for item in values:
        if item["measure"] in ("Profit headline", "Profit chart heading"):
            check("about $" in item["value"], f"{item['id']}: break-even cost not worded as approximate")
        if item["measure"] == "Break-even card heading":
            check("approx." in item["value"], f"{item['id']}: break-even cost not worded as approximate")
    return f"{len(COSTS) * 2} cost settings and {len(MARGINS) * 2} margin settings"


def check_sentences(values, pages):
    """Subtitles and sentence-style notes end with a full stop."""
    total = 0
    notes = {"Recommendation reason", "Selected values line", "Summary assumption line", "Email comparison sentence",
             "Break-even margin note", "Group takeaway"}
    texts = [(v["id"], v["value"]) for v in values if v["measure"] in notes]
    for _, visuals in pages:
        for data in visuals:
            texts += [(data["name"], t) for t, _ in title_of(values, data, "subTitle")]
            if data["name"].endswith("_hdr"):
                runs = data["visual"]["objects"]["general"][0]["properties"]["paragraphs"]
                texts.append((data["name"], runs[1]["textRuns"][0]["value"]))
    for name, text in texts:
        total += 1
        check(text.endswith("."), f"{name}: no full stop: {text}")
        check(not re.search(r"roll-out", text, re.I), f"{name}: write rollout or roll out: {text}")
    return total


def main():
    values = expected_values()
    EXPECTED.write_text(json.dumps(values, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"expected values: {len(values)} written, {check_documented(values)} documented values matched")
    count, exceptions = check_schemas()
    print(f"schemas: {count} JSON files checked; known exception (table button setting) in: {', '.join(exceptions)}")
    print(f"model: {check_tmdl()}")
    pages = load_pages()
    for line in check_layout(pages, values):
        print(line)
    print(f"words: {check_words(visible_words(values, pages))} visible strings scanned")
    print(f"font sizes: {check_fonts(pages)}")
    print(f"fixed text: {check_static_text(pages)} strings hold no figure that a control can change")
    print(f"rounding: {check_rounding(values)} checked")
    print(f"full stops: {check_sentences(values, pages)} notes and subtitles checked")
    if problems:
        print(f"\n{len(problems)} PROBLEMS")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("\nall offline checks passed")


if __name__ == "__main__":
    main()
