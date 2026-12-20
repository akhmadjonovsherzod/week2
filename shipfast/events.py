from __future__ import annotations

import json
import pathlib

import pandas as pd

from .parsing import parse_datetime

EVENTS_COLUMNS = ["event_id", "shipment_id", "type", "ts"]

METRICS_COLUMNS = ["shipment_id", "delivered_at", "transit_hours", "on_time"]


def read_events(folder) -> tuple[pd.DataFrame, dict]:
    folder_path = pathlib.Path(folder)
    files = sorted(folder_path.glob("*.jsonl"))

    stats = {"files": 0, "lines": 0, "bad_lines": 0, "duplicates": 0, "events": 0}
    seen_ids = set()
    rows = []

    for file_path in files:
        stats["files"] += 1
        text = file_path.read_text(encoding="utf-8")
        for line in text.splitlines():
            line = line.strip()
            if line == "":
                continue
            stats["lines"] += 1

            try:
                record = json.loads(line)
            except ValueError:
                stats["bad_lines"] += 1
                continue
            if not isinstance(record, dict):
                stats["bad_lines"] += 1
                continue

            event_id = record.get("event_id")
            shipment_id = record.get("shipment_id")
            event_type = record.get("type")
            ts_raw = record.get("ts")
            if not event_id or not shipment_id or not event_type or not ts_raw:
                stats["bad_lines"] += 1
                continue

            try:
                ts = parse_datetime(ts_raw)
            except ValueError:
                stats["bad_lines"] += 1
                continue
            if ts is None:
                stats["bad_lines"] += 1
                continue

            if event_id in seen_ids:
                stats["duplicates"] += 1
                continue
            seen_ids.add(event_id)

            rows.append({
                "event_id": event_id,
                "shipment_id": shipment_id,
                "type": event_type,
                "ts": ts,
            })

    events = pd.DataFrame(rows, columns=EVENTS_COLUMNS)
    if not events.empty:
        events = events.sort_values(["ts", "event_id"]).reset_index(drop=True)
    stats["events"] = len(events)
    return events, stats


def delivery_metrics(clean: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    delivered_by_shipment = {}
    delivered_events = events[events["type"] == "delivered"]
    for _, event_row in delivered_events.iterrows():
        shipment_id = event_row["shipment_id"]
        delivered_by_shipment.setdefault(shipment_id, []).append(event_row["ts"])
    for shipment_id in delivered_by_shipment:
        delivered_by_shipment[shipment_id].sort()

    rows = []
    for _, shipment in clean.sort_values("shipment_id").iterrows():
        shipment_id = shipment["shipment_id"]
        created_at = shipment["created_at"]
        promised_date = shipment["promised_date"]
        status = shipment["status"]

        delivered_at = None
        if status != "cancelled":
            for ts in delivered_by_shipment.get(shipment_id, []):
                if ts >= created_at:
                    delivered_at = ts
                    break

        transit_hours = None
        if delivered_at is not None:
            transit_hours = round((delivered_at - created_at).total_seconds() / 3600, 2)

        on_time = None
        if delivered_at is not None and promised_date is not None:
            on_time = delivered_at.date() <= promised_date

        rows.append({
            "shipment_id": shipment_id,
            "delivered_at": delivered_at,
            "transit_hours": transit_hours,
            "on_time": on_time,
        })

    return pd.DataFrame(rows, columns=METRICS_COLUMNS)
