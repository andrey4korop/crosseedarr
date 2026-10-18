"""Адаптер Flood."""

from __future__ import annotations

import requests

from ..torrent_client import BaseTorrentClient, TorrentClientError


class FloodError(TorrentClientError):
    pass


class FloodClient(BaseTorrentClient):
    def __init__(
        self,
        host: str = "localhost",
        port: int = 3000,
        use_ssl: bool = False,
        url_base: str = "",
        username: str = "",
        password: str = "",
        **kwargs,
    ):
        scheme = "https" if use_ssl else "http"
        base = f"{scheme}://{host}:{port}"
        if url_base:
            base = base.rstrip("/") + "/" + url_base.strip("/")
        self.base = base.rstrip("/")
        self.session = requests.Session()
        self.timeout = int(kwargs.get("timeout", 60))
        self._token: str | None = None
        self._login(username, password)

    def _login(self, username: str, password: str) -> None:
        resp = self.session.post(
            f"{self.base}/api/auth/authenticate",
            json={"username": username, "password": password},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        if not data.get("success"):
            raise FloodError("Flood auth failed")
        self._token = data.get("token")
        if self._token:
            self.session.headers["Authorization"] = f"Bearer {self._token}"

    def torrents(self, **params) -> list[dict]:
        try:
            resp = self.session.get(f"{self.base}/api/torrents", timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
        except Exception:
            return []
        out: list[dict] = []
        for t in data:
            status = (t.get("status") or {}).get("state") or ""
            out.append(
                {
                    "hash": t.get("hash") or t.get("infoHash"),
                    "name": t.get("name"),
                    "state": status.lower() if isinstance(status, str) else status,
                    "progress": t.get("percentComplete") / 100.0 if t.get("percentComplete") is not None else 0.0,
                    "size": t.get("sizeBytes"),
                    "save_path": t.get("directory"),
                    "content_path": t.get("directory"),
                    "category": None,
                    "tags": ",".join(t.get("tags") or []),
                    "ratio": t.get("ratio"),
                    "upspeed": t.get("upRate"),
                    "dlspeed": t.get("downRate"),
                    "num_seeds": t.get("seedsConnected"),
                }
            )
        return out

    def torrent(self, torrent_hash: str) -> dict | None:
        for r in self.torrents():
            if (r.get("hash") or "").lower() == torrent_hash.lower():
                return r
        return None

    def trackers(self, torrent_hash: str) -> list[dict]:
        return []

    def files(self, torrent_hash: str) -> list[dict]:
        return []

    def add(
        self,
        torrent_blob: bytes,
        savepath: str,
        category: str | None = None,
        tags: str | None = None,
        paused: bool = True,
    ) -> list[str]:
        files = {"torrents": ("torrent.torrent", torrent_blob, "application/x-bittorrent")}
        data = {"destination": savepath, "start": "false" if paused else "true"}
        try:
            resp = self.session.post(f"{self.base}/api/torrents/add-files", files=files, data=data, timeout=self.timeout)
            resp.raise_for_status()
            return []
        except Exception as e:
            raise FloodError(str(e))

    def recheck(self, torrent_hash: str) -> None:
        try:
            self.session.post(f"{self.base}/api/torrents/recheck", json={"hashes": [torrent_hash]}, timeout=self.timeout)
        except Exception:
            pass

    def start(self, torrent_hash: str) -> None:
        try:
            self.session.post(f"{self.base}/api/torrents/start", json={"hashes": [torrent_hash]}, timeout=self.timeout)
        except Exception:
            pass

    def delete(self, torrent_hash: str, delete_files: bool = False) -> None:
        try:
            self.session.delete(f"{self.base}/api/torrents", json={"hashes": [torrent_hash], "deleteData": delete_files}, timeout=self.timeout)
        except Exception:
            pass

    def is_complete(self, torrent: dict) -> bool:
        state = (torrent or {}).get("state") or ""
        return state in ("complete", "seeding", "finished")

    def is_checking(self, torrent: dict) -> bool:
        state = (torrent or {}).get("state") or ""
        return "check" in state

    def is_error(self, torrent: dict) -> bool:
        state = (torrent or {}).get("state") or ""
        return "error" in state
