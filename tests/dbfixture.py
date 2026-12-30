import datetime as dt
import json
import sqlite3

COLUMNS = (
    "id",
    "title",
    "agent",
    "model",
    "directory",
    "cost",
    "tokens_input",
    "tokens_output",
    "tokens_reasoning",
    "tokens_cache_read",
    "tokens_cache_write",
    "time_created",
    "time_updated",
)


def ms(*args) -> int:
    return int(dt.datetime(*args, tzinfo=dt.timezone.utc).timestamp() * 1000)


def model(provider: str, model_id: str, variant: str | None = None) -> str:
    payload = {"id": model_id, "providerID": provider}
    if variant:
        payload["variant"] = variant
    return json.dumps(payload)


def row(
    sid: str,
    title: str,
    agent: str,
    model_json: str | None,
    cost: float,
    tokens_input: int,
    tokens_output: int,
    tokens_reasoning: int,
    tokens_cache_read: int,
    tokens_cache_write: int,
    created_ms: int,
    updated_ms: int | None = None,
    directory: str = "/tmp/project",
):
    return (
        sid,
        title,
        agent,
        model_json,
        directory,
        cost,
        tokens_input,
        tokens_output,
        tokens_reasoning,
        tokens_cache_read,
        tokens_cache_write,
        created_ms,
        created_ms if updated_ms is None else updated_ms,
    )


def sample_rows():
    return [
        row(
            "ses_a", "First session", "build", model("p1", "m1", "high"), 1.5,
            1000, 200, 50, 3000, 10, ms(2026, 10, 5, 10, 0), ms(2026, 10, 5, 10, 30),
        ),
        row(
            "ses_b", "Second session", "fixer", model("p1", "m1", "low"), 0.5,
            500, 100, 0, 1000, 0, ms(2026, 10, 5, 23, 30), ms(2026, 10, 5, 23, 45),
        ),
        row(
            "ses_c", "Third session", "explorer", model("p2", "m2"), 2.0,
            200, 300, 40, 400, 5, ms(2026, 10, 6, 1, 0),
        ),
        row(
            "ses_d", "Weird model", "oracle", "weird-format", 0.25,
            10, 20, 0, 30, 0, ms(2026, 11, 3, 12, 0),
        ),
    ]


def make_db(path, rows=None, table: str = "session_v2"):
    conn = sqlite3.connect(str(path))
    conn.execute(
        f"""CREATE TABLE {table} (
            id TEXT PRIMARY KEY,
            title TEXT,
            agent TEXT,
            model TEXT,
            directory TEXT,
            cost REAL DEFAULT 0 NOT NULL,
            tokens_input INTEGER DEFAULT 0 NOT NULL,
            tokens_output INTEGER DEFAULT 0 NOT NULL,
            tokens_reasoning INTEGER DEFAULT 0 NOT NULL,
            tokens_cache_read INTEGER DEFAULT 0 NOT NULL,
            tokens_cache_write INTEGER DEFAULT 0 NOT NULL,
            time_created INTEGER NOT NULL,
            time_updated INTEGER NOT NULL
        )"""
    )
    conn.executemany(
        f"INSERT INTO {table} ({', '.join(COLUMNS)}) VALUES ({', '.join('?' * len(COLUMNS))})",
        sample_rows() if rows is None else rows,
    )
    conn.commit()
    conn.close()
    return path
