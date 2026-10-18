"""Адаптер Synology Download Station."""

from __future__ import annotations

import requests

from ..torrent_client import BaseTorrentClient, TorrentClientError


class DownloadStationError(TorrentClientError):
    pass


class DownloadStationClient(BaseTorrentClient):
    def __init__(
        self,
        host: str = "localhost",
        port: int = 5000,
        use_ssl: bool = False,
        url_base: str = "",
        username: str = "",
        password: str = "",
        folder: str = "",
        **kwargs,
    ):
        scheme = "https" if use_ssl else "http"
        base = f"{scheme}://{host}:{port}"
        if url_base:
            base = base.rstrip("/") + "/" + url_base.strip("/")
        self.base = base.rstrip("/")
        self.session = requests.Session()
        self.timeout = int(kwargs.get("timeout", 60))
        self._sid = self._login(username, password)

    def _login(self, username: str, password: str) -> str:
        try:
            resp = self.session.get(
                f"{self.base}/webapi/auth.cgi",
                params={"api": "SYNO.API.Auth", "version": 2, "method": "login", "account": username, "passwd": password, "session": "DownloadStation", "format": "cookie"},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            if data.get("success"):
                return data.get("data", {}).get("sid", "")
        except Exception:
            pass
        return ""

    def torrents(self, **params) -> list[dict]:
        try:
            resp = self.session.get(
                f"{self.base}/webapi/DownloadStation/task.cgi",
                params={"api": "SYNO.DownloadStation.Task", "version": 1, "method": "list", "_sid": self._sid},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception:
            return []
        out: list[dict] = []
        for t in data.get("data", {}).get("tasks", []):
            total = t.get("size") or 0
            done = t.get("size_downloaded") or 0
            progress = done / total if total else 0.0
            status = t.get("status") or ""
            out.append(
                {
                    "hash": t.get("id"),
                    "name": t.get("title"),
                    "state": status.lower(),
                    "progress": progress,
                    "size": total,
                    "save_path": t.get("destination"),
                    "content_path": t.get("destination"),
                    "category": None,
                    "tags": "",
                    "ratio": 0.0,
                    "upspeed": t.get("speed_upload") or 0,
                    "dlspeed": t.get("speed_download") or 0,
                    "num_seeds": 0,
                }
            )
        return out

    def torrent(self, torrent_hash: str) -> dict | None:
        for r in self.torrents():
            if (r.get("hash") or "") == torrent_hash:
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
        try:
            files = {"file": ("torrent.torrent", torrent_blob, "application/x-bittorrent")}
            data = {"api": "SYNO.DownloadStation.Task", "version": 1, "method": "create", "_sid": self._sid}
            if savepath:
                data["destination"] = savepath
            resp = self.session.post(f"{self.base}/webapi/DownloadStation/task.cgi", data=data, files=files, timeout=self.timeout)
            resp.raise_for_status()
            return []
        except Exception as e:
            raise DownloadStationError(str(e))

    def recheck(self, torrent_hash: str) -> None:
        pass

    def start(self, torrent_hash: str) -> None:
        try:
            self.session.get(
                f"{self.base}/webapi/DownloadStation/task.cgi",
                params={"api": "SYNO.DownloadStation.Task", "version": 1, "method": "resume", "_sid": self._sid, "id": torrent_hash},
                timeout=self.timeout,
            )
        except Exception:
            pass

    def delete(self, torrent_hash: str, delete_files: bool = False) -> None:
        try:
            self.session.get(
                f"{self.base}/webapi/DownloadStation/task.cgi",
                params={"api": "SYNO.DownloadStation.Task", "version": 1, "method": "delete", "_sid": self._sid, "id": torrent_hash, "force_complete": "true" if delete_files else "false"},
                timeout=self.timeout,
            )
        except Exception:
            pass

    def is_complete(self, torrent: dict) -> bool:
        state = (torrent or {}).get("state") or ""
        return state == "finished" or state == "seeding"

    def is_checking(self, torrent: dict) -> bool:
        return False
