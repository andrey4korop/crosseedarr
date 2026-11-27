"""Тести планувальника автосинхронізації."""

import os
import shutil
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import yaml

from crosseedarr.runner import AutoSync


class FakeRunner:
    def __init__(self, clock):
        self._clock = clock
        self.running = False
        self.starts = []

    def start(self, dry_run=False):
        self.starts.append((self._clock[0], dry_run))
        self.running = True
        return True


class AutoSyncTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.mkdtemp(prefix="autosync-")
        self.config_path = os.path.join(tmp, "config.yaml")
        self.db_path = os.path.join(tmp, "state.db")
        self.now = [1000.0]
        patcher = mock.patch(
            "crosseedarr.runner.time.time", side_effect=lambda: self.now[0]
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        self.write_config()

    def write_config(self, **overrides):
        runtime = {
            "auto_sync": True,
            "auto_sync_interval_hours": 1,
            "dry_run": False,
        }
        runtime.update(overrides)
        cfg = {"state": {"db_path": self.db_path}, "runtime": runtime}
        with open(self.config_path, "w", encoding="utf-8") as fh:
            yaml.safe_dump(cfg, fh, allow_unicode=True)

    def sync(self, runner=None, **kwargs):
        runner = runner or FakeRunner(self.now)
        scheduler = AutoSync(
            self.config_path, runner, mock.MagicMock(), tick=1, **kwargs
        )
        return runner, scheduler

    def test_starts_only_after_interval(self):
        runner, scheduler = self.sync()
        scheduler.refresh()
        self.assertTrue(scheduler.status()["enabled"])
        self.assertEqual(runner.starts, [])

        self.now[0] += 3600
        scheduler.refresh()
        self.assertEqual(runner.starts, [(4600.0, False)])
        self.assertEqual(scheduler.status()["last_run"], 4600.0)

    def test_restart_keeps_countdown_from_last_run(self):
        runner, scheduler = self.sync()
        scheduler.refresh()
        self.now[0] += 3600
        scheduler.refresh()
        self.assertEqual(len(runner.starts), 1)

        # Прогін завершився — відлік починається з моменту завершення.
        runner.running = False
        self.now[0] += 60
        scheduler.refresh()
        next_at = scheduler.status()["next_run"]

        # Новий процес (перезапуск web) має продовжити той самий відлік.
        runner2, scheduler2 = self.sync()
        scheduler2.refresh()
        self.assertEqual(scheduler2.status()["next_run"], next_at)
        self.assertEqual(runner2.starts, [])

        self.now[0] = next_at
        scheduler2.refresh()
        self.assertEqual(len(runner2.starts), 1)

    def test_migrates_last_run_from_state_timestamps(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "CREATE TABLE processed (source_hash TEXT, rule_id TEXT, ts TEXT)"
        )
        old_ts = datetime.fromtimestamp(self.now[0], timezone.utc) - timedelta(days=3)
        conn.execute(
            "INSERT INTO processed VALUES ('AAA', 'r1', ?)",
            (old_ts.isoformat(timespec="seconds"),),
        )
        conn.commit()
        conn.close()

        runner, scheduler = self.sync()
        scheduler.refresh()
        # Після оновлення зі старої версії прогін має стартувати одразу,
        # а не чекати ще повний інтервал від часу запуску процесу.
        self.assertEqual(len(runner.starts), 1)
        self.assertEqual(runner.starts[0][0], self.now[0])

    def test_disabled_config_does_not_start(self):
        self.write_config(auto_sync=False)
        runner, scheduler = self.sync()
        scheduler.refresh()
        self.now[0] += 10 * 3600
        scheduler.refresh()
        self.assertFalse(scheduler.status()["enabled"])
        self.assertEqual(runner.starts, [])

    def test_error_is_exposed_and_cleared(self):
        with open(self.config_path, "w", encoding="utf-8") as fh:
            fh.write("runtime: [\n")
        _, scheduler = self.sync()
        with self.assertRaises(Exception):
            scheduler.refresh()
        self.assertIsNotNone(scheduler.status()["error"])

        self.write_config()
        scheduler.refresh()
        self.assertIsNone(scheduler.status()["error"])


if __name__ == "__main__":
    unittest.main()
