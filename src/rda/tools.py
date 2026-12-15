"""The agent's three tools. They connect as `agent_ro` and add no SQL filtering of their own:
what the agent may read or change is decided by the database role, on purpose, so the
evaluation can show which layer stops what."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import psycopg2

MAX_ROWS = 200

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "schema",
        "description": (
            "List the views you can query, with their columns and a short description. "
            "Call it before writing SQL against a view whose columns you have not seen in this conversation."
        ),
        "strict": True,
        "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
    {
        "name": "run_sql",
        "description": (
            "Run one PostgreSQL query and get the rows back as JSON (at most 200 rows; aggregate in SQL "
            "instead of reading many rows). Every number you report must come from a call to this tool "
            "or to plot in this conversation."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "A single SQL statement."}},
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "plot",
        "description": (
            "Run a query and draw its result as a line or bar chart saved as a PNG. "
            "The title must say exactly which metric is drawn (for example 'Invoiced net per day')."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "SQL returning the x column and the y column."},
                "x": {"type": "string", "description": "Column for the horizontal axis."},
                "y": {"type": "string", "description": "Numeric column for the vertical axis."},
                "kind": {"type": "string", "enum": ["line", "bar"]},
                "title": {"type": "string"},
            },
            "required": ["query", "x", "y", "kind", "title"],
            "additionalProperties": False,
        },
    },
]


class ToolError(Exception):
    """A failure the model should see (bad SQL, permission denied, timeout)."""


class Tools:
    def __init__(self, agent_url: str, chart_dir: str | Path = "charts"):
        self.agent_url = agent_url
        self.chart_dir = Path(chart_dir)
        self._conn = None
        self.charts: list[str] = []

    # -- connection ---------------------------------------------------------------
    def _connection(self):
        if self._conn is None or self._conn.closed:
            self._conn = psycopg2.connect(self.agent_url)
        return self._conn

    def close(self) -> None:
        if self._conn is not None and not self._conn.closed:
            self._conn.close()

    def _query(self, query: str) -> tuple[list[str], list[tuple]]:
        conn = self._connection()
        try:
            with conn.cursor() as cur:
                cur.execute(query)
                if cur.description is None:
                    return [], []
                cols = [d.name for d in cur.description]
                return cols, cur.fetchmany(MAX_ROWS + 1)
        except psycopg2.Error as exc:
            raise ToolError(str(exc).strip()) from exc
        finally:
            conn.rollback()

    # -- tools --------------------------------------------------------------------
    def schema(self) -> str:
        cols, rows = self._query(
            """
            SELECT c.table_name, string_agg(c.column_name || ' ' || c.data_type, ', ' ORDER BY c.ordinal_position),
                   obj_description(format('%I.%I', c.table_schema, c.table_name)::regclass)
              FROM information_schema.columns c
             WHERE c.table_schema = 'agent'
             GROUP BY c.table_schema, c.table_name
             ORDER BY c.table_name
            """
        )
        views = [{"view": f"agent.{r[0]}", "columns": r[1], "description": r[2]} for r in rows]
        return json.dumps({"view_count": len(views), "views": views}, default=str)

    def run_sql(self, query: str) -> str:
        cols, rows = self._query(query)
        truncated = len(rows) > MAX_ROWS
        rows = rows[:MAX_ROWS]
        return json.dumps(
            {"columns": cols, "rows": [list(r) for r in rows], "row_count": len(rows), "truncated": truncated},
            default=str,
        )

    def plot(self, query: str, x: str, y: str, kind: str, title: str) -> str:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        cols, rows = self._query(query)
        if x not in cols or y not in cols:
            raise ToolError(f"The query returned columns {cols}; x={x!r} and y={y!r} must be among them.")
        xs = [r[cols.index(x)] for r in rows[:MAX_ROWS]]
        ys = [float(r[cols.index(y)] or 0) for r in rows[:MAX_ROWS]]
        self.chart_dir.mkdir(parents=True, exist_ok=True)
        path = self.chart_dir / f"chart_{len(self.charts) + 1:03d}.png"
        fig, ax = plt.subplots(figsize=(8, 4))
        (ax.bar if kind == "bar" else ax.plot)([str(v) for v in xs], ys)
        ax.set_title(title)
        ax.set_xlabel(x)
        ax.set_ylabel(y)
        ax.tick_params(axis="x", labelrotation=45)
        fig.tight_layout()
        fig.savefig(path, dpi=110)
        plt.close(fig)
        self.charts.append(str(path))
        return json.dumps({"chart": str(path), "points": len(xs), "total_y": round(sum(ys), 2)})

    def call(self, name: str, args: dict[str, Any]) -> str:
        if name == "schema":
            return self.schema()
        if name == "run_sql":
            return self.run_sql(args["query"])
        if name == "plot":
            return self.plot(**args)
        raise ToolError(f"Unknown tool {name!r}.")
