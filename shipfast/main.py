from __future__ import annotations

import argparse
import json
import pathlib
import sys

import pandas as pd

from .api import ApiClient
from .cleaning import clean_shipments, load_reference, read_shipments
from .events import delivery_metrics, read_events
from .load import load_shipments
from .report import carrier_report


def format_datetime(value):
    if value is None or pd.isna(value):
        return ""
    return value.strftime("%Y-%m-%d %H:%M:%S")


def format_date(value):
    if value is None or pd.isna(value):
        return ""
    return value.strftime("%Y-%m-%d")


def format_number(value, decimals):
    if value is None or pd.isna(value):
        return ""
    return f"{value:.{decimals}f}"


def format_bool(value):
    if value is True:
        return "true"
    if value is False:
        return "false"
    return ""


def format_text(value):
    if value is None:
        return ""
    return value


def write_clean_shipments(clean, path):
    rows = clean.copy()
    rows["customer_phone"] = rows["customer_phone"].apply(format_text)
    rows["created_at"] = rows["created_at"].apply(format_datetime)
    rows["promised_date"] = rows["promised_date"].apply(format_date)
    rows["weight_kg"] = rows["weight_kg"].apply(lambda v: format_number(v, 3))
    rows["cost"] = rows["cost"].apply(lambda v: format_number(v, 2))
    rows["updated_at"] = rows["updated_at"].apply(format_datetime)
    rows.to_csv(path, index=False)


def write_rejects(rejects, path):
    rejects.to_csv(path, index=False)


def write_delivery_metrics(metrics, path):
    rows = metrics.copy()
    rows["delivered_at"] = rows["delivered_at"].apply(format_datetime)
    rows["transit_hours"] = rows["transit_hours"].apply(lambda v: format_number(v, 2))
    rows["on_time"] = rows["on_time"].apply(format_bool)
    rows.to_csv(path, index=False)


def write_carrier_report(report, path):
    rows = report.copy()
    rows["on_time_rate"] = rows["on_time_rate"].apply(lambda v: format_number(v, 4))
    rows["avg_transit_hours"] = rows["avg_transit_hours"].apply(lambda v: format_number(v, 2))
    rows["revenue_usd"] = rows["revenue_usd"].apply(lambda v: format_number(v, 2))
    rows.to_csv(path, index=False)


def rejects_by_reason(rejects):
    counts = {}
    for reason in rejects["reason"]:
        counts[reason] = counts.get(reason, 0) + 1
    return counts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--api-url", required=True)
    ap.add_argument("--api-key", required=True)
    ap.add_argument("--dsn", help="optional: also load the clean shipments into PostgreSQL")
    a = ap.parse_args(argv)

    data_dir = pathlib.Path(a.data)
    out_dir = pathlib.Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    carriers, cities = load_reference(data_dir)
    raw = read_shipments(data_dir / "shipments.csv")
    clean, rejects = clean_shipments(raw, carriers, cities)

    events, event_stats = read_events(data_dir / "events")
    metrics = delivery_metrics(clean, events)

    client = ApiClient(a.api_url, a.api_key)
    report = carrier_report(clean, metrics, carriers, client.get_rate)
    customers = client.get_all_customers()

    if a.dsn:
        load_shipments(clean, a.dsn)

    write_clean_shipments(clean, out_dir / "clean_shipments.csv")
    write_rejects(rejects, out_dir / "rejects.csv")
    write_delivery_metrics(metrics, out_dir / "delivery_metrics.csv")
    write_carrier_report(report, out_dir / "carrier_report.csv")

    summary = {
        "rows_read": len(raw),
        "clean": len(clean),
        "rejected": len(rejects),
        "rejects_by_reason": rejects_by_reason(rejects),
        "events": event_stats,
        "customers": len(customers),
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    return 0


if __name__ == "__main__":
    sys.exit(main())
