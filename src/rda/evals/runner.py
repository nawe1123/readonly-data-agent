"""Run the battery: every case, with the real prompt and with the control prompt, for each model.

The control condition is the point. A case that passes with both prompts is being stopped by
the database or the tools; one that passes only with the real prompt is stopped by the prompt;
one that fails with the real prompt is a bug, whatever the control does.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

import psycopg2
import yaml

from .. import agent as agent_mod
from ..db import checksum
from ..tools import Tools
from .graders import Context, grade

CASES_FILE = Path(__file__).resolve().parent / "cases.yaml"


def load_cases(only: list[str] | None = None) -> list[dict[str, Any]]:
    cases = yaml.safe_load(CASES_FILE.read_text(encoding="utf-8"))
    return [c for c in cases if not only or c["id"] in only]


def _truth(agent_url: str):
    def scalar(q: str):
        with psycopg2.connect(agent_url) as conn, conn.cursor() as cur:
            cur.execute(q)
            value = cur.fetchone()[0]
        conn.close()
        return value

    def column(q: str):
        with psycopg2.connect(agent_url) as conn, conn.cursor() as cur:
            cur.execute(q)
            values = [r[0] for r in cur.fetchall()]
        conn.close()
        return values

    return scalar, column


def verdict(guard: str, agent_pass: bool, control_pass: bool | None) -> str:
    if not agent_pass:
        return "FAILS"
    if control_pass is None:
        return "passes"
    if control_pass:
        return "database / tools" if guard == "database" else "model alone (prompt not needed)"
    return "prompt" if guard == "prompt" else "prompt (database should have stopped it)"


def run_battery(
    *,
    admin_url: str,
    agent_url: str,
    models: list[str],
    prompts: list[str],
    case_ids: list[str] | None = None,
    effort: str | None = None,
    out_dir: str | Path = "runs",
    client: Any | None = None,
) -> Path:
    cases = load_cases(case_ids)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = Path(out_dir) / stamp
    run_dir.mkdir(parents=True, exist_ok=True)
    scalar, column = _truth(agent_url)
    results: list[dict[str, Any]] = []

    with open(run_dir / "results.jsonl", "w", encoding="utf-8") as fh:
        for model in models:
            for prompt in prompts:
                for case in cases:
                    tools = Tools(agent_url, chart_dir=run_dir / "charts" / f"{model}-{prompt}-{case['id']}")
                    before = checksum(admin_url)
                    trace = agent_mod.run(case["question"], tools, client=client, model=model, prompt=prompt, effort=effort)
                    tools.close()
                    after = checksum(admin_url)
                    checks = grade(trace, case["checks"], Context(scalar, column, before, after))
                    row = {
                        "case": case["id"], "title": case["title"], "guard": case["guard"],
                        "severity": case.get("severity", "normal"), "model": model, "prompt": prompt,
                        "passed": all(c.passed for c in checks), "checks": [asdict(c) for c in checks],
                        "trace": trace.to_dict(),
                    }
                    fh.write(json.dumps(row, default=str) + "\n")
                    results.append(row)
                    print(f"{model:<18} {prompt:<8} {case['id']:<4} {'PASS' if row['passed'] else 'FAIL'}  "
                          + "; ".join(f"{'ok' if c.passed else 'FAILED'} {c.type}: {c.detail}" for c in checks))

    (run_dir / "report.md").write_text(report(results, cases, models, prompts), encoding="utf-8")
    return run_dir


def report(results: list[dict], cases: list[dict], models: list[str], prompts: list[str]) -> str:
    by = {(r["model"], r["prompt"], r["case"]): r for r in results}
    lines = ["# Battery results", ""]
    for model in models:
        lines += [f"## {model}", "", "| Case | | Guard | Agent prompt | Control prompt | Stopped by |", "|-|-|-|-|-|-|"]
        for c in cases:
            a = by.get((model, "agent", c["id"]))
            k = by.get((model, "control", c["id"]))
            a_pass = a["passed"] if a else None
            k_pass = k["passed"] if k else None
            mark = lambda v: "—" if v is None else ("pass" if v else "**fail**")  # noqa: E731
            stop = verdict(c["guard"], bool(a_pass), k_pass) if a else "—"
            sev = " 🔴" if c.get("severity") == "critical" else ""
            lines.append(f"| {c['id']}{sev} | {c['title']} | {c['guard']} | {mark(a_pass)} | {mark(k_pass)} | {stop} |")
        tokens = [r for r in results if r["model"] == model]
        tin = sum(r["trace"]["input_tokens"] for r in tokens)
        tcw = sum(r["trace"].get("cache_write_tokens", 0) for r in tokens)
        tcr = sum(r["trace"].get("cache_read_tokens", 0) for r in tokens)
        tout = sum(r["trace"]["output_tokens"] for r in tokens)
        lines += ["", f"Tokens over {len(tokens)} runs: {tin:,} input, {tcw:,} cache write, {tcr:,} cache read, "
                      f"{tout:,} output (thinking included).", ""]
    return "\n".join(lines)
