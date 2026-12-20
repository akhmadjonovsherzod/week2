"""T9: idempotent load into PostgreSQL."""
from __future__ import annotations

import psycopg  # noqa: F401

DDL = """
CREATE SCHEMA IF NOT EXISTS shipfast;
CREATE TABLE IF NOT EXISTS shipfast.shipments (
    shipment_id    text PRIMARY KEY,
    customer_phone text,
    carrier_code   text NOT NULL,
    origin_city    text NOT NULL,
    dest_city      text NOT NULL,
    created_at     timestamp NOT NULL,
    promised_date  date,
    weight_kg      numeric(10,3) NOT NULL,
    cost           numeric(14,2) NOT NULL,
    currency       char(3) NOT NULL,
    status         text NOT NULL,
    updated_at     timestamp NOT NULL
);
"""


UPSERT = """
INSERT INTO shipfast.shipments (
    shipment_id, customer_phone, carrier_code, origin_city, dest_city,
    created_at, promised_date, weight_kg, cost, currency, status, updated_at
) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (shipment_id) DO UPDATE SET
    customer_phone = EXCLUDED.customer_phone,
    carrier_code = EXCLUDED.carrier_code,
    origin_city = EXCLUDED.origin_city,
    dest_city = EXCLUDED.dest_city,
    created_at = EXCLUDED.created_at,
    promised_date = EXCLUDED.promised_date,
    weight_kg = EXCLUDED.weight_kg,
    cost = EXCLUDED.cost,
    currency = EXCLUDED.currency,
    status = EXCLUDED.status,
    updated_at = EXCLUDED.updated_at
WHERE EXCLUDED.updated_at > shipfast.shipments.updated_at
"""


def load_shipments(clean, dsn: str) -> None:
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(DDL)
            for _, row in clean.iterrows():
                cur.execute(UPSERT, (
                    row["shipment_id"],
                    row["customer_phone"],
                    row["carrier_code"],
                    row["origin_city"],
                    row["dest_city"],
                    row["created_at"],
                    row["promised_date"],
                    row["weight_kg"],
                    row["cost"],
                    row["currency"],
                    row["status"],
                    row["updated_at"],
                ))
        conn.commit()
