"""Тести політики повторного пошуку в `core.run_sync`."""

import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from crosseedarr import core
from crosseedarr.state import State


class FakeClient:
    """Мінімальний торрент-клієнт: один повний торрент на трекері A."""

    def __init__(self, torrents=None):
        self._torrents = torrents or [
            {"hash": "AAA", "name": "Movie", "tags": "", "category": ""}
        ]
        self.added = []

    def torrents(self, **params):
        return list(self._torrents)

    def torrent(self, torrent_hash):
        for t in self._torrents:
            if t["hash"] == torrent_hash:
                return t
        return None

    def trackers(self, torrent_hash):
        return [{"url": "https://tracker-a.org/announce"}]

    def files(self, torrent_hash):
        return [{"name": "Movie.mkv", "size": 100}]

    def is_complete(self, torrent):
        return True

    def add(self, *args, **kwargs):
        self.added.append(args)
        return []


class FakeProwlarr:
    def __init__(self, releases=None):
        self.queries = []
        self._releases = releases or []

    def search(self, query, indexer_ids=None, categories=None, limit=100):
        self.queries.append(query)
        return list(self._releases)


def _cfg(db_path: str, **state_overrides) -> dict:
    state = {"db_path": db_path, "retry_no_match": True}
    state.update(state_overrides)
    return {
        "prowlarr": {"url": "http://prowlarr", "api_key": "k", "request_delay": 0},
        "matching": {"ignore_root_folder": True},
        "runtime": {},
        "state": state,
        "rules": [
            {
                "id": "r1",
                "name": "A → B",
                "enabled": True,
                "source_tracker_host": "tracker-a",
                "target_indexer_ids": [1],
            }
        ],
    }


class RunSyncRetryPolicyTest(unittest.TestCase):
    def setUp(self):
        fd, self.db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.remove(self.db)
        self.client = FakeClient()
        self.prowlarr = FakeProwlarr()

    def tearDown(self):
        if os.path.exists(self.db):
            os.remove(self.db)

    def _run(self, cfg):
        with mock.patch.object(core, "build_clients", return_value=(self.client, self.prowlarr)):
            return core.run_sync(cfg, dry_run=False, logger=mock.MagicMock())

    def _mark_no_match(self, age_days: int) -> None:
        state = State(self.db)
        state.mark("AAA", "Movie", "no_match", rule_id="r1", rule_name="A → B")
        ts = (datetime.now(timezone.utc) - timedelta(days=age_days)).isoformat(timespec="seconds")
        state.conn.execute(
            "UPDATE processed SET ts = ? WHERE source_hash = 'AAA' AND rule_id = 'r1'", (ts,)
        )
        state.conn.commit()
        state.close()

    def test_recent_no_match_is_skipped(self):
        self._mark_no_match(age_days=1)
        stats = self._run(_cfg(self.db, no_match_retry_days=7))
        self.assertEqual(self.prowlarr.queries, [])
        self.assertEqual(stats["skipped"], 1)
        self.assertEqual(stats["no_match"], 0)

    def test_old_no_match_is_searched_again(self):
        self._mark_no_match(age_days=30)
        stats = self._run(_cfg(self.db, no_match_retry_days=7))
        self.assertEqual(len(self.prowlarr.queries), 1)
        self.assertEqual(stats["no_match"], 1)

    def test_without_delay_everything_is_searched(self):
        self._mark_no_match(age_days=1)
        stats = self._run(_cfg(self.db, no_match_retry_days=0))
        self.assertEqual(len(self.prowlarr.queries), 1)
        self.assertEqual(stats["no_match"], 1)

    def test_retry_disabled_skips_no_match(self):
        self._mark_no_match(age_days=1)
        stats = self._run(_cfg(self.db, retry_no_match=False))
        self.assertEqual(self.prowlarr.queries, [])
        self.assertEqual(stats["skipped"], 1)

    def _mark_error(self, detail: str) -> None:
        state = State(self.db)
        state.mark(
            "AAA", "Movie", "error", rule_id="r1", rule_name="A → B", detail=detail
        )
        state.close()

    def test_search_error_is_retried_on_next_run(self):
        self._mark_error("HTTP 400 для пошуку")
        stats = self._run(_cfg(self.db, retry_search_errors=True))
        self.assertEqual(len(self.prowlarr.queries), 1)
        self.assertEqual(stats["no_match"], 1)

    def test_search_error_can_be_kept_done(self):
        self._mark_error("HTTP 400 для пошуку")
        stats = self._run(_cfg(self.db, retry_search_errors=False))
        self.assertEqual(self.prowlarr.queries, [])
        self.assertEqual(stats["skipped"], 1)

    def test_non_search_error_is_not_retried(self):
        self._mark_error("check failed: stalled")
        stats = self._run(_cfg(self.db, retry_search_errors=True))
        self.assertEqual(self.prowlarr.queries, [])
        self.assertEqual(stats["skipped"], 1)

    def test_added_source_is_not_searched(self):
        state = State(self.db)
        state.mark("AAA", "Movie", "added", rule_id="r1", rule_name="A → B")
        state.close()
        stats = self._run(_cfg(self.db, no_match_retry_days=7))
        self.assertEqual(self.prowlarr.queries, [])
        self.assertEqual(stats["skipped"], 1)


if __name__ == "__main__":
    unittest.main()
