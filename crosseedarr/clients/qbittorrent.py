"""Адаптер qBittorrent."""

from __future__ import annotations

import json
import time
from urllib.parse import urlparse

import requests

from ..torrent_client import BaseTorrentClient, TorrentClientError


class QBittorrentError(TorrentClientError):
    pass


def _parse_add_response(body: str) -> tuple[list[str], bool]:
    body = body.strip()
    if body in ("", "Ok."):
        return [], True
    if body.startswith("{"):
        try:
            payload = json.loads(body)
        except ValueError:
            return [], False
        added = [str(x) for x in (payload.get("added_torrent_ids") or [])]
        ok = bool(added) or int(payload.get("success_count") or 0) > 0
        return added, ok
    return [], False


COMPLETE_STATES = {
    "uploading",
    "stalledUP",
    "pausedUP",
    "queuedUP",
    "forcedUP",
    "checkingUP",
}

CHECKING_STATES = {"checkingDL", "checkingUP", "checkingResumeData", "checking", "moving"}


class QBittorrentClient(BaseTorrentClient):
    def __init__(
        self,
        url: str,
        username: str = "",
        password: str = "",
        verify_ssl: bool = True,
        timeout: int = 60,
        **kwargs,
    ):
        self.base = url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.verify = verify_ssl
        self._login(username, password)

    def _login(self, username: str, password: str) -> None:
        resp = self.session.post(
            f"{self.base}/api/v2/auth/login",
            data={"username": username, "password": password},
            timeout=self.timeout,
        )
        if resp.status_code in (401, 403) or resp.text.strip() == "Fails.":
            raise QBittorrentError("невдала авторизація qBittorrent (перевірте логін/пароль)")
        resp.raise_for_status()
        body = resp.text.strip()
        if body and body != "Ok.":
            raise QBittorrentError(f"неочікувана відповідь на логін: {body!r}")

    def torrents(self, **params) -> list[dict]:
        resp = self.session.get(
            f"{self.base}/api/v2/torrents/info", params=params or None, timeout=self.timeout
        )
        resp.raise_for_status()
        return resp.json()

    def torrent(self, torrent_hash: str) -> dict | None:
        rows = self.torrents(hashes=torrent_hash)
        return rows[0] if rows else None

    def trackers(self, torrent_hash: str) -> list[dict]:
        resp = self.session.get(
            f"{self.base}/api/v2/torrents/trackers",
            params={"hash": torrent_hash},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    def files(self, torrent_hash: str) -> list[dict]:
        resp = self.session.get(
            f"{self.base}/api/v2/torrents/files",
            params={"hash": torrent_hash},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    def add(
        self,
        torrent_blob: bytes,
        savepath: str,
        category: str | None = None,
        tags: str | None = None,
        paused: bool = True,
    ) -> list[str]:
        data = {
            "savepath": savepath,
            "paused": "true" if paused else "false",
            "skip_checking": "false",
            "autoTMM": "false",
        }
        if category:
            data["category"] = category
        if tags:
            data["tags"] = tags
        resp = self.session.post(
            f"{self.base}/api/v2/torrents/add",
            files={"torrents": ("torrent.torrent", torrent_blob, "application/x-bittorrent")},
            data=data,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        added, ok = _parse_add_response(resp.text)
        if not ok:
            raise QBittorrentError(f"qBittorrent відхилив додавання: {resp.text.strip()!r}")
        return added

    def wait_for_torrent(self, torrent_hash: str, timeout: int = 30, interval: float = 1.0) -> dict | None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            info = self.torrent(torrent_hash)
            if info is not None:
                return info
            time.sleep(interval)
        return self.torrent(torrent_hash)

    def recheck(self, torrent_hash: str) -> None:
        resp = self.session.post(
            f"{self.base}/api/v2/torrents/recheck",
            data={"hashes": torrent_hash},
            timeout=self.timeout,
        )
        resp.raise_for_status()

    def start(self, torrent_hash: str) -> None:
        resp = self.session.post(
            f"{self.base}/api/v2/torrents/start",
            data={"hashes": torrent_hash},
            timeout=self.timeout,
        )
        resp.raise_for_status()

    def delete(self, torrent_hash: str, delete_files: bool = False) -> None:
        resp = self.session.post(
            f"{self.base}/api/v2/torrents/delete",
            data={"hashes": torrent_hash, "deleteFiles": "true" if delete_files else "false"},
            timeout=self.timeout,
        )
        resp.raise_for_status()

    def is_complete(self, torrent: dict) -> bool:
        state = (torrent or {}).get("state")
        return state in COMPLETE_STATES if isinstance(state, str) else False

    def is_checking(self, torrent: dict) -> bool:
        state = (torrent or {}).get("state")
        return state in CHECKING_STATES if isinstance(state, str) else False

    def is_error(self, torrent: dict) -> bool:
        state = (torrent or {}).get("state")
        return state in ("error", "missingFiles") if isinstance(state, str) else False


QBittorrent = QBittorrentClient


def tracker_host(url: str) -> str:
    if not url or url.startswith("**"):
        return ""
    parsed = urlparse(url if "://" in url else f"//{url}")
    return (parsed.hostname or "").lower()
