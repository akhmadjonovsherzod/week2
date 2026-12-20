"""T4: shipment cleaning."""
from __future__ import annotations

import json
import pathlib

import pandas as pd

from .parsing import normalize_phone, parse_amount, parse_date, parse_datetime, parse_weight

CLEAN_COLUMNS = ["shipment_id", "customer_phone", "carrier_code", "origin_city", "dest_city", "created_at",
                 "promised_date", "weight_kg", "cost", "currency", "status", "updated_at"]


def load_reference(data_dir) -> tuple[list[dict], dict]:
    d = pathlib.Path(data_dir)
    carriers = json.loads((d / "carriers.json").read_text(encoding="utf-8"))["carriers"]
    cities = json.loads((d / "cities.json").read_text(encoding="utf-8"))
    return carriers, cities


def read_shipments(path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")


def clean_shipments(raw: pd.DataFrame, carriers: list[dict], cities: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    carrier_codes = {str(item["code"]).strip().upper() for item in carriers}
    city_lookup = {}
    for canonical, aliases in cities.items():
        city_lookup[str(canonical).strip().casefold()] = canonical
        for alias in aliases:
            city_lookup[str(alias).strip().casefold()] = canonical

    latest = {}
    rejects = []

    for row_number, (_, row) in enumerate(raw.iterrows(), start=1):
        shipment_id = str(row.get("shipment_id", "")).strip()
        if not shipment_id:
            rejects.append({"row": row_number, "shipment_id": "", "reason": "MISSING_ID"})
            continue
        updated_at = parse_datetime(row.get("updated_at", ""))
        old = latest.get(shipment_id)
        if old is None or updated_at >= old["updated_at"]:
            latest[shipment_id] = {"row": row_number, "data": row, "updated_at": updated_at}

    clean_rows = []
    valid_statuses = {"created", "in_transit", "delivered", "cancelled", "lost"}

    for shipment_id, item in latest.items():
        row = item["data"]
        row_number = item["row"]
        try:
            created_at = parse_datetime(row.get("created_at", ""))
        except ValueError:
            created_at = None
        promised_value = row.get("promised_date", "")
        try:
            promised_date = parse_date(promised_value)
        except ValueError:
            promised_date = "BAD"
        if created_at is None or promised_date == "BAD":
            rejects.append({"row": row_number, "shipment_id": shipment_id, "reason": "BAD_DATE"})
            continue

        try:
            weight_kg = parse_weight(row.get("weight_kg", ""))
        except ValueError:
            weight_kg = None
        if weight_kg is None or weight_kg <= 0:
            rejects.append({"row": row_number, "shipment_id": shipment_id, "reason": "BAD_WEIGHT"})
            continue

        try:
            cost = parse_amount(row.get("cost", ""))
        except ValueError:
            cost = None
        if cost is None or cost <= 0:
            rejects.append({"row": row_number, "shipment_id": shipment_id, "reason": "BAD_COST"})
            continue

        carrier_code = str(row.get("carrier_code", "")).strip().upper()
        if carrier_code not in carrier_codes:
            rejects.append({"row": row_number, "shipment_id": shipment_id, "reason": "UNKNOWN_CARRIER"})
            continue

        origin_key = str(row.get("origin_city", "")).strip().casefold()
        dest_key = str(row.get("dest_city", "")).strip().casefold()
        if origin_key not in city_lookup or dest_key not in city_lookup:
            rejects.append({"row": row_number, "shipment_id": shipment_id, "reason": "UNKNOWN_CITY"})
            continue

        status = str(row.get("status", "")).strip().lower().replace("-", "_").replace(" ", "_")
        if status == "canceled":
            status = "cancelled"
        if status not in valid_statuses:
            rejects.append({"row": row_number, "shipment_id": shipment_id, "reason": "BAD_STATUS"})
            continue

        clean_rows.append({
            "shipment_id": shipment_id,
            "customer_phone": normalize_phone(row.get("customer_phone", "")),
            "carrier_code": carrier_code,
            "origin_city": city_lookup[origin_key],
            "dest_city": city_lookup[dest_key],
            "created_at": created_at,
            "promised_date": promised_date,
            "weight_kg": weight_kg,
            "cost": cost,
            "currency": str(row.get("currency", "")).strip().upper(),
            "status": status,
            "updated_at": item["updated_at"],
        })

    clean = pd.DataFrame(clean_rows, columns=CLEAN_COLUMNS)
    if not clean.empty:
        clean = clean.sort_values("shipment_id").reset_index(drop=True)
    reject_frame = pd.DataFrame(rejects, columns=["row", "shipment_id", "reason"])
    if not reject_frame.empty:
        reject_frame = reject_frame.sort_values("row").reset_index(drop=True)
    return clean, reject_frame
