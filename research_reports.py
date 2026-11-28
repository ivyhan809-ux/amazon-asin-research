"""Write portable research outputs and retain the evidence behind every row."""

import csv
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from html import escape
import json

from research_api import CATALOG
from research_html import write_html

PROVENANCE = ("evidence_id", "endpoint", "subject", "marketplace", "mode", "provider", "observed_utc")
PRODUCT = ("asin", "title", "brand", "price", "currency", "observedAt", "rating", "reviewCount",
           "salesRank", "parentAsin", "packageQuantity")
HISTORY = ("asin", "date", "series", "value", "currency", "salesRankCategoryId")
KEYWORD = ("asin", "keyword", "title", "monthlyExactVolume", "monthlyBroadVolume", "organicRank",
           "sponsoredRank", "estimatedExactVolume", "startDate", "endDate", "rank", "placement")
HISTORY_ENDPOINTS = {"price-history", "rank-history"}
ASIN_ENDPOINTS = {"product", "reverse-asin", *HISTORY_ENDPOINTS}
COST = ("scenario", "method", "currency", "basis", "sell_price", "referral_rate", "landed_cost", "fulfillment",
        "advertising", "other_cost", "unit_contribution", "margin_percent", "break_even_price",
        "target_margin_percent", "target_price", "meets_target")


def safe_csv(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def csv_file(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        writer.writerows([safe_csv(row.get(key)) for key in columns] for row in rows)


def normalized(results):
    products, history, keywords, excluded = [], [], [], []
    for result in results:
        endpoint = result["endpoint"]
        if endpoint == "product":
            target = products
        elif endpoint in HISTORY_ENDPOINTS:
            target = history
        else:
            target = keywords
        for row in result["rows"]:
            if endpoint in ASIN_ENDPOINTS:
                asin = row.get("asin")
                if not isinstance(asin, str) or asin.upper() != result["subject"]:
                    excluded.append(result["evidence_id"])
                    continue
            target.append({**row, **{key: result[key] for key in PROVENANCE}})
    return products, history, keywords, excluded


def md(value):
    if value is None or value == "":
        return "—"
    value = escape(str(value), quote=False).replace("|", "&#124;").replace("\n", " ").replace("\r", " ")
    for character in "\\`*_[\u005d":
        value = value.replace(character, "\\" + character)
    return value


def table(headings, rows):
    return ["| " + " | ".join(headings) + " |", "| " + " | ".join("---" for _ in headings) + " |",
            *("| " + " | ".join(md(cell) for cell in row) + " |" for row in rows)]


def history_ranges(history):
    groups = defaultdict(list)
    for row in history:
        try:
            value = Decimal(str(row.get("value")))
            observed = datetime.fromisoformat(str(row.get("date")).replace("Z", "+00:00"))
        except (InvalidOperation, ValueError):
            continue
        ranks = row["endpoint"] == "rank-history"
        if not value.is_finite() or value < 0 or (ranks and value == 0):
            continue
        series = str(row.get("series") or "unknown")
        dimensions = str(row.get("salesRankCategoryId") or "unknown") if ranks else str(row.get("currency") or "unknown")
        if observed.tzinfo is None:
            observed = observed.replace(tzinfo=timezone.utc)
        groups[(row["subject"], row["endpoint"], series, dimensions)].append((observed, value, row["evidence_id"]))
    rows = []
    for (asin, endpoint, series, dimensions), points in sorted(groups.items()):
        latest = max(points, key=lambda point: point[0])
        values = [point[1] for point in points]
        rows.append((asin, endpoint, series, dimensions, latest[1], latest[0].isoformat(),
                     min(values), max(values), len(points), latest[2]))
    return rows


def common_terms(keywords):
    seen = defaultdict(set)
    labels = {}
    for row in keywords:
        term = row.get("keyword")
        if row["endpoint"] != "reverse-asin" or not isinstance(term, str) or not term.strip():
            continue
        key = term.strip().casefold()
        labels.setdefault(key, term.strip())
        seen[key].add(row["subject"])
    shared = [(labels[key], len(asins), ", ".join(sorted(asins))) for key, asins in seen.items() if len(asins) > 1]
    return sorted(shared, key=lambda row: (-row[1], row[0].casefold()))[:10]


def write_outputs(folder, plan, results, costs):
    products, history, keywords, excluded = normalized(results)
    csv_file(folder / "products.csv", PROVENANCE + PRODUCT, products)
    csv_file(folder / "history.csv", PROVENANCE + HISTORY, history)
    csv_file(folder / "keywords.csv", PROVENANCE + KEYWORD, keywords)
    csv_file(folder / "economics.csv", COST, costs)
    csv_file(folder / "requests.csv", PROVENANCE + ("status", "upstream_attempts", "max_attempts", "url", "error"), results)
    unknown = sum(result["upstream_attempts"] is None for result in results)
    known = sum(result["upstream_attempts"] or 0 for result in results)
    gaps = [r for r in results if r["status"] != "ok"]
    partial = bool(gaps or excluded)
    meta = {**plan, "reported_upstream_attempts": known, "unknown_attempt_counts": unknown,
            "partial": partial, "excluded_row_ids": excluded}
    (folder / "evidence.json").write_text(json.dumps({"run": meta, "requests": results}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# Amazon sourcing research", "", f"Marketplace **{plan['marketplace']}** · {plan['started_utc']}", ""]
    if plan["mode"] == "demo":
        lines += ["> **Synthetic demo.** Catalog rows and example economics must not be used for sourcing decisions.", ""]
    else:
        lines += ["> **Live collection.** Cost scenarios use supplied assumptions. Search volumes are estimates, and placement reflects the observation time.", ""]
    lines += ["## Coverage and usage", "", f"- Planned maximum upstream attempts **{plan['max_attempts']}**.",
              f"- Server-reported upstream attempts **{known}**. Requests with unknown counts **{unknown}**.",
              f"- Requests with missing or incomplete evidence **{len(gaps)}**. Rows with mismatched or missing ASINs **{len(excluded)}**.",
              "- Provider charges follow the provider account. Usage counts do not provide a price or verify a charge.",
              f"- [KnowAmazon price catalog]({CATALOG}), revision `{plan['catalog_revision']}`. [Request ledger](requests.csv) · [Raw evidence](evidence.json).", ""]
    if plan["start_date"]:
        lines += [f"Requested price and sales-rank history range **{plan['start_date']} to {plan['end_date']}**. Actual dates are in [history.csv](history.csv).", ""]
    lines += ["## ASIN comparison", ""]
    asin_rows = []
    for asin in plan["asins"]:
        item = next((row for row in products if row["subject"] == asin), {})
        prices = [r for r in history if r["subject"] == asin and r["endpoint"] == "price-history" and r.get("value") is not None]
        ranks = [r for r in history if r["subject"] == asin and r["endpoint"] == "rank-history" and r.get("value") is not None]
        categories = sorted({str(r.get("salesRankCategoryId") or "unknown") for r in ranks})
        reverse = [r for r in keywords if r["subject"] == asin and r["endpoint"] == "reverse-asin"]
        asin_rows.append((asin, item.get("title"), item.get("price"), item.get("currency"), len(prices), len(ranks),
                          ", ".join(categories), len(reverse), item.get("evidence_id")))
    lines += table(("ASIN", "Product", "Price", "Currency", "Price points", "BSR points", "BSR categories", "Reverse terms", "Evidence"), asin_rows)
    lines += ["", "Match product variants and comparable units before using a competitor price. Compare BSR only within its marketplace and category.",
              "", "### Price and BSR history", ""]
    ranges = history_ranges(history)
    if ranges:
        lines += table(("ASIN", "Endpoint", "Series", "Currency or BSR category", "Latest", "Latest observed",
                        "Min", "Max", "Points", "Evidence"), ranges)
        lines += ["", "Ranges describe returned change points. They do not estimate how long any price persisted."]
    else:
        lines += ["No valid dated history points were returned."]
    lines += ["", "## Keywords", ""]
    lines += table(("Signal", "Rows"), [(endpoint, sum(row["endpoint"] == endpoint for row in keywords))
                                        for endpoint in ("reverse-asin", "keyword-volume-history", "search-results")])
    shared = common_terms(keywords)
    if shared:
        lines += ["", "Up to 10 terms observed on multiple input ASINs:", ""]
        lines += table(("Term", "ASIN count", "ASINs"), shared)
    lines += ["", "Use [keywords.csv](keywords.csv) to inspect exact vs. broad volume and organic vs. sponsored placement. Empty values indicate missing observations.", "", "## FBA and FBM scenarios", ""]
    if costs:
        lines += [f"Input basis · {md(costs[0]['basis'])}.", ""]
        lines += table(("Scenario", "Method", "Currency", "Price", "Contribution/unit", "Margin %", "Break-even price", "Target price", "Meets target"),
                       [(r["scenario"], r["method"], r["currency"], r["sell_price"], r["unit_contribution"],
                         r["margin_percent"], r["break_even_price"], r["target_price"], "Yes" if r["meets_target"] else "No") for r in costs])
        lines += ["", "[Scenario inputs and calculations](economics.csv). Verify package dimensions, applicable fees, shipping and returns against the listing before ordering inventory."]
    else:
        lines += ["No unit cost inputs supplied. A purchasing decision needs current landed costs and actual fulfillment fees."]
    if gaps or excluded:
        lines += ["", "## Evidence gaps", ""]
        lines += [f"- {r['evidence_id']} · {md(r['endpoint'])} · {md(r['subject'])} · {md(r['status'])} · {md(r['error'])}" for r in gaps]
        if excluded:
            lines += ["- Rows with missing or mismatched ASINs were omitted from normalized exports. " + ", ".join(sorted(set(excluded))) + "."]
    (folder / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_html(folder / "report.html", meta, asin_rows, ranges, shared, costs, results)
    return partial
