import argparse
import json
from demo_client import demo


def main():
    parser = argparse.ArgumentParser(description='Amazon ASIN price and rank research')
    parser.add_argument("--marketplace", default="US")
    parser.add_argument("asin")
    args = parser.parse_args()
    sections = {
        "product": demo("product", marketplace=args.marketplace, asin=args.asin.upper()),
        "price_history": demo("price-history", marketplace=args.marketplace, asin=args.asin.upper()),
        "rank_history": demo("rank-history", marketplace=args.marketplace, asin=args.asin.upper())
    }
    print(json.dumps({"mode": "demo", "synthetic": True, "sections": sections},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
