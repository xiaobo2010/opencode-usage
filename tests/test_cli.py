import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from dbfixture import make_db

from opencode_usage.cli import main


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = main(argv)
    return rc, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = str(make_db(Path(self.tmp.name) / "opencode.db"))

    def test_default_command_daily_json(self):
        rc, out, err = run_cli(["--db", self.db, "--json"])
        self.assertEqual(rc, 0, err)
        data = json.loads(out)
        self.assertEqual(data["command"], "daily")
        self.assertEqual(len(data["rows"]), 3)
        self.assertEqual(data["totals"]["sessions"], 4)
        self.assertEqual(data["totals"]["total_tokens"], 6865)

    def test_options_after_subcommand(self):
        rc, out, err = run_cli(["daily", "--db", self.db, "--json"])
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(out)["command"], "daily")

    def test_daily_table_output(self):
        rc, out, err = run_cli(["--db", self.db, "daily"])
        self.assertEqual(rc, 0, err)
        self.assertIn("Date", out)
        self.assertIn("2026-10-05", out)
        self.assertIn("Total", out)
        self.assertIn("$4.25", out)
        self.assertNotIn("\x1b[", out)

    def test_monthly_json(self):
        rc, out, err = run_cli(["--db", self.db, "monthly", "--json"])
        self.assertEqual(rc, 0, err)
        data = json.loads(out)
        self.assertEqual(data["command"], "monthly")
        self.assertEqual([r["month"] for r in data["rows"]], ["2026-10", "2026-11"])

    def test_models_json(self):
        rc, out, err = run_cli(["--db", self.db, "models", "--json"])
        self.assertEqual(rc, 0, err)
        data = json.loads(out)
        self.assertEqual(data["rows"][0]["provider"], "p1")
        self.assertEqual(data["rows"][0]["sessions"], 2)

    def test_session_limit(self):
        rc, out, err = run_cli(["--db", self.db, "session", "--limit", "2", "--json"])
        self.assertEqual(rc, 0, err)
        data = json.loads(out)
        self.assertEqual(data["total_sessions"], 4)
        self.assertEqual(len(data["rows"]), 2)

    def test_session_table_notes_truncation(self):
        rc, out, err = run_cli(["--db", self.db, "session", "--limit", "2"])
        self.assertEqual(rc, 0, err)
        self.assertIn("Showing 2 of 4 sessions", out)

    def test_summary_table(self):
        rc, out, err = run_cli(["--db", self.db, "summary"])
        self.assertEqual(rc, 0, err)
        self.assertIn("Period", out)
        self.assertIn("2026-10-05 → 2026-11-03 (29 days, 3 active)", out)
        self.assertIn("Estimated cost", out)
        self.assertIn("Top models by tokens", out)

    def test_since_filter(self):
        rc, out, err = run_cli(["--db", self.db, "--since", "2026-10-06", "--utc", "monthly", "--json"])
        self.assertEqual(rc, 0, err)
        data = json.loads(out)
        self.assertEqual(data["totals"]["sessions"], 2)
        self.assertEqual(data["since"], "2026-10-06")

    def test_no_sessions_message(self):
        rc, out, err = run_cli(["--db", self.db, "daily", "--since", "2026-12-01"])
        self.assertEqual(rc, 0, err)
        self.assertEqual(out.strip(), "No sessions found.")

    def test_missing_db_exit_code(self):
        rc, out, err = run_cli(["--db", str(Path(self.tmp.name) / "nope.db"), "daily"])
        self.assertEqual(rc, 1)
        self.assertIn("database not found", err)

    def test_invalid_date_exit_code(self):
        rc, out, err = run_cli(["--db", self.db, "--since", "2026/01/01"])
        self.assertEqual(rc, 1)
        self.assertIn("invalid date", err)

    def test_since_after_until(self):
        rc, out, err = run_cli(["--db", self.db, "--since", "2026-11-01", "--until", "2026-10-01"])
        self.assertEqual(rc, 1)
        self.assertIn("--since is after --until", err)

    def test_version(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as ctx:
            main(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn("opencode-usage 0.1.0", out.getvalue())


if __name__ == "__main__":
    unittest.main()
