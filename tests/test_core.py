import datetime as dt
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dbfixture import make_db, ms, row

from opencode_usage.core import (
    UsageError,
    by_day,
    by_model,
    by_month,
    default_db_path,
    filter_sessions,
    load_sessions,
    parse_date,
    parse_model,
    session_rows,
    totals,
)

UTC = dt.timezone.utc


class LoadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = make_db(Path(self.tmp.name) / "opencode.db")

    def test_load_sessions_parses_model_and_tokens(self):
        sessions = load_sessions(self.db)
        self.assertEqual(len(sessions), 4)
        first = sessions[0]
        self.assertEqual(first.id, "ses_a")
        self.assertEqual(first.provider, "p1")
        self.assertEqual(first.model, "m1")
        self.assertEqual(first.title, "First session")
        self.assertEqual(first.agent, "build")
        self.assertEqual(first.cost, 1.5)
        self.assertEqual(first.input, 1000)
        self.assertEqual(first.output, 200)
        self.assertEqual(first.reasoning, 50)
        self.assertEqual(first.cache_read, 3000)
        self.assertEqual(first.cache_write, 10)
        self.assertEqual(first.total_tokens, 4260)

    def test_malformed_model_falls_back(self):
        sessions = load_sessions(self.db)
        self.assertEqual((sessions[3].provider, sessions[3].model), ("unknown", "weird-format"))

    def test_parse_model_edge_cases(self):
        self.assertEqual(parse_model(None), ("unknown", "unknown"))
        self.assertEqual(parse_model(""), ("unknown", "unknown"))
        self.assertEqual(parse_model('{"id":"x","providerID":"y"}'), ("y", "x"))
        self.assertEqual(parse_model('{"name":"plain"}'), ("unknown", "plain"))
        self.assertEqual(parse_model("not json"), ("unknown", "not json"))

    def test_legacy_session_table_fallback(self):
        legacy = make_db(Path(self.tmp.name) / "legacy.db", table="session")
        sessions = load_sessions(legacy)
        self.assertEqual(len(sessions), 4)

    def test_missing_db_raises(self):
        with self.assertRaises(UsageError) as ctx:
            load_sessions(Path(self.tmp.name) / "nope.db")
        self.assertIn("database not found", str(ctx.exception))

    def test_non_opencode_db_raises(self):
        other = Path(self.tmp.name) / "other.db"
        import sqlite3

        conn = sqlite3.connect(other)
        conn.execute("CREATE TABLE something (id TEXT)")
        conn.close()
        with self.assertRaises(UsageError) as ctx:
            load_sessions(other)
        self.assertIn("no 'session_v2' or 'session' table", str(ctx.exception))

    def test_parse_date(self):
        self.assertEqual(parse_date("2026-12-30"), dt.date(2026, 12, 30))
        with self.assertRaises(UsageError):
            parse_date("2026/12/30")


class DefaultPathTests(unittest.TestCase):
    def test_env_overrides(self):
        with mock.patch.dict(os.environ, {"OPENCODE_USAGE_DB": "/x/y.db"}, clear=True):
            self.assertEqual(default_db_path(), Path("/x/y.db"))
        with mock.patch.dict(os.environ, {"OPENCODE_DB": "/x/z.db"}, clear=True):
            self.assertEqual(default_db_path(), Path("/x/z.db"))

    def test_xdg_and_home_defaults(self):
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": "/data"}, clear=True):
            self.assertEqual(default_db_path(), Path("/data/opencode/opencode.db"))
        with mock.patch.dict(os.environ, {"HOME": "/home/tester"}, clear=True):
            self.assertEqual(default_db_path(), Path("/home/tester/.local/share/opencode/opencode.db"))


class AggregateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = make_db(Path(self.tmp.name) / "opencode.db")
        self.sessions = load_sessions(self.db)

    def test_filter_since_until(self):
        self.assertEqual(len(filter_sessions(self.sessions, tz=UTC)), 4)
        got = filter_sessions(self.sessions, since=dt.date(2026, 10, 6), tz=UTC)
        self.assertEqual([s.id for s in got], ["ses_c", "ses_d"])
        got = filter_sessions(self.sessions, until=dt.date(2026, 10, 5), tz=UTC)
        self.assertEqual([s.id for s in got], ["ses_a", "ses_b"])
        got = filter_sessions(
            self.sessions, since=dt.date(2026, 10, 5), until=dt.date(2026, 10, 5), tz=UTC
        )
        self.assertEqual([s.id for s in got], ["ses_a", "ses_b"])

    def test_totals(self):
        tot = totals(self.sessions, UTC)
        self.assertEqual(tot["sessions"], 4)
        self.assertEqual(tot["active_days"], 3)
        self.assertEqual(tot["total_tokens"], 6865)
        self.assertEqual(tot["cost"], 4.25)
        self.assertEqual(tot["first"], "2026-10-05T10:00:00+00:00")
        self.assertEqual(tot["last"], "2026-11-03T12:00:00+00:00")

    def test_totals_empty(self):
        tot = totals([], UTC)
        self.assertEqual(tot["sessions"], 0)
        self.assertEqual(tot["active_days"], 0)
        self.assertIsNone(tot["first"])
        self.assertIsNone(tot["last"])

    def test_by_day(self):
        rows = by_day(self.sessions, UTC)
        self.assertEqual([r["date"] for r in rows], ["2026-10-05", "2026-10-06", "2026-11-03"])
        self.assertEqual(rows[0]["sessions"], 2)
        self.assertEqual(rows[0]["total_tokens"], 5860)
        self.assertEqual(rows[0]["cost"], 2.0)
        self.assertEqual(rows[1]["sessions"], 1)
        self.assertEqual(rows[2]["total_tokens"], 60)

    def test_by_month(self):
        rows = by_month(self.sessions, UTC)
        self.assertEqual([r["month"] for r in rows], ["2026-10", "2026-11"])
        self.assertEqual(rows[0]["sessions"], 3)
        self.assertEqual(rows[0]["total_tokens"], 6805)
        self.assertEqual(rows[0]["cost"], 4.0)

    def test_by_model_merges_variants(self):
        rows = by_model(self.sessions)
        self.assertEqual(len(rows), 3)
        top = rows[0]
        self.assertEqual((top["provider"], top["model"]), ("p1", "m1"))
        self.assertEqual(top["sessions"], 2)
        self.assertEqual(top["total_tokens"], 5860)
        self.assertEqual(top["cost"], 2.0)
        self.assertEqual(top["cost_per_session"], 1.0)
        self.assertEqual(top["token_share_pct"], 85.4)
        self.assertEqual(rows[1]["provider"], "p2")
        self.assertEqual(rows[2]["model"], "weird-format")

    def test_session_rows_sorted(self):
        rows = session_rows(self.sessions, UTC)
        self.assertEqual([r["id"] for r in rows], ["ses_a", "ses_b", "ses_c", "ses_d"])
        self.assertEqual(rows[0]["last_activity"], "2026-10-05T10:30:00+00:00")


if __name__ == "__main__":
    unittest.main()
