"""Адаптер uTorrent (WebUI)."""

from __future__ import annotations

import re

import requests

from ..torrent_client import BaseTorrentClient, TorrentClientError


class UTorrentError(TorrentClientError):
    pass


class UTorrentClient(BaseTorrentClient):
    def __init__(
        self,
        host: str = "localhost",
        port: int = 8080,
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
        self.base = base.rstrip("/") + "/gui"
        self.session = requests.Session()
        self.session.auth = (username, password)
        self.timeout = int(kwargs.get("timeout", 60))
        self._token = self._get_token()

    def _get_token(self) -> str:
        try:
            resp = self.session.get(f"{self.base}/token.html", timeout=self.timeout)
            resp.raise_for_status()
            m = re.search(r"<div[^>]*>([^<]+)</div>", resp.text)
            if m:
                return m.group(1)
        except Exception:
            pass
        return ""

    def _url(self, action: str) -> str:
        token = f"&token={self._token}" if self._token else ""
        return f"{self.base}/?action={action}{token}"

    def torrents(self, **params) -> list[dict]:
        try:
            resp = self.session.get(f"{self.base}/?list=1" + (f"&token={self._token}" if self._token else ""), timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
        except Exception:
            return []
        out: list[dict] = []
        for t in data.get("torrents", []):
            # uTorrent: [hash, status, name, size, progress, downspeed, upspeed, eta, peers, seeds, ratio, label, dl, ul, ...]
            if len(t) < 4:
                continue
            h = t[0]
            status = t[1]
            name = t[2]
            size = t[3]
            progress = t[4] / 1000.0 if len(t) > 4 else 0.0
            dls = t[5] if len(t) > 5 else 0
            ups = t[6] if len(t) > 6 else 0
            out.append(
                {
                    "hash": h,
                    "name": name,
                    "state": str(status),
                    "progress": progress,
                    "size": size,
                    "save_path": "",
                    "content_path": "",
                    "category": None,
                    "tags": "",
                    "ratio": 0.0,
                    "upspeed": ups,
                    "dlspeed": dls,
                    "num_seeds": 0,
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
        files = {"torrent_file": ("torrent.torrent", torrent_blob, "application/x-bittorrent")}
        data = {}
        if paused:
            data["action"] = "add-paused"
        try:
            resp = self.session.post(self._url("add-file"), files=files, data=data, timeout=self.timeout)
            resp.raise_for_status()
            return []
        except Exception as e:
            raise UTorrentError(str(e))

    def recheck(self, torrent_hash: str) -> None:
        try:
            self.session.get(self._url("recheck") + f"&hash={torrent_hash}", timeout=self.timeout)
        except Exception:
            pass

    def start(self, torrent_hash: str) -> None:
        try:
            self.session.get(self._url("start") + f"&hash={torrent_hash}", timeout=self.timeout)
        except Exception:
            pass

    def delete(self, torrent_hash: str, delete_files: bool = False) -> None:
        action = "removedata" if delete_files else "remove"
        try:
            self.session.get(self._url(action) + f"&hash={torrent_hash}", timeout=self.timeout)
        except Exception:
            pass

    def is_complete(self, torrent: dict) -> bool:
        return False

    def is_checking(self, torrent: dict) -> bool:
        return False
