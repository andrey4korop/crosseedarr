"""Адаптер RQBit (HTTP JSON)."""

from __future__ import annotations

import requests

from ..torrent_client import BaseTorrentClient, TorrentClientError


class RQBitError(TorrentClientError):
    pass


class RQBitClient(BaseTorrentClient):
    def __init__(
        self,
        host: str = "localhost",
        port: int = 8000,
        use_ssl: bool = False,
        url_base: str = "",
        username: str = "",
        password: str = "",
        api_key: str = "",
        **kwargs,
    ):
        scheme = "https" if use_ssl else "http"
        base = f"{scheme}://{host}:{port}"
        if url_base:
            base = base.rstrip("/") + "/" + url_base.strip("/")
        self.base = base.rstrip("/")
        self.session = requests.Session()
        self.timeout = int(kwargs.get("timeout", 60))
        if api_key:
            self.session.headers["X-API-Key"] = api_key
        if username or password:
            try:
                self.session.post(f"{self.base}/api/login", data={"username": username, "password": password}, timeout=self.timeout)
            except Exception:
                pass

    def torrents(self, **params) -> list[dict]:
        try:
            resp = self.session.get(f"{self.base}/api/torrents", timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
        except Exception:
            return []
        out: list[dict] = []
        for t in data:
            out.append(
                {
                    "hash": t.get("info_hash") or t.get("hash"),
                    "name": t.get("name"),
                    "state": (t.get("state") or "").lower(),
                    "progress": t.get("progress") or 0.0,
                    "size": t.get("total_bytes") or t.get("size"),
                    "save_path": t.get("output_folder") or t.get("save_path"),
                    "content_path": t.get("output_folder") or t.get("save_path"),
                    "category": t.get("category"),
                    "tags": ",".join(t.get("tags") or []),
                    "ratio": t.get("ratio"),
                    "upspeed": t.get("upload_speed"),
                    "dlspeed": t.get("download_speed"),
                    "num_seeds": t.get("peers_connected") or t.get("seeders"),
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
        files = {"torrent": ("torrent.torrent", torrent_blob, "application/x-bittorrent")}
        data = {"savepath": savepath, "paused": "true" if paused else "false"}
        try:
            resp = self.session.post(f"{self.base}/api/torrents/add", files=files, data=data, timeout=self.timeout)
            resp.raise_for_status()
            return []
        except Exception as e:
            raise RQBitError(str(e))

    def recheck(self, torrent_hash: str) -> None:
        try:
            self.session.post(f"{self.base}/api/torrents/recheck", data={"hash": torrent_hash}, timeout=self.timeout)
        except Exception:
            pass

    def start(self, torrent_hash: str) -> None:
        try:
            self.session.post(f"{self.base}/api/torrents/start", data={"hash": torrent_hash}, timeout=self.timeout)
        except Exception:
            pass

    def delete(self, torrent_hash: str, delete_files: bool = False) -> None:
        try:
            self.session.post(f"{self.base}/api/torrents/delete", data={"hash": torrent_hash, "delete_files": "true" if delete_files else "false"}, timeout=self.timeout)
        except Exception:
            pass

    def is_complete(self, torrent: dict) -> bool:
        state = (torrent or {}).get("state") or ""
        return state in ("seeding", "complete", "finished")

    def is_checking(self, torrent: dict) -> bool:
        return "check" in state if (state := (torrent or {}).get("state")) else False

    def is_error(self, torrent: dict) -> bool:
        state = (torrent or {}).get("state") or ""
        return "error" in state
