import json
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

BASE = "https://knowamazon.com"


def demo(task, *, marketplace, limit=5, **inputs):
    params = {**inputs, "marketplace": marketplace, "limit": limit, "mode": "demo"}
    try:
        with urlopen(f"{BASE}/v1/amazon/{task}?{urlencode(params)}", timeout=15) as response:
            data = json.load(response)
    except (URLError, TimeoutError, ValueError) as error:
        raise SystemExit(f"KnowAmazon demo request for {task} failed: {error}") from None
    if (not isinstance(data, dict) or data.get("mode") != "demo"
            or data.get("provider") != "sample" or data.get("requestCount") != 0
            or not isinstance(data.get("rows"), list)):
        raise SystemExit(f"Unexpected demo response for {task}")
    return data
