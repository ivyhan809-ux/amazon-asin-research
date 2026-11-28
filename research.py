"""Compare Amazon ASINs and export a sourcing report."""

import argparse
from datetime import date, datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import re
import sys

from research_api import CATALOG, ResearchError, collect, credentials, get_json, plan_calls, utc_now
from research_economics import CURRENCIES, cost_inputs, scenarios
from research_reports import write_outputs


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("asins", metavar="ASIN", nargs="+")
    parser.add_argument("--marketplace", type=str.upper, choices=CURRENCIES, default="US")
    parser.add_argument("--query", help="Collect keyword history and search placements for this query")
    parser.add_argument("--skip-reverse-asin", action="store_true")
    parser.add_argument("--limit", type=int, default=10, help="Maximum rows per endpoint or history series (1–365)")
    parser.add_argument("--start-date", help="First included history date, YYYY-MM-DD")
    parser.add_argument("--end-date", help="Last included history date, YYYY-MM-DD")
    parser.add_argument("--costs", type=Path, help="JSON with base and downside per-unit assumptions")
    parser.add_argument("--mode", choices=("demo", "live"), default="demo")
    parser.add_argument("--max-attempts", type=int, help="Maximum planned upstream attempts, required for live collection")
    parser.add_argument("--plan", action="store_true", help="Print counts and endpoints without collecting evidence")
    parser.add_argument("--out", type=Path, help="New directory for the report and evidence exports")
    args = parser.parse_args()
    args.asins = [asin.upper() for asin in args.asins]
    if len(args.asins) > 10 or len(set(args.asins)) != len(args.asins) or any(not re.fullmatch(r"[A-Z0-9]{10}", asin) for asin in args.asins):
        parser.error("Enter 1–10 distinct 10-character ASINs")
    if not 1 <= args.limit <= 365:
        parser.error("--limit must be in 1–365")
    if args.query is not None:
        args.query = args.query.strip()
        if not args.query:
            parser.error("--query cannot be blank")
    if not args.plan and args.out is None:
        parser.error("--out is required unless --plan is set")
    if args.max_attempts is not None and args.max_attempts < 0:
        parser.error("--max-attempts must be nonnegative")
    if args.mode == "live" and not args.plan and args.max_attempts is None:
        parser.error("--max-attempts is required for live collection")
    if args.start_date or args.end_date:
        try:
            values = (args.start_date, args.end_date)
            if not all(v and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) for v in values):
                raise ValueError
            start, end = [date.fromisoformat(value) for value in values]
            if not start <= end < datetime.now(timezone.utc).date():
                raise ValueError
        except ValueError:
            parser.error("Require YYYY-MM-DD dates with start <= end < today (UTC)")
    return args


def main():
    args = arguments()
    try:
        costs = None
        if args.costs:
            costs = cost_inputs(json.loads(args.costs.read_text(encoding="utf-8"), parse_float=Decimal), args.marketplace)
        catalog = get_json(CATALOG)
        calls = plan_calls(catalog, args.asins, args.marketplace, args.query, args.limit,
                           args.start_date, args.end_date, args.mode, keywords=not args.skip_reverse_asin)
        max_attempts = sum(call.max_attempts for call in calls)
        plan = {"started_utc": utc_now(), "mode": args.mode, "marketplace": args.marketplace, "asins": args.asins,
                "query": args.query, "start_date": args.start_date, "end_date": args.end_date,
                "catalog_revision": catalog["revision"], "catalog_url": CATALOG, "max_attempts": max_attempts,
                "requests": [{"endpoint": call.endpoint, "subject": call.subject, "supported": call.supported,
                              "max_attempts": call.max_attempts} for call in calls]}
        if args.plan:
            print(json.dumps(plan, ensure_ascii=False, indent=2))
            return 0
        if args.max_attempts is not None and max_attempts > args.max_attempts:
            raise ResearchError(f"Plan allows {max_attempts} upstream attempts, above --max-attempts {args.max_attempts}")
        headers = credentials(args.mode)
        args.out.mkdir(parents=True, exist_ok=False)
        results = collect(calls, args.marketplace, args.mode, headers)
        partial = write_outputs(args.out, plan, results, scenarios(costs))
        print(f"Wrote {'partial ' if partial else ''}report to {args.out / 'report.md'}")
        return 2 if partial else 0
    except (KeyError, TypeError, AttributeError):
        sys.stderr.write("Invalid KnowAmazon catalog response\n")
        return 1
    except (ResearchError, OSError, ValueError) as error:
        sys.stderr.write(f"{error}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
