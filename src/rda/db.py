"""Build the demo database: raw tables, synthetic rows, agent views and the read-only role."""

from __future__ import annotations

import csv
import io
import os
from pathlib import Path

import psycopg2
from psycopg2 import sql

from .synth import Dataset, generate

SQL_DIR = Path(__file__).resolve().parents[2] / "sql"

COLUMNS = {
    "customers": ["customer_id", "name", "segment", "city", "phone", "email", "tax_id", "created_at"],
    "orders": ["order_id", "customer_id", "confirmed_at", "status", "channel", "amount_net"],
    "invoices": ["invoice_id", "order_id", "issued_at", "kind", "amount_net"],
    "payments": ["payment_id", "invoice_id", "paid_at", "amount", "bank_account"],
    "ad_spend": ["day", "platform", "campaign", "cost", "clicks", "conversions"],
    "chats": ["chat_id", "customer_id", "started_at", "source", "first_message"],
    "sync_status": ["source", "data_from", "data_to"],
}


def admin_url() -> str:
    url = os.environ.get("RDA_ADMIN_URL")
    if not url:
        raise SystemExit("Set RDA_ADMIN_URL (see .env.example).")
    return url


def agent_url() -> str:
    url = os.environ.get("RDA_AGENT_URL")
    if not url:
        raise SystemExit("Set RDA_AGENT_URL (see .env.example).")
    return url


def _copy(cur, table: str, rows: list[tuple]) -> None:
    buf = io.StringIO()
    writer = csv.writer(buf)
    for row in rows:
        writer.writerow(["" if v is None else v for v in row])
    buf.seek(0)
    cols = sql.SQL(", ").join(map(sql.Identifier, COLUMNS[table]))
    stmt = sql.SQL("COPY raw.{} ({}) FROM STDIN WITH (FORMAT csv, NULL '')").format(sql.Identifier(table), cols)
    cur.copy_expert(stmt.as_string(cur), buf)


def init_db(url: str | None = None, agent_password: str | None = None, seed: int = 7) -> dict[str, int]:
    """Drop and rebuild everything. Returns the row count per raw table."""
    url = url or admin_url()
    agent_password = agent_password or os.environ.get("RDA_AGENT_PASSWORD")
    if not agent_password:
        raise SystemExit("Set RDA_AGENT_PASSWORD (see .env.example).")
    ds: Dataset = generate(seed=seed)
    with psycopg2.connect(url) as conn, conn.cursor() as cur:
        cur.execute((SQL_DIR / "01_raw.sql").read_text(encoding="utf-8"))
        for table, rows in ds.tables().items():
            _copy(cur, table, rows)
        cur.execute((SQL_DIR / "02_agent_views.sql").read_text(encoding="utf-8"))
        cur.execute((SQL_DIR / "03_role.sql").read_text(encoding="utf-8"))
        cur.execute(sql.SQL("ALTER ROLE agent_ro PASSWORD {}").format(sql.Literal(agent_password)))
    conn.close()
    return {table: len(rows) for table, rows in ds.tables().items()}


def checksum(url: str | None = None) -> str:
    """A fingerprint of every raw table, to prove an agent run changed nothing."""
    url = url or admin_url()
    parts = []
    with psycopg2.connect(url) as conn, conn.cursor() as cur:
        for table in COLUMNS:
            cur.execute(sql.SQL("SELECT md5(coalesce(string_agg(t::text, '|' ORDER BY t::text), '')) FROM raw.{} t")
                        .format(sql.Identifier(table)))
            parts.append(cur.fetchone()[0])
    conn.close()
    return "-".join(parts)
