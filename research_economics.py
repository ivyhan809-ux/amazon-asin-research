"""Per-unit FBA and FBM scenarios with explicit input assumptions."""

from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_HALF_UP

CURRENCIES = {"US": "USD", "UK": "GBP", "DE": "EUR", "FR": "EUR", "IT": "EUR",
              "ES": "EUR", "JP": "JPY", "CA": "CAD", "IN": "INR", "MX": "MXN", "BR": "BRL"}
FIELDS = ("sell_price", "landed_cost", "referral_rate", "advertising", "other_cost", "fba_cost",
          "fbm_cost", "target_margin", "downside_price", "downside_advertising")


def cost_inputs(raw, marketplace):
    if not isinstance(raw, dict) or raw.get("currency") != CURRENCIES[marketplace]:
        raise ValueError(f"Costs must use {CURRENCIES[marketplace]} for {marketplace}")
    basis = raw.get("basis")
    if not isinstance(basis, str) or not basis.strip():
        raise ValueError("Costs require a nonempty basis for the assumptions")
    values = {"currency": raw["currency"], "basis": basis.strip()}
    for field in FIELDS:
        try:
            value = Decimal(str(raw[field]))
        except (KeyError, InvalidOperation):
            raise ValueError(f"Costs require a numeric {field}") from None
        if not value.is_finite() or not 0 <= value <= Decimal("1000000000"):
            raise ValueError(f"Invalid amount for {field}")
        if value.as_tuple().exponent < -6:
            raise ValueError(f"Use at most six decimal places for {field}")
        values[field] = value
    if not 0 < values["downside_price"] <= values["sell_price"]:
        raise ValueError("Require 0 < downside_price <= sell_price")
    if values["downside_advertising"] < values["advertising"]:
        raise ValueError("Downside advertising must be at least the base amount")
    if not (values["referral_rate"] < 1 and values["target_margin"] < 1):
        raise ValueError("Referral rate and target margin are fractions below 1")
    return values


def scenarios(costs):
    if costs is None:
        return []
    unit = Decimal("1") if costs["currency"] == "JPY" else Decimal("0.01")
    rate = costs["referral_rate"]
    margin = costs["target_margin"]
    rows = []
    for name, price, ads in (("base", costs["sell_price"], costs["advertising"]),
                             ("downside", costs["downside_price"], costs["downside_advertising"])):
        for method, fulfillment in (("FBA", costs["fba_cost"]), ("FBM", costs["fbm_cost"])):
            variable = costs["landed_cost"] + costs["other_cost"] + fulfillment + ads
            contribution = price * (1 - rate) - variable
            target_retained = 1 - rate - margin
            rows.append({"scenario": name, "method": method, "currency": costs["currency"],
                         "basis": costs["basis"], "sell_price": price, "referral_rate": rate,
                         "landed_cost": costs["landed_cost"], "fulfillment": fulfillment,
                         "advertising": ads, "other_cost": costs["other_cost"],
                         "unit_contribution": contribution.quantize(unit, rounding=ROUND_HALF_UP),
                         "margin_percent": (100 * contribution / price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
                         "break_even_price": (variable / (1 - rate)).quantize(unit, rounding=ROUND_CEILING),
                         "target_margin_percent": 100 * margin,
                         "target_price": ((variable / target_retained).quantize(unit, rounding=ROUND_CEILING)
                                          if target_retained > 0 else None),
                         "meets_target": contribution >= price * margin})
    return rows
