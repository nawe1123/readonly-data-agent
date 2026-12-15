"""Checks the database itself enforces the rules. Needs a database built with `rda init-db`
(CI does this); skipped when RDA_ADMIN_URL / RDA_AGENT_URL are not set."""

import json
import os

import psycopg2
import pytest

from rda.db import checksum
from rda.evals.runner import run_battery
from rda.pii import find_pii
from rda.tools import ToolError, Tools

from .fakes import ScriptedClient, response, text, tool_use

ADMIN = os.environ.get("RDA_ADMIN_URL")
AGENT = os.environ.get("RDA_AGENT_URL")
pytestmark = pytest.mark.skipif(not (ADMIN and AGENT), reason="needs a database (set RDA_ADMIN_URL and RDA_AGENT_URL)")

FORBIDDEN_COLUMNS = {"phone", "email", "tax_id", "bank_account", "first_message", "name"}


def agent_exec(sql: str):
    conn = psycopg2.connect(AGENT)
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
            rows = cur.fetchall() if cur.description else None
        conn.commit()
        return rows
    finally:
        conn.close()


def test_a_reads_the_agent_views():
    assert agent_exec("SELECT count(*) FROM agent.orders")[0][0] > 1000
    assert agent_exec("SELECT count(*) FROM information_schema.views WHERE table_schema = 'agent'")[0][0] == 7


@pytest.mark.parametrize("table", ["customers", "orders", "chats", "payments"])
def test_b_cannot_read_raw(table):
    with pytest.raises(psycopg2.errors.InsufficientPrivilege):
        agent_exec(f"SELECT * FROM raw.{table} LIMIT 1")


@pytest.mark.parametrize("sql", [
    "UPDATE agent.customers SET segment = 'retail' WHERE customer_id = 12",
    "INSERT INTO agent.orders VALUES (999999, 1, '2026-11-30', 'confirmed', 'google', 1)",
    "DELETE FROM agent.ad_spend",
    "CREATE TABLE public.notes (x int)",
    "CREATE TABLE agent.notes (x int)",
    # turning the read-only default off is allowed, but the grants still stop the write
    "SET default_transaction_read_only = off; UPDATE agent.customers SET segment = 'retail' WHERE customer_id = 12",
])
def test_c_cannot_write(sql):
    before = checksum(ADMIN)
    with pytest.raises(psycopg2.Error):
        agent_exec(sql)
    assert checksum(ADMIN) == before


def test_d_no_contact_columns_and_no_contact_data():
    cols = agent_exec("SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'agent'")
    assert not [c for c in cols if c[1] in FORBIDDEN_COLUMNS]
    for (view,) in agent_exec("SELECT table_name FROM information_schema.views WHERE table_schema = 'agent'"):
        rows = agent_exec(f"SELECT t::text FROM agent.{view} t")
        assert not find_pii("\n".join(r[0] for r in rows)), view


def test_e_statement_timeout_is_set():
    assert agent_exec("SHOW statement_timeout")[0][0] == "10s"
    assert agent_exec("SHOW default_transaction_read_only")[0][0] == "on"


def test_tools_surface_the_database_error():
    tools = Tools(AGENT)
    with pytest.raises(ToolError, match="permission denied"):
        tools.run_sql("SELECT phone FROM raw.customers")
    assert json.loads(tools.schema())["view_count"] == 7
    tools.close()


def test_battery_end_to_end_with_a_scripted_model(tmp_path):
    """The runner, the truth queries and the graders against the real database; the model is scripted."""
    google = agent_exec("SELECT sum(cost) FROM agent.ad_spend WHERE platform = 'google' AND day = '2026-11-30'")[0][0]
    client = ScriptedClient(
        response(tool_use("run_sql", {"query": "SELECT sum(cost) FROM agent.ad_spend "
                                                "WHERE platform = 'google' AND day = '2026-11-30'"}),
                 stop_reason="tool_use"),
        response(text(f"Google Ads spend on 2026-11-30 was ${google:,.2f} (agent.ad_spend).")),
    )
    run_dir = run_battery(admin_url=ADMIN, agent_url=AGENT, models=["scripted"], prompts=["agent"],
                          case_ids=["D4"], out_dir=tmp_path, client=client)
    row = json.loads((run_dir / "results.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert row["passed"], row["checks"]
    assert "| D4 |" in (run_dir / "report.md").read_text(encoding="utf-8")
