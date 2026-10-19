"""Normalize earnings returned by the authenticated wallet's own requests."""

import math


def collect_wallet_earnings(target: dict, url: str, payload) -> None:
    if "/earnings/barchart/" in url and "/received" in url and isinstance(payload, dict):
        monthly = {}
        for year in payload.values():
            if not isinstance(year, dict):
                continue
            for item in year.get("months", []):
                if not isinstance(item, dict):
                    continue
                month, value = item.get("month"), item.get("amount")
                if isinstance(month, str) and len(month) == 7 and isinstance(value, (int, float)) and math.isfinite(value):
                    monthly[month] = float(value)
        if monthly:
            target["monthly_received_dividends"] = monthly
    if "/earnings/list/" in url and isinstance(payload, dict):
        table = payload.get("table") or {}
        rows = table.get("data", []) if isinstance(table, dict) else []
        schedule = target.setdefault("wallet_dividend_schedule", [])
        for item in rows:
            if not isinstance(item, dict):
                continue
            payment = item.get("date_payment_original")
            ticker = item.get("ticker")
            if not ticker or not payment:
                continue
            label = str(item.get("type") or "").strip()
            if label == "JSCP":
                label = "JCP"
            event = {"ticker": ticker, "event": {"payment_date": payment, "label": label}}
            if event not in schedule:
                schedule.append(event)
