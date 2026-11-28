# Amazon ASIN price and rank research

Build an ASIN snapshot with product details, price observations, and Best Sellers Rank history. Compare rank within the same category and marketplace. Price and rank observations can have different timestamps.

Python 3.9+ with no third-party dependencies.

```sh
python3 asin_snapshot.py DEMO000001 --marketplace US
```

The script uses public demo mode and labels the result as synthetic. Demo responses make zero upstream requests. Each series retains the returned column definitions and rows in a separate JSON section.

- [Open the price and rank history tool](https://knowamazon.com/tools/price-and-rank-history/)
- [API authentication and demo mode](https://knowamazon.com/agents.md)
