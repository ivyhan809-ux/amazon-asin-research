# Amazon ASIN sourcing research

Compare up to 10 Amazon ASINs in one marketplace. Use KnowAmazon to collect product details, price history, Best Sellers Rank, reverse ASIN keywords, and search placements. Add your per-unit costs to compare FBA and FBM under base and downside assumptions. Export offline HTML and Markdown reports, five CSV files, and a JSON evidence ledger.

Requires Python 3.9+ and uses the standard library.

## Run the free demo

```sh
python3 research.py DEMO000001 DEMO000002 DEMO000003 \
  --marketplace US --query 'travel coffee mug' \
  --costs example-costs.json --out demo-run
```

The demo uses synthetic catalog data and zero upstream requests. The bundled cost assumptions give a base FBA contribution of USD 8.49 per unit and a break-even price of USD 20.00. Use a new output directory for each run. The lighter `python3 asin_snapshot.py DEMO000001 --marketplace US` command still returns product, price, and rank sections as JSON.

## Collect live evidence

Start with a plan. The public KnowAmazon price catalog supplies marketplace coverage and each operation's maximum upstream attempts. `--plan` reads that catalog and does not collect Amazon data.

```sh
python3 research.py B0D1EMZJPQ B08JYQLKXZ --marketplace US \
  --query 'travel coffee mug' --mode live --plan
```

Set `KNOWAMAZON_API_KEY` in the environment, then run with your approved limit. Live mode is explicit. When the catalog places the plan above `--max-attempts`, the script exits before collecting evidence. When a response reports attempts beyond its catalog bound, the script records the anomaly and stops dispatching. The script does not retry. Provider charges are determined by the provider account and are not limited by this attempt cap.

```sh
python3 research.py B0D1EMZJPQ B08JYQLKXZ --marketplace US \
  --query 'travel coffee mug' --mode live --max-attempts 10 --out live-run
```

Use `--skip-reverse-asin` to omit per-ASIN keyword calls and leave out `--query` to omit query-level calls. Use `--start-date` and `--end-date` together for price and BSR history. Check the export for actual observed dates. Where an upstream is not configured on the account, set the required `KEEPA_API_KEY`, `JUNGLESCOUT_API_KEY`, or `SERPAPI_API_KEY` environment variable. Use the provider's documented key format. The request ledger records URLs, response mode, provider, time, and reported attempts. Headers and keys are excluded.

[Create a workspace key](https://knowamazon.com/#settings/api-keys/create) · [Authentication and providers](https://knowamazon.com/agents.md) · [Pricing and usage catalog](https://knowamazon.com/prices.json)

## Add your costs

Copy `example-costs.json` and replace its assumptions. Use one currency and one sellable unit throughout. Use `other_cost` for shared variable costs such as expected returns. Enter your own referral rate, shipping, and fulfillment assumptions. Rates are decimal fractions, so `0.15` means 15 percent. Use a lower selling price or higher ad spend for the downside. The report gives contribution, margin, break-even price, and the price needed to reach your target margin for each method. Verify category fees and listing-level costs in the [Amazon Revenue Calculator](https://sell.amazon.com/pricing/estimate).

## Read the outputs

| Output | Contents |
| --- | --- |
| `report.html` | Browser-ready sourcing report with contribution charts, comparison tables, and evidence links. Open directly from the run folder. |
| `report.md` | ASIN comparison, separate price and BSR ranges, overlapping reverse-ASIN terms, data gaps, request usage, and four unit-economics scenarios when costs are supplied |
| `products.csv` | Titles, prices, currencies, observations, and variants |
| `history.csv` | Price series and BSR points, keeping series, timestamps, and BSR categories distinct |
| `keywords.csv` | Reverse ASIN, volume history, and search placements with separate fields |
| `economics.csv` | Per-unit assumptions and calculations for FBA and FBM |
| `requests.csv` | One row per operation with evidence ID, status, provider, source URL, and reported attempts |
| `evidence.json` | Run plan and collected source rows keyed by evidence ID |

Exit code `0` means the report completed, `2` means it was written with partial evidence, and `1` means setup failed. Missing measurements stay blank. Search volumes are estimates and search placement is a point-in-time observation.

```sh
python3 -m unittest -v
```

[KnowAmazon price and BSR tool](https://knowamazon.com/tools/price-and-rank-history/) · [Keyword competition tool](https://knowamazon.com/tools/keyword-competition/) · [FBA and FBM calculator](https://knowamazon.com/tools/fba-profit-calculator/)
