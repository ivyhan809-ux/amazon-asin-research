"""Render an offline, browser-ready view of the sourcing evidence."""

from html import escape
from urllib.parse import urlsplit

CSS = """
* { box-sizing: border-box; }
:root { color-scheme: light; --ink: #142539; --muted: #4d6172; --line: #dce4e8; --teal: #116b65; --paper: #fcfcf8; }
body { margin: 0; background: #eef3f3; color: var(--ink); font: 16px/1.55 system-ui, sans-serif; }
main { max-width: 1160px; margin: auto; padding: 32px; }
header { background: #132c3f; color: white; padding: 34px clamp(20px, 5vw, 56px); border-radius: 16px; }
header p { margin: 0; color: #d8e7ec; }
h1 { font-size: clamp(1.9rem, 4vw, 3.1rem); line-height: 1.08; margin: .35em 0 .25em; letter-spacing: -.045em; }
h2 { margin: 0 0 .65em; font-size: 1.4rem; letter-spacing: -.025em; }
h3 { margin-bottom: .45em; font-size: 1.05rem; }
section { background: var(--paper); border: 1px solid var(--line); border-radius: 12px; margin-top: 18px; padding: 24px; }
a { color: #09625e; text-decoration-thickness: .09em; text-underline-offset: .18em; }
a:focus-visible, .scroll:focus-visible { outline: 2px solid #b0491b; outline-offset: 3px; }
nav { margin-top: 18px; display: flex; flex-wrap: wrap; gap: 8px 18px; }
nav a { font-weight: 650; }
.status { padding: 12px 16px; border-left: 4px solid #a84d19; background: #fff3df; margin: 18px 0 0; }
.metrics { margin: 0; display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }
.metrics div { min-width: 0; padding: 6px 12px; border-left: 2px solid #b9d7d4; }
.metrics dt { font-size: .85rem; font-weight: 650; color: var(--muted); }
.metrics dd { margin: 3px 0 0; font-size: clamp(1.35rem, 3vw, 2rem); font-weight: 750; line-height: 1.15; }
.note { color: var(--muted); font-size: .91rem; margin: 14px 0 0; }
.scroll { max-width: 100%; overflow: auto; }
table { width: 100%; border-collapse: collapse; font-size: .9rem; }
th, td { text-align: left; padding: 8px 11px; border-bottom: 1px solid var(--line); vertical-align: top; }
th { background: #e7efef; color: #244650; white-space: nowrap; }
td { font-variant-numeric: tabular-nums; }
.chart { margin: 10px 0 18px; display: grid; gap: 8px; }
.chart-row { display: grid; grid-template-columns: 9rem 1fr 6.5rem; gap: 12px; align-items: center; font-size: .88rem; }
.track { background: #e7eeed; height: .85rem; position: relative; border-radius: .3rem; overflow: hidden; }
.track::after { position: absolute; content: ''; left: 50%; height: 100%; width: 1px; background: #5f7379; }
.bar { position: absolute; height: 100%; }
.bar.positive { left: 50%; background: #21817a; }
.bar.negative { right: 50%; background: #c65537; }
.amount { text-align: right; font-weight: 650; font-variant-numeric: tabular-nums; }
@media (max-width: 650px) {
  main { padding: 12px; }
  section { padding: 16px; }
  .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .chart-row { grid-template-columns: 6.4rem 1fr 5.2rem; gap: 7px; }
}
@media print {
  body, section { background: white; }
  main { max-width: none; margin: 0; padding: 0; }
  header { color: #142539; background: white; border: 1px solid var(--line); }
  header p { color: var(--muted); }
  nav { display: none; }
}
"""


def text(value):
    return "—" if value is None or value == "" else escape(str(value), quote=True)


def table(label, headings, rows):
    if not rows:
        return "<p class='note'>No matching observations were returned.</p>"
    title = text(label)
    columns = "".join(f"<th scope='col'>{text(item)}</th>" for item in headings)
    parts = [f"<div class='scroll' role='region' aria-label='{title}' tabindex='0'><table><thead><tr>{columns}</tr></thead><tbody>"]
    for row in rows:
        parts.append("<tr>" + "".join(f"<td>{text(cell)}</td>" for cell in row) + "</tr>")
    parts.append("</tbody></table></div>")
    return "".join(parts)


def evidence_source(request):
    url = request["url"]
    target = urlsplit(url)
    label = text(request["evidence_id"])
    if target.scheme == "https" and target.netloc == "knowamazon.com" and target.path.startswith("/v1/amazon/"):
        if request["mode"] == "live":
            endpoint = target.path.rsplit("/", 1)[-1]
            url = f"https://knowamazon.com/docs/api/{endpoint}/"
        return f"<a href='{text(url)}'>{label}</a>"
    return label


def contribution_chart(costs):
    high = max(abs(row["unit_contribution"]) for row in costs)
    rows = ["<div class='chart' aria-label='Contribution per sellable unit'>"]
    for row in costs:
        amount = row["unit_contribution"]
        label = f"{row['scenario'].title()} · {row['method']}"
        width = 50 * abs(amount) / high if high else 0
        tone = "positive" if amount >= 0 else "negative"
        rows.append(f"<div class='chart-row'><span>{text(label)}</span><span class='track' aria-hidden='true'>"
                    f"<span class='bar {tone}' style='width:{width:.2f}%'></span></span>"
                    f"<span class='amount'>{text(row['currency'])} {text(amount)}</span></div>")
    return "".join(rows) + "</div>"


def write_html(destination, meta, asins, history, shared, costs, results):
    mode = "Synthetic demo" if meta["mode"] == "demo" else "Live collection"
    source_note = ("These rows and example costs demonstrate the workflow. They are unsuitable for a sourcing decision."
                   if meta["mode"] == "demo" else
                   "Search volume is estimated. Placement and prices are observed at specific times. Cost scenarios use your assumptions.")
    if meta["partial"]:
        source_note += " Some evidence is missing. See the request ledger."
    rows = [("ASINs", len(meta["asins"])), ("Requests", len(results)),
            ("Reported upstream attempts", meta["reported_upstream_attempts"]),
            ("Unknown usage counts", meta["unknown_attempt_counts"])]
    metrics = "".join(f"<div><dt>{text(label)}</dt><dd>{text(value)}</dd></div>" for label, value in rows)
    html = ["<!doctype html><html lang='en'><head><meta charset='utf-8'>",
            "<meta name='viewport' content='width=device-width,initial-scale=1'>",
            "<title>Amazon sourcing research</title><style>", CSS, "</style></head><body><main>",
            f"<header><p>Amazon {text(meta['marketplace'])} · {text(mode)}</p><h1>Product sourcing report</h1>"
            f"<p>Collected {text(meta['started_utc'])}</p></header>",
            "<nav aria-label='Report sections'><a href='#compare'>Compare ASINs</a><a href='#economics'>Unit economics</a>"
            "<a href='#history'>Price and BSR</a><a href='#keywords'>Shared keywords</a><a href='#evidence'>Evidence and exports</a></nav>",
            f"<p class='status'>{text(source_note)}</p><section aria-label='Run summary'><dl class='metrics'>{metrics}</dl></section>",
            "<section id='compare'><h2>ASIN comparison</h2>",
            table("ASIN comparison", ("ASIN", "Product", "Price", "Currency", "Price points", "BSR points", "BSR categories", "Terms", "Evidence"), asins),
            "</section>",
            "<section id='economics'><h2>FBA and FBM unit economics</h2>"]
    if costs:
        html += [f"<p>{text(costs[0]['basis'])}</p>", contribution_chart(costs),
                 table("Unit economics", ("Scenario", "Method", "Currency", "Price", "Contribution", "Margin %", "Break-even", "Target price", "Meets target"),
                       [(row["scenario"], row["method"], row["currency"], row["sell_price"], row["unit_contribution"],
                         row["margin_percent"], row["break_even_price"], row["target_price"], "Yes" if row["meets_target"] else "No") for row in costs])]
    else:
        html.append("<p class='note'>Add per-unit cost assumptions to compare fulfillment scenarios.</p>")
    html += ["</section><section id='history'><h2>Price and BSR ranges</h2>",
             table("History ranges", ("ASIN", "Signal", "Series", "Currency or category", "Latest", "Observed", "Min", "Max", "Points", "Evidence"), history),
             "<p class='note'>Ranges describe returned change points. Compare sales rank within the same marketplace and category.</p></section>",
             "<section id='keywords'><h2>Shared reverse-ASIN keywords</h2>",
             table("Shared reverse-ASIN keywords", ("Term", "ASIN count", "ASINs"), shared),
             "<p class='note'>Up to 10 common terms from the sampled results. Review the keyword export for search volume, paid placement and dates.</p></section>",
             "<section id='evidence'><h2>Evidence and exports</h2><p><a href='products.csv'>Products CSV</a> · "
             "<a href='history.csv'>History CSV</a> · <a href='keywords.csv'>Keywords CSV</a> · <a href='economics.csv'>Economics CSV</a> · "
             "<a href='requests.csv'>Request ledger</a> · <a href='evidence.json'>Raw evidence</a> · <a href='report.md'>Markdown report</a></p>",
             f"<p class='note'>Catalog revision {text(meta['catalog_revision'])}. Planned maximum upstream attempts {text(meta['max_attempts'])}. "
             "Usage counts do not verify provider charges.</p>",
             "<div class='scroll' role='region' aria-label='Requests' tabindex='0'><table><thead><tr>",
             "<th scope='col'>Source</th><th scope='col'>Operation</th><th scope='col'>Subject</th><th scope='col'>Provider</th>"
             "<th scope='col'>Status</th><th scope='col'>Attempts</th><th scope='col'>Observed</th></tr></thead><tbody>"]
    for request in results:
        html.append(f"<tr><td>{evidence_source(request)}</td>" + "".join(
            f"<td>{text(request[key])}</td>" for key in ("endpoint", "subject", "provider", "status", "upstream_attempts", "observed_utc")) + "</tr>")
    html.append("</tbody></table></div></section></main></body></html>")
    destination.write_text("\n".join(html) + "\n", encoding="utf-8")
