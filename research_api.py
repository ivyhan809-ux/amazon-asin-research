"""Read the KnowAmazon catalog and collect bounded, auditable evidence."""

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

BASE = "https://knowamazon.com"
CATALOG = f"{BASE}/prices.json"
CORE = ("product", "price-history", "rank-history")
PROVIDER_HEADERS = {
    "KEEPA_API_KEY": "X-Keepa-Key",
    "JUNGLESCOUT_API_KEY": "X-JungleScout-Key",
    "SERPAPI_API_KEY": "X-SerpApi-Key",
}


class ResearchError(Exception):
    """An error safe to display without including credentials or response text."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_json(url, headers=None):
    request = Request(url, headers={"Accept": "application/json", **(headers or {})})
    try:
        with build_opener(NoRedirect()).open(request, timeout=25) as response:
            return json.load(response)
    except HTTPError as error:
        status = error.code
        error.close()
        raise ResearchError(f"HTTP {status}", status) from None
    except (URLError, TimeoutError, OSError):
        raise ResearchError("Network request failed") from None
    except ValueError:
        raise ResearchError("Response was not valid JSON") from None


@dataclass(frozen=True)
class Call:
    endpoint: str
    subject: str
    params: dict
    source: str
    max_attempts: int
    supported: bool


def plan_calls(catalog, asins, marketplace, query, limit, start, end, mode, keywords=True):
    endpoints = {spec["id"]: spec for spec in catalog["endpoints"]}
    calls = []

    def add(endpoint, field, value):
        spec = endpoints[endpoint]
        path = f"/v1/amazon/{endpoint}"
        if spec.get("method") != "GET" or spec.get("path") != path:
            raise ResearchError(f"Unexpected catalog operation for {endpoint}")
        supported = marketplace in spec["marketplaces"]
        params = {field: value, "marketplace": marketplace, "mode": mode,
                  "limit": 1 if endpoint == "product" else min(limit, spec["limit"]["maximum"])}
        if start and endpoint in {"price-history", "rank-history"}:
            params.update(startDate=start, endDate=end)
        maximum = 0
        if supported and mode == "live":
            maximum = spec["live"].get("max_upstream_attempts")
            if type(maximum) is not int or maximum < 1:
                raise ResearchError(f"The catalog does not bound live attempts for {endpoint}")
        calls.append(Call(endpoint, value, params, BASE + path + "?" + urlencode(params),
                          maximum, supported))

    for asin in asins:
        for endpoint in CORE:
            add(endpoint, "asin", asin)
        if keywords:
            add("reverse-asin", "asin", asin)
    if query:
        for endpoint in ("keyword-volume-history", "search-results"):
            add(endpoint, "query", query)
    return calls


def credentials(mode):
    if mode == "demo":
        return {}
    key = os.environ.get("KNOWAMAZON_API_KEY")
    if not key:
        raise ResearchError("Set KNOWAMAZON_API_KEY for live mode")
    return {"Authorization": f"Bearer {key}", **{
        header: os.environ[name] for name, header in PROVIDER_HEADERS.items() if os.environ.get(name)}}


def collect(calls, marketplace, mode, headers, fetch=get_json):
    stop_reason = None
    results = []
    for number, call in enumerate(calls, 1):
        result = {"evidence_id": f"E{number:02}", "endpoint": call.endpoint,
                  "subject": call.subject, "marketplace": marketplace, "mode": mode,
                  "url": call.source, "observed_utc": None, "provider": None,
                  "upstream_attempts": None, "max_attempts": call.max_attempts,
                  "status": None, "error": None, "rows": [], "details": None}
        results.append(result)
        if not call.supported:
            result.update(status="unsupported_marketplace", upstream_attempts=0)
            continue
        if stop_reason:
            result.update(status="not_attempted", error=stop_reason, upstream_attempts=0)
            continue
        try:
            result["observed_utc"] = utc_now()
            data = fetch(call.source, headers)
            if not isinstance(data, dict):
                raise ResearchError("Response was not an object")
            count = data.get("requestCount")
            if (data.get("mode") != mode or data.get("marketplace") != marketplace
                    or not isinstance(data.get("provider"), str)
                    or type(count) is not int or count < 0
                    or not isinstance(data.get("rows"), list)
                    or not all(isinstance(row, dict) for row in data["rows"])):
                raise ResearchError("Response did not match the expected evidence contract")
            if (mode == "demo") != (data["provider"] == "sample"):
                raise ResearchError("Response used an unexpected data source")
            result.update(provider=data["provider"], upstream_attempts=count)
            if count > call.max_attempts:
                stop_reason = "A response exceeded its catalog attempt bound"
                raise ResearchError(stop_reason)
            result.update(status="ok" if data["rows"] else "empty", rows=data["rows"],
                          details=data.get("details"))
        except ResearchError as error:
            result.update(status="failed", error=str(error))
            if mode == "live" and error.status in {401, 402, 429}:
                stop_reason = f"Stopped after HTTP {error.status}"
    return results
