"""Адаптер Aria2 (JSON-RPC)."""

from __future__ import annotations

import base64

import requests

from ..torrent_client import BaseTorrentClient, TorrentClientError


class Aria2Error(TorrentClientError):
    pass


class Aria2Client(BaseTorrentClient):
    def __init__(
        self,
        host: str = "localhost",
        port: int = 6800,
        rpc_path: str = "/jsonrpc",
        use_ssl: bool = False,
        secret_token: str = "",
        **kwargs,
    ):
        scheme = "https" if use_ssl else "http"
        self.base = f"{scheme}://{host}:{port}{rpc_path}"
        self.token = secret_token
        self.session = requests.Session()
        self.timeout = int(kwargs.get("timeout", 60))
        self._id = 0

    def _rpc(self, method: str, params: list | None = None) -> Any:
        self._id += 1
        p: list[Any] = list(params or [])
        if self.token:
            p.insert(0, f"token:{self.token}")
        payload = {"jsonrpc": "2.0", "id": self._id, "method": method, "params": p}
        resp = self.session.post(self.base, json=payload, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        if "error" in data:
            raise Aria2Error(f"Aria2 RPC error: {data['error']}")
        return data.get("result")

    def torrents(self, **params) -> list[dict]:
        try:
            active = self._rpc("aria2.tellActive", [["gid", "bittorrent", "status", "totalLength", "completedLength", "downloadSpeed", "uploadSpeed", "dir", "infoHash"]])
        except Exception:
            active = []
        try:
            waiting = self._rpc("aria2.tellWaiting", [0, 1000, ["gid", "bittorrent", "status", "totalLength", "completedLength", "downloadSpeed", "uploadSpeed", "dir", "infoHash"]])
        except Exception:
            waiting = []
        try:
            stopped = self._rpc("aria2.tellStopped", [0, 1000, ["gid", "bittorrent", "status", "totalLength", "completedLength", "downloadSpeed", "uploadSpeed", "dir", "infoHash"]])
        except Exception:
            stopped = []
        items = list(active or []) + list(waiting or []) + list(stopped or [])
        out: list[dict] = []
        for t in items:
            bt = t.get("bittorrent") or {}
            info = bt.get("info") or {}
            name = info.get("name") or t.get("gid")
            total = int(t.get("totalLength") or 0)
            done = int(t.get("completedLength") or 0)
            progress = done / total if total else 0.0
            state = (t.get("status") or "").lower()
            out.append(
                {
                    "hash": t.get("infoHash") or "",
                    "name": name,
                    "state": state,
                    "progress": progress,
                    "size": total,
                    "save_path": t.get("dir"),
                    "content_path": t.get("dir"),
                    "category": None,
                    "tags": "",
                    "ratio": 0.0,
                    "upspeed": int(t.get("uploadSpeed") or 0),
                    "dlspeed": int(t.get("downloadSpeed") or 0),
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
        # Aria2 doesn't expose trackers list easily via basic tell*; return empty
        return []

    def files(self, torrent_hash: str) -> list[dict]:
        # Not directly available without per-gid tellStatus files; skip detailed for now
        return []

    def add(
        self,
        torrent_blob: bytes,
        savepath: str,
        category: str | None = None,
        tags: str | None = None,
        paused: bool = True,
    ) -> list[str]:
        torrent_b64 = base64.b64encode(torrent_blob).decode("ascii")
        options = {"dir": savepath}
        try:
            gid = self._rpc("aria2.addTorrent", [torrent_b64, [], options])
            if gid:
                return [str(gid)]
        except Exception:
            pass
        return []

    def recheck(self, torrent_hash: str) -> None:
        # Aria2 has no explicit recheck for existing; do nothing
        pass

    def start(self, torrent_hash: str) -> None:
        t = self.torrent(torrent_hash)
        if not t:
            return
        try:
            self._rpc("aria2.unpause", [t.get("hash") or t.get("gid")])
        except Exception:
            pass

    def delete(self, torrent_hash: str, delete_files: bool = False) -> None:
        t = self.torrent(torrent_hash)
        if not t:
            return
        gid = t.get("hash") or t.get("gid")
        try:
            if delete_files:
                self._rpc("aria2.removeDownloadResult", [gid])
            else:
                self._rpc("aria2.remove", [gid])
        except Exception:
            pass

    def is_complete(self, torrent: dict) -> bool:
        state = (torrent or {}).get("state") or ""
        return state == "complete"

    def is_checking(self, torrent: dict) -> bool:
        return False

    def is_error(self, torrent: dict) -> bool:
        state = (torrent or {}).get("state") or ""
        return state == "error"
