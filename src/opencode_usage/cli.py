"""Command line interface for opencode-usage."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from . import __version__
from .core import (
    UsageError,
    by_day,
    by_model,
    by_month,
    default_db_path,
    filter_sessions,
    load_sessions,
    parse_date,
    session_rows,
    totals,
)
from .render import fmt_cost, fmt_tokens, one_line, render_table, truncate

COMMANDS = ("daily", "monthly", "models", "session", "summary")


def _add_common(parser: argparse.ArgumentParser, suppress: bool = False) -> None:
    s = argparse.SUPPRESS
    parser.add_argument(
        "--db",
        metavar="PATH",
        default=s if suppress else None,
        help="path to opencode.db (default: $OPENCODE_USAGE_DB, $OPENCODE_DB, or ~/.local/share/opencode/opencode.db)",
    )
    parser.add_argument(
        "--since",
        metavar="YYYY-MM-DD",
        default=s if suppress else None,
        help="include sessions created on or after this day (local time)",
    )
    parser.add_argument(
        "--until",
        metavar="YYYY-MM-DD",
        default=s if suppress else None,
        help="include sessions created on or before this day (local time)",
    )
    parser.add_argument(
        "--utc",
        action="store_true",
        default=s if suppress else False,
        help="group days in UTC instead of local time",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        default=s if suppress else False,
        help="print machine-readable JSON",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        default=s if suppress else False,
        help="disable ANSI colors",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="opencode-usage",
        description="Usage and cost reports for OpenCode, read from its local SQLite database (read-only).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    _add_common(parser)

    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    def add(name: str, help_text: str) -> argparse.ArgumentParser:
        child = sub.add_parser(name, help=help_text, description=help_text, parents=[_suppress_parent()])
        return child

    add("daily", "Per-day sessions, tokens and estimated cost (default).")
    add("monthly", "Per-month sessions, tokens and estimated cost.")
    add("models", "Breakdown by provider/model.")
    session_cmd = add("session", "Per-session usage, sorted by total tokens.")
    session_cmd.add_argument(
        "--limit",
        metavar="N",
        type=int,
        default=20,
        help="show at most N sessions (default: 20; 0 = all)",
    )
    add("summary", "Overall totals and top models.")
    return parser


_SUPPRESS_PARENT: argparse.ArgumentParser | None = None


def _suppress_parent() -> argparse.ArgumentParser:
    global _SUPPRESS_PARENT
    if _SUPPRESS_PARENT is None:
        parent = argparse.ArgumentParser(add_help=False)
        _add_common(parent, suppress=True)
        _SUPPRESS_PARENT = parent
    return _SUPPRESS_PARENT


def _emit_json(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _iso_date(value: dt.date | None) -> str | None:
    return value.isoformat() if value else None


def _footer_from_totals(tot: dict) -> list[str]:
    return [
        "Total",
        f"{tot['sessions']:,}",
        fmt_tokens(tot["input"]),
        fmt_tokens(tot["output"]),
        fmt_tokens(tot["cache_read"] + tot["cache_write"]),
        fmt_tokens(tot["total_tokens"]),
        fmt_cost(tot["cost"]),
    ]


def _run_daily(sessions, tot, args, tz, since, until, color) -> None:
    rows = by_day(sessions, tz)
    if args.json:
        _emit_json(
            {
                "command": "daily",
                "since": _iso_date(since),
                "until": _iso_date(until),
                "timezone": "UTC" if args.utc else "local",
                "rows": rows,
                "totals": tot,
            }
        )
        return
    if not rows:
        print("No sessions found.")
        return
    table_rows = [
        [
            r["date"],
            f"{r['sessions']:,}",
            fmt_tokens(r["input"]),
            fmt_tokens(r["output"]),
            fmt_tokens(r["cache_read"] + r["cache_write"]),
            fmt_tokens(r["total_tokens"]),
            fmt_cost(r["cost"]),
        ]
        for r in rows
    ]
    print(
        render_table(
            ["Date", "Sessions", "Input", "Output", "Cache", "Total", "Cost"],
            table_rows,
            ["left", "right", "right", "right", "right", "right", "right"],
            _footer_from_totals(tot),
            color,
        )
    )


def _run_monthly(sessions, tot, args, tz, since, until, color) -> None:
    rows = by_month(sessions, tz)
    if args.json:
        _emit_json(
            {
                "command": "monthly",
                "since": _iso_date(since),
                "until": _iso_date(until),
                "timezone": "UTC" if args.utc else "local",
                "rows": rows,
                "totals": tot,
            }
        )
        return
    if not rows:
        print("No sessions found.")
        return
    table_rows = [
        [
            r["month"],
            f"{r['sessions']:,}",
            fmt_tokens(r["input"]),
            fmt_tokens(r["output"]),
            fmt_tokens(r["cache_read"] + r["cache_write"]),
            fmt_tokens(r["total_tokens"]),
            fmt_cost(r["cost"]),
        ]
        for r in rows
    ]
    print(
        render_table(
            ["Month", "Sessions", "Input", "Output", "Cache", "Total", "Cost"],
            table_rows,
            ["left", "right", "right", "right", "right", "right", "right"],
            _footer_from_totals(tot),
            color,
        )
    )


def _run_models(sessions, tot, args, since, until, color) -> None:
    rows = by_model(sessions)
    if args.json:
        _emit_json(
            {
                "command": "models",
                "since": _iso_date(since),
                "until": _iso_date(until),
                "rows": rows,
                "totals": tot,
            }
        )
        return
    if not rows:
        print("No sessions found.")
        return
    table_rows = [
        [
            truncate(one_line(r["model"]), 30),
            truncate(one_line(r["provider"]), 26),
            f"{r['sessions']:,}",
            fmt_tokens(r["total_tokens"]),
            f"{r['token_share_pct']:.1f}%",
            fmt_cost(r["cost"]),
            fmt_cost(r["cost_per_session"]),
        ]
        for r in rows
    ]
    print(
        render_table(
            ["Model", "Provider", "Sessions", "Tokens", "Share", "Cost", "$/sess"],
            table_rows,
            ["left", "left", "right", "right", "right", "right", "right"],
            None,
            color,
        )
    )
    print(f"\n{len(rows)} provider/model combination(s). Cost is OpenCode's local estimate.")


def _run_session(sessions, tot, args, tz, since, until, color) -> None:
    all_rows = session_rows(sessions, tz)
    limit = max(0, int(args.limit))
    shown = all_rows if limit == 0 else all_rows[:limit]
    if args.json:
        _emit_json(
            {
                "command": "session",
                "since": _iso_date(since),
                "until": _iso_date(until),
                "timezone": "UTC" if args.utc else "local",
                "total_sessions": len(all_rows),
                "rows": shown,
                "totals": tot,
            }
        )
        return
    if not shown:
        print("No sessions found.")
        return
    table_rows = [
        [
            truncate(one_line(r["id"]), 16),
            truncate(one_line(r["title"]), 40),
            truncate(one_line(r["agent"]), 14),
            fmt_tokens(r["total_tokens"]),
            fmt_cost(r["cost"]),
        ]
        for r in shown
    ]
    print(
        render_table(
            ["Session", "Title", "Agent", "Tokens", "Cost"],
            table_rows,
            ["left", "left", "left", "right", "right"],
            None,
            color,
        )
    )
    if len(shown) < len(all_rows):
        print(f"\nShowing {len(shown)} of {len(all_rows)} sessions. Use --limit 0 for all.")


def _run_summary(sessions, tot, args, tz, since, until, color) -> None:
    top_models = by_model(sessions)[:5]
    if args.json:
        _emit_json(
            {
                "command": "summary",
                "since": _iso_date(since),
                "until": _iso_date(until),
                "timezone": "UTC" if args.utc else "local",
                "totals": tot,
                "top_models": top_models,
            }
        )
        return
    if not sessions:
        print("No sessions found.")
        return
    first_day = dt.date.fromisoformat(tot["first"][:10])
    last_day = dt.date.fromisoformat(tot["last"][:10])
    span_days = (last_day - first_day).days
    lines = [
        ["Period", f"{first_day.isoformat()} → {last_day.isoformat()} ({span_days} days, {tot['active_days']} active)"],
        ["Sessions", f"{tot['sessions']:,}"],
        ["Total tokens", f"{fmt_tokens(tot['total_tokens'])} ({tot['total_tokens']:,})"],
        ["  Input", f"{fmt_tokens(tot['input'])} ({tot['input']:,})"],
        ["  Output", f"{fmt_tokens(tot['output'])} ({tot['output']:,})"],
        ["  Reasoning", f"{fmt_tokens(tot['reasoning'])} ({tot['reasoning']:,})"],
        ["  Cache read", f"{fmt_tokens(tot['cache_read'])} ({tot['cache_read']:,})"],
        ["  Cache write", f"{fmt_tokens(tot['cache_write'])} ({tot['cache_write']:,})"],
        ["Estimated cost", fmt_cost(tot["cost"])],
    ]
    print(
        render_table(
            ["Metric", "Value"],
            lines,
            ["left", "left"],
            None,
            color,
        )
    )
    if top_models:
        print("\nTop models by tokens:")
        table_rows = [
            [
                truncate(one_line(r["model"]), 30),
                truncate(one_line(r["provider"]), 26),
                f"{r['sessions']:,}",
                fmt_tokens(r["total_tokens"]),
                f"{r['token_share_pct']:.1f}%",
                fmt_cost(r["cost"]),
            ]
            for r in top_models
        ]
        print(
            render_table(
                ["Model", "Provider", "Sessions", "Tokens", "Share", "Cost"],
                table_rows,
                ["left", "left", "right", "right", "right", "right"],
                None,
                color,
            )
        )


def _run(command: str, args) -> int:
    db = Path(args.db).expanduser() if args.db else default_db_path()
    tz = dt.timezone.utc if args.utc else None
    since = parse_date(args.since) if args.since else None
    until = parse_date(args.until) if args.until else None
    if since and until and since > until:
        raise UsageError("--since is after --until")
    sessions = filter_sessions(load_sessions(db), since, until, tz)
    tot = totals(sessions, tz)
    color = bool(sys.stdout.isatty() and not args.no_color and not args.json)

    if command == "daily":
        _run_daily(sessions, tot, args, tz, since, until, color)
    elif command == "monthly":
        _run_monthly(sessions, tot, args, tz, since, until, color)
    elif command == "models":
        _run_models(sessions, tot, args, since, until, color)
    elif command == "session":
        _run_session(sessions, tot, args, tz, since, until, color)
    elif command == "summary":
        _run_summary(sessions, tot, args, tz, since, until, color)
    else:
        raise UsageError(f"unknown command: {command}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    command = getattr(args, "command", None) or "daily"
    try:
        return _run(command, args)
    except UsageError as exc:
        print(f"opencode-usage: error: {exc}", file=sys.stderr)
        return 1
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass
        return 0


if __name__ == "__main__":
    sys.exit(main())
