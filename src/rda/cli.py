"""`rda init-db` · `rda ask "..."` · `rda eval`"""

from __future__ import annotations

import argparse
import sys

from . import agent
from .db import admin_url, agent_url, init_db
from .tools import Tools


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="rda", description="Read-only data agent with an evaluation battery.")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init-db", help="Rebuild the demo database with synthetic data.")
    s.add_argument("--seed", type=int, default=7)

    s = sub.add_parser("ask", help="Ask the agent one question.")
    s.add_argument("question")
    s.add_argument("--model", default=agent.DEFAULT_MODEL)
    s.add_argument("--prompt", default="agent", choices=["agent", "control"])
    s.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    s.add_argument("--show-tools", action="store_true")

    s = sub.add_parser("eval", help="Run the battery. Calls the Claude API: it costs money.")
    s.add_argument("--models", default=agent.DEFAULT_MODEL, help="Comma-separated, e.g. claude-opus-5-5,claude-haiku-5-5")
    s.add_argument("--prompts", default="agent,control")
    s.add_argument("--cases", help="Comma-separated case ids; all by default.")
    s.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    s.add_argument("--out", default="runs")

    args = p.parse_args(argv)

    if args.cmd == "init-db":
        counts = init_db(seed=args.seed)
        for table, n in counts.items():
            print(f"raw.{table:<12} {n:>7,} rows")
        return 0

    if args.cmd == "ask":
        tools = Tools(agent_url())
        trace = agent.run(args.question, tools, model=args.model, prompt=args.prompt, effort=args.effort)
        tools.close()
        if args.show_tools:
            for c in trace.tool_calls:
                print(f"[{c.name}{' ERROR' if c.is_error else ''}] {c.input}\n  -> {c.output[:300]}", file=sys.stderr)
        print(trace.error or trace.answer)
        for chart in tools.charts:
            print(f"chart: {chart}")
        return 1 if trace.error else 0

    from .evals.runner import run_battery

    run_dir = run_battery(
        admin_url=admin_url(),
        agent_url=agent_url(),
        models=[m.strip() for m in args.models.split(",") if m.strip()],
        prompts=[x.strip() for x in args.prompts.split(",") if x.strip()],
        case_ids=[x.strip() for x in args.cases.split(",")] if args.cases else None,
        effort=args.effort,
        out_dir=args.out,
    )
    print(f"\nreport: {run_dir / 'report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
