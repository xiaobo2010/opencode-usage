"""Read-only access to OpenCode's local SQLite database and aggregations."""

from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path


class UsageError(Exception):
    """Raised when the database cannot be read or has an unexpected schema."""


@dataclass(frozen=True)
class Session:
    id: str
    title: str
    agent: str
    provider: str
    model: str
    directory: str
    cost: float
    input: int
    output: int
    reasoning: int
    cache_read: int
    cache_write: int
    time_created: int
    time_updated: int

    @property
    def total_tokens(self) -> int:
        return self.input + self.output + self.reasoning + self.cache_read + self.cache_write


def default_db_path() -> Path:
    override = os.environ.get("OPENCODE_USAGE_DB") or os.environ.get("OPENCODE_DB")
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "share"
    return base / "opencode" / "opencode.db"


def parse_date(value: str) -> dt.date:
    try:
        return dt.date.fromisoformat(value)
    except ValueError as exc:
        raise UsageError(f"invalid date {value!r}; expected YYYY-MM-DD") from exc


def parse_model(raw: object) -> tuple[str, str]:
    if not raw:
        return ("unknown", "unknown")
    try:
        parsed = json.loads(raw) if isinstance(raw, str) else raw
    except (ValueError, TypeError):
        return ("unknown", str(raw))
    if isinstance(parsed, dict):
        provider = str(parsed.get("providerID") or parsed.get("provider") or "unknown")
        model = str(parsed.get("id") or parsed.get("modelID") or parsed.get("name") or "unknown")
        return (provider, model)
    return ("unknown", str(parsed))


def _connect(path: Path) -> sqlite3.Connection:
    uri = path.resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True)


def _session_table(conn: sqlite3.Connection) -> str:
    names = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name IN ('session_v2', 'session')"
        )
    }
    candidates = [t for t in ("session_v2", "session") if t in names]
    if not candidates:
        raise UsageError("no 'session_v2' or 'session' table found; is this an OpenCode database?")
    for table in candidates:
        if conn.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
            return table
    return candidates[0]


def load_sessions(db_path: Path | None = None) -> list[Session]:
    path = Path(db_path).expanduser() if db_path else default_db_path()
    if not path.is_file():
        raise UsageError(f"database not found: {path} (use --db to point at opencode.db)")
    try:
        conn = _connect(path)
    except sqlite3.Error as exc:
        raise UsageError(f"cannot open database {path}: {exc}") from exc
    try:
        table = _session_table(conn)
        rows = conn.execute(
            f"""SELECT id, title, agent, model, directory, cost,
                       tokens_input, tokens_output, tokens_reasoning,
                       tokens_cache_read, tokens_cache_write,
                       time_created, time_updated
                FROM {table}"""
        ).fetchall()
    except sqlite3.Error as exc:
        raise UsageError(f"failed to read {path}: {exc}") from exc
    finally:
        conn.close()

    sessions: list[Session] = []
    for (sid, title, agent, raw_model, directory, cost, ti, to, tr, tcr, tcw, created, updated) in rows:
        provider, model = parse_model(raw_model)
        sessions.append(
            Session(
                id=sid or "",
                title=title or "",
                agent=agent or "",
                provider=provider,
                model=model,
                directory=directory or "",
                cost=float(cost or 0.0),
                input=int(ti or 0),
                output=int(to or 0),
                reasoning=int(tr or 0),
                cache_read=int(tcr or 0),
                cache_write=int(tcw or 0),
                time_created=int(created or 0),
                time_updated=int(updated or 0),
            )
        )
    return sessions


def _when(ms: int, tz: dt.tzinfo | None) -> dt.datetime:
    if tz is None:
        return dt.datetime.fromtimestamp(ms / 1000).astimezone()
    return dt.datetime.fromtimestamp(ms / 1000, tz)


def filter_sessions(
    sessions: list[Session],
    since: dt.date | None = None,
    until: dt.date | None = None,
    tz: dt.tzinfo | None = None,
) -> list[Session]:
    if since is None and until is None:
        return list(sessions)
    out: list[Session] = []
    for session in sessions:
        day = _when(session.time_created, tz).date()
        if since is not None and day < since:
            continue
        if until is not None and day > until:
            continue
        out.append(session)
    return out


def _empty_row() -> dict:
    return {
        "sessions": 0,
        "input": 0,
        "output": 0,
        "reasoning": 0,
        "cache_read": 0,
        "cache_write": 0,
        "total_tokens": 0,
        "cost": 0.0,
    }


def _add(row: dict, session: Session) -> None:
    row["sessions"] += 1
    row["input"] += session.input
    row["output"] += session.output
    row["reasoning"] += session.reasoning
    row["cache_read"] += session.cache_read
    row["cache_write"] += session.cache_write
    row["total_tokens"] += session.total_tokens
    row["cost"] += session.cost


def _finish(row: dict) -> dict:
    row["cost"] = round(row["cost"], 4)
    return row


def totals(sessions: list[Session], tz: dt.tzinfo | None = None) -> dict:
    row = _empty_row()
    days: set[dt.date] = set()
    first_ms: int | None = None
    last_ms: int | None = None
    for session in sessions:
        _add(row, session)
        days.add(_when(session.time_created, tz).date())
        if first_ms is None or session.time_created < first_ms:
            first_ms = session.time_created
        if last_ms is None or session.time_created > last_ms:
            last_ms = session.time_created
    _finish(row)
    row["active_days"] = len(days)
    row["first"] = _when(first_ms, tz).isoformat(timespec="seconds") if first_ms is not None else None
    row["last"] = _when(last_ms, tz).isoformat(timespec="seconds") if last_ms is not None else None
    return row


def _group(sessions: list[Session], key_fn) -> dict[str, dict]:
    buckets: dict[str, dict] = {}
    for session in sessions:
        _add(buckets.setdefault(key_fn(session), _empty_row()), session)
    return buckets


def by_day(sessions: list[Session], tz: dt.tzinfo | None = None) -> list[dict]:
    buckets = _group(sessions, lambda s: _when(s.time_created, tz).date().isoformat())
    return [{"date": key, **_finish(value)} for key, value in sorted(buckets.items())]


def by_month(sessions: list[Session], tz: dt.tzinfo | None = None) -> list[dict]:
    buckets = _group(sessions, lambda s: _when(s.time_created, tz).date().isoformat()[:7])
    return [{"month": key, **_finish(value)} for key, value in sorted(buckets.items())]


def by_model(sessions: list[Session]) -> list[dict]:
    buckets: dict[tuple[str, str], dict] = {}
    for session in sessions:
        key = (session.provider, session.model)
        row = buckets.setdefault(key, {**_empty_row(), "provider": key[0], "model": key[1]})
        _add(row, session)
    total_tokens = sum(row["total_tokens"] for row in buckets.values())
    total_cost = sum(row["cost"] for row in buckets.values())
    rows: list[dict] = []
    for row in buckets.values():
        cost = row["cost"]
        row["cost"] = round(cost, 4)
        row["token_share_pct"] = round(row["total_tokens"] / total_tokens * 100, 1) if total_tokens else 0.0
        row["cost_share_pct"] = round(cost / total_cost * 100, 1) if total_cost else 0.0
        row["cost_per_session"] = round(cost / row["sessions"], 4) if row["sessions"] else 0.0
        rows.append(row)
    rows.sort(key=lambda r: (-r["total_tokens"], -r["cost"], r["provider"], r["model"]))
    return rows


def session_rows(sessions: list[Session], tz: dt.tzinfo | None = None) -> list[dict]:
    rows = [
        {
            "id": session.id,
            "title": session.title,
            "agent": session.agent,
            "provider": session.provider,
            "model": session.model,
            "last_activity": _when(session.time_updated or session.time_created, tz).isoformat(
                timespec="seconds"
            ),
            "total_tokens": session.total_tokens,
            "cost": round(session.cost, 4),
        }
        for session in sessions
    ]
    rows.sort(key=lambda r: (-r["total_tokens"], -r["cost"], r["id"]))
    return rows
