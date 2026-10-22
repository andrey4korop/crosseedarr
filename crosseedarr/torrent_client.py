"""Абстракція торрент-клієнта."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any
from urllib.parse import urlparse


def tracker_host(url: str) -> str:
    """Повертає hostname трекера з URL (для фільтра джерела за трекером)."""
    if not url or url.startswith("**"):
        return ""
    parsed = urlparse(url if "://" in url else f"//{url}")
    return (parsed.hostname or "").lower()


class TorrentClientError(RuntimeError):
    """Базова помилка торрент-клієнта."""


class BaseTorrentClient(ABC):
    @abstractmethod
    def torrents(self, **params) -> list[dict]:
        pass

    @abstractmethod
    def torrent(self, torrent_hash: str) -> dict | None:
        pass

    @abstractmethod
    def trackers(self, torrent_hash: str) -> list[dict]:
        pass

    @abstractmethod
    def files(self, torrent_hash: str) -> list[dict]:
        pass

    @abstractmethod
    def add(
        self,
        torrent_blob: bytes,
        savepath: str,
        category: str | None = None,
        tags: str | None = None,
        paused: bool = True,
    ) -> list[str]:
        pass

    @abstractmethod
    def recheck(self, torrent_hash: str) -> None:
        pass

    @abstractmethod
    def start(self, torrent_hash: str) -> None:
        pass

    @abstractmethod
    def delete(self, torrent_hash: str, delete_files: bool = False) -> None:
        pass

    def wait_for_torrent(self, torrent_hash: str, timeout: int = 30, interval: float = 1.0) -> dict | None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            info = self.torrent(torrent_hash)
            if info is not None:
                return info
            time.sleep(interval)
        return self.torrent(torrent_hash)

    def is_complete(self, torrent: dict) -> bool:
        raise NotImplementedError

    def is_checking(self, torrent: dict) -> bool:
        raise NotImplementedError

    def is_error(self, torrent: dict) -> bool:
        state = (torrent or {}).get("state")
        if isinstance(state, str) and state in ("error", "missingFiles"):
            return True
        return False

    def human_state(self, torrent: dict) -> str | None:
        return (torrent or {}).get("state_human") or (torrent or {}).get("state")

    def force_recheck_on_mismatch(self) -> bool:
        return True
