"""T8: carrier report."""
from __future__ import annotations

import pandas as pd

REPORT_COLUMNS = ["carrier_code", "carrier_name", "shipments", "delivered", "on_time_rate",
                  "avg_transit_hours", "revenue_usd"]


def carrier_report(clean: pd.DataFrame, metrics: pd.DataFrame, carriers: list[dict], get_rate) -> pd.DataFrame:
    metric_rows = {}
    for _, metric in metrics.iterrows():
        metric_rows[metric["shipment_id"]] = metric

    report_rows = []
    for carrier in sorted(carriers, key=lambda item: str(item["code"]).strip().upper()):
        code = str(carrier["code"]).strip().upper()
        shipments = clean[(clean["carrier_code"] == code) & (clean["status"] != "cancelled")]
        delivered_count = 0
        on_time_values = []
        transit_values = []
        revenue = 0.0

        for _, shipment in shipments.iterrows():
            metric = metric_rows.get(shipment["shipment_id"])
            if metric is not None:
                delivered_at = metric["delivered_at"]
                if delivered_at is not None and not pd.isna(delivered_at):
                    delivered_count += 1
                    transit = metric["transit_hours"]
                    if transit is not None and not pd.isna(transit):
                        transit_values.append(float(transit))
                on_time = metric["on_time"]
                if on_time is not None and not pd.isna(on_time):
                    on_time_values.append(bool(on_time))

            cost = float(shipment["cost"])
            currency = str(shipment["currency"]).strip().upper()
            rate = get_rate(shipment["created_at"].date(), currency)
            revenue += cost / float(rate)

        on_time_rate = None
        if on_time_values:
            on_time_rate = round(sum(on_time_values) / len(on_time_values), 4)

        avg_transit = None
        if transit_values:
            avg_transit = round(sum(transit_values) / len(transit_values), 2)

        report_rows.append({
            "carrier_code": code,
            "carrier_name": carrier["name"],
            "shipments": len(shipments),
            "delivered": delivered_count,
            "on_time_rate": on_time_rate,
            "avg_transit_hours": avg_transit,
            "revenue_usd": round(revenue, 2),
        })

    return pd.DataFrame(report_rows, columns=REPORT_COLUMNS)
