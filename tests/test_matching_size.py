"""Тести двоетапної перевірки розміру: Prowlarr -> фактичні файли .torrent."""

import unittest
from types import SimpleNamespace
from unittest import mock

from crosseedarr import core
from crosseedarr.torrent import bencode


def torrent_blob(name: str, size: int) -> bytes:
    return bencode({"info": {"name": name, "length": size}})


class FakeProwlarr:
    def __init__(self, blob: bytes | None):
        self.blob = blob
        self.downloads = []

    def download_link_of(self, release):
        return release.get("downloadUrl") or "http://prowlarr/download/1"

    def indexer_of(self, release):
        return release.get("indexerId", 1)

    def download_torrent(self, link, indexer_id):
        self.downloads.append((link, indexer_id))
        return self.blob


def context(size_tolerance=0, probe_tolerance=8 * 1024 * 1024):
    return SimpleNamespace(
        size_tolerance_bytes=size_tolerance,
        size_probe_tolerance_bytes=probe_tolerance,
        ignore_root=True,
        compare_sizes=True,
        dry_run=True,
    )


class TwoStageSizeCheckTest(unittest.TestCase):
    def _run(self, source_size, release_size, blob_size, ctx=None):
        source_files = [("Movie.mkv", source_size)]
        release = {"title": "Movie", "size": release_size}
        prowlarr = FakeProwlarr(torrent_blob("Movie.mkv", blob_size))
        logger = mock.MagicMock()
        result = core.try_release(
            mock.MagicMock(),
            prowlarr,
            mock.MagicMock(),
            ctx or context(),
            {"hash": "AAA", "name": "Movie"},
            release,
            source_files,
            source_size,
            logger,
        )
        return result, prowlarr, logger

    def test_small_metadata_diff_downloads_and_matches_real_files(self):
        result, prowlarr, logger = self._run(
            source_size=5_168_649_308,
            release_size=5_164_698_173,
            blob_size=5_168_649_308,
        )
        self.assertEqual(result, "matched")
        self.assertEqual(len(prowlarr.downloads), 1)
        self.assertTrue(any("розмір із Prowlarr відрізняється" in c.args[0] for c in logger.info.call_args_list))

    def test_large_metadata_diff_is_skipped_without_download(self):
        result, prowlarr, _ = self._run(
            source_size=1_000_000_000,
            release_size=900_000_000,
            blob_size=1_000_000_000,
        )
        self.assertIsNone(result)
        self.assertEqual(prowlarr.downloads, [])

    def test_small_metadata_diff_still_rejects_different_real_files(self):
        result, prowlarr, logger = self._run(
            source_size=100,
            release_size=104,
            blob_size=99,
        )
        self.assertIsNone(result)
        self.assertEqual(len(prowlarr.downloads), 1)
        self.assertTrue(any("файли не збігаються" in c.args[0] for c in logger.info.call_args_list))

    def test_exact_metadata_diff_needs_no_probe_log(self):
        result, prowlarr, logger = self._run(
            source_size=100,
            release_size=100,
            blob_size=100,
        )
        self.assertEqual(result, "matched")
        self.assertEqual(len(prowlarr.downloads), 1)
        self.assertFalse(any("розмір із Prowlarr" in c.args[0] for c in logger.info.call_args_list))


if __name__ == "__main__":
    unittest.main()
