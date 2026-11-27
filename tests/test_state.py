"""Тести стану: затримка повторного пошуку `no_match` та чищення записів."""

import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from crosseedarr.state import State, ts_ge


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


class StateTest(unittest.TestCase):
    def setUp(self):
        fd, self.db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.remove(self.db)
        self.state = State(self.db)

    def tearDown(self):
        self.state.close()
        if os.path.exists(self.db):
            os.remove(self.db)

    def _set_ts(self, source_hash: str, rule_id: str, ts: str) -> None:
        self.state.conn.execute(
            "UPDATE processed SET ts = ? WHERE source_hash = ? AND rule_id = ?",
            (ts, source_hash, rule_id),
        )
        self.state.conn.commit()

    def test_ts_ge_compares_iso(self):
        now = datetime.now(timezone.utc)
        assert ts_ge(_iso(now), _iso(now - timedelta(days=1))) is True
        assert ts_ge(_iso(now - timedelta(days=2)), _iso(now - timedelta(days=1))) is False
        # невідомий формат вважаємо старим
        assert ts_ge("не дата", _iso(now)) is False
        assert ts_ge(None, _iso(now)) is False

    def test_no_match_is_retried_without_cutoff(self):
        self.state.mark("AAA", "Movie", "no_match", rule_id="r1")
        self.assertFalse(self.state.is_done("AAA", "r1", True))
        self.assertFalse(self.state.is_done("AAA", "r1", True, None))

    def test_no_match_is_skipped_inside_cutoff(self):
        self.state.mark("AAA", "Movie", "no_match", rule_id="r1")
        cutoff = _iso(datetime.now(timezone.utc) - timedelta(days=7))
        self.assertTrue(self.state.is_done("AAA", "r1", True, cutoff))

    def test_no_match_is_retried_after_cutoff(self):
        self.state.mark("AAA", "Movie", "no_match", rule_id="r1")
        self._set_ts("AAA", "r1", _iso(datetime.now(timezone.utc) - timedelta(days=30)))
        cutoff = _iso(datetime.now(timezone.utc) - timedelta(days=7))
        self.assertFalse(self.state.is_done("AAA", "r1", True, cutoff))

    def test_other_statuses_are_done(self):
        for status in ("added", "matched", "error", "skipped"):
            self.state.mark("AAA", "Movie", status, rule_id="r1")
            self.assertTrue(self.state.is_done("AAA", "r1", True))
            self.assertTrue(self.state.is_done("AAA", "r1", False))

    def test_search_error_is_retried_when_enabled(self):
        self.state.mark(
            "AAA", "Movie", "error", rule_id="r1", detail="HTTP 400 для пошуку"
        )
        self.assertFalse(self.state.is_done("AAA", "r1", True, None, True))
        self.assertTrue(self.state.is_done("AAA", "r1", True, None, False))

    def test_other_error_is_done_even_when_retry_enabled(self):
        self.state.mark(
            "AAA", "Movie", "error", rule_id="r1", detail="check failed: stalled"
        )
        self.assertTrue(self.state.is_done("AAA", "r1", True, None, True))

    def test_retry_disabled_marks_no_match_done(self):
        self.state.mark("AAA", "Movie", "no_match", rule_id="r1")
        self.assertTrue(self.state.is_done("AAA", "r1", False))

    def test_is_done_is_per_rule(self):
        self.state.mark("AAA", "Movie", "added", rule_id="r1")
        self.assertTrue(self.state.is_done("AAA", "r1", True))
        self.assertFalse(self.state.is_done("AAA", "r2", True))

    def test_delete_filtered(self):
        self.state.mark("AAA", "A", "no_match", rule_id="r1")
        self.state.mark("BBB", "B", "no_match", rule_id="r1")
        self.state.mark("CCC", "C", "added", rule_id="r1")
        self.state.mark("DDD", "D", "no_match", rule_id="r2")
        self.assertEqual(self.state.delete_filtered(status="no_match", rule_id="r1"), 2)
        self.assertEqual(self.state.counts()["no_match"], 1)
        self.assertEqual(self.state.counts()["added"], 1)
        self.assertEqual(self.state.delete_filtered(status="no_match"), 1)
        self.assertEqual(self.state.counts()["no_match"], 0)

    def test_schema_keeps_rule_scoped_rows(self):
        self.state.mark("AAA", "A", "added", rule_id="r1")
        self.state.mark("AAA", "A", "no_match", rule_id="r2")
        rows = self.state.conn.execute(
            "SELECT rule_id, status FROM processed WHERE source_hash = 'AAA' ORDER BY rule_id"
        ).fetchall()
        self.assertEqual(rows, [("r1", "added"), ("r2", "no_match")])


class StateMigrationTest(unittest.TestCase):
    def test_legacy_table_gets_rule_id(self):
        fd, self.db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.remove(self.db)
        conn = sqlite3.connect(self.db)
        conn.execute(
            "CREATE TABLE processed (source_hash TEXT, source_name TEXT, target_hash TEXT, "
            "target_name TEXT, indexer_id INTEGER, status TEXT, detail TEXT, ts TEXT)"
        )
        conn.execute(
            "INSERT INTO processed VALUES ('AAA','Movie','BBB','Movie',1,'added','', '2024-01-01T00:00:00+00:00')"
        )
        conn.commit()
        conn.close()

        state = State(self.db, legacy_rule=("r1", "Rule 1"))
        row = state.get("AAA", "r1")
        self.assertIsNotNone(row)
        self.assertEqual(row["rule_id"], "r1")
        self.assertEqual(row["rule_name"], "Rule 1")
        self.assertEqual(row["status"], "added")
        state.close()
        if os.path.exists(self.db):
            os.remove(self.db)


if __name__ == "__main__":
    unittest.main()
