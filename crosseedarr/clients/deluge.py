"""Адаптер Deluge (Web UI JSON-RPC)."""

from __future__ import annotations

import base64
import itertools

import requests

from ..torrent_client import BaseTorrentClient, TorrentClientError


class DelugeError(TorrentClientError):
    pass


_STATUS_KEYS = [
    "name", "state", "progress", "total_size", "download_payload_rate",
    "upload_payload_rate", "ratio", "save_path", "label", "is_finished",
    "num_seeds", "total_seeds", "content_path", "message",
]


class DelugeClient(BaseTorrentClient):
    def __init__(
        self,
        host: str = "localhost",
        port: int = 8112,
        url_base: str = "",
        use_ssl: bool = False,
        username: str = "",
        password: str = "",
        **kwargs,
    ):
        scheme = "https" if use_ssl else "http"
        base = (url_base or "").strip("/")
        prefix = f"/{base}" if base else ""
        self.url = f"{scheme}://{host}:{port}{prefix}/json"
        self.password = password or ""
        self.timeout = int(kwargs.get("timeout", 15))
        self.session = requests.Session()
        self._ids = itertools.count(1)
        self._login()

    def _rpc(self, method: str, params: list, reauth: bool = True):
        payload = {"jsonrpc": "2.0", "method": method, "params": params, "id": next(self._ids)}
        resp = self.session.post(self.url, json=payload, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        error = data.get("error")
        if error:
            code = error.get("code") if isinstance(error, dict) else None
            if reauth and code in (1, 2):
                self._login()
                return self._rpc(method, params, reauth=False)
            raise DelugeError(f"Deluge error: {error}")
        return data.get("result")

    def _login(self) -> None:
        self.session = requests.Session()
        if not self._rpc("auth.login", [self.password], reauth=False):
            raise DelugeError("невдала авторизація Deluge (перевірте пароль)")
        try:
            self._rpc("web.disconnect", [], reauth=False)
        except DelugeError:
            pass
        self._connect()

    def _connect(self) -> None:
        if self._rpc("web.connected", [], reauth=False):
            return
        hosts = self._rpc("web.get_hosts", [], reauth=False) or []
        host_id = None
        for h in hosts:
            if isinstance(h, (list, tuple)) and len(h) >= 2 and h[1] == "127.0.0.1":
                host_id = h[0]
                break
        if host_id is None and hosts:
            first = hosts[0]
            host_id = first[0] if isinstance(first, (list, tuple)) and first else None
        if host_id is not None:
            self._rpc("web.connect", [host_id], reauth=False)

    def torrents(self, **params) -> list[dict]:
        result = self._rpc("core.get_torrents_status", [{}, _STATUS_KEYS]) or {}
        out: list[dict] = []
        for h, t in result.items():
            if not isinstance(t, dict):
                continue
            raw_progress = t.get("progress") or 0.0
            try:
                progress = float(raw_progress) / 100.0
            except (TypeError, ValueError):
                progress = 0.0
            out.append(
                {
                    "hash": (h or "").lower(),
                    "name": t.get("name"),
                    "state": t.get("state"),
                    "progress": progress,
                    "size": t.get("total_size"),
                    "save_path": t.get("save_path"),
                    "content_path": t.get("content_path") or t.get("save_path"),
                    "category": t.get("label") or None,
                    "tags": "",
                    "ratio": t.get("ratio"),
                    "upspeed": t.get("upload_payload_rate"),
                    "dlspeed": t.get("download_payload_rate"),
                    "num_seeds": t.get("num_seeds"),
                    "is_finished": t.get("is_finished"),
                    "message": t.get("message"),
                }
            )
        return out

    def torrent(self, torrent_hash: str) -> dict | None:
        for r in self.torrents():
            if r["hash"] == torrent_hash.lower():
                return r
        return None

    def trackers(self, torrent_hash: str) -> list[dict]:
        status = self._rpc("core.get_torrent_status", [torrent_hash.lower(), ["trackers"]]) or {}
        return [{"url": t.get("url", "")} for t in (status.get("trackers") or []) if t.get("url")]

    def files(self, torrent_hash: str) -> list[dict]:
        status = self._rpc("core.get_torrent_status", [torrent_hash.lower(), ["files"]]) or {}
        out: list[dict] = []
        for f in status.get("files") or []:
            raw = f.get("progress") or 0.0
            try:
                progress = float(raw) / 100.0
            except (TypeError, ValueError):
                progress = 0.0
            out.append({"name": f.get("path"), "size": f.get("size"), "progress": progress})
        return out

    def add(
        self,
        torrent_blob: bytes,
        savepath: str,
        category: str | None = None,
        tags: str | None = None,
        paused: bool = True,
    ) -> list[str]:
        options: dict = {"add_paused": paused, "remove_at_ratio": False}
        if savepath:
            options["download_location"] = savepath
        blob_b64 = base64.b64encode(torrent_blob).decode("ascii")
        torrent_hash = self._rpc("core.add_torrent_file", ["torrent.torrent", blob_b64, options])
        if not torrent_hash:
            raise DelugeError("Deluge не повернув hash доданого торрента")
        torrent_hash = str(torrent_hash).lower()
        if category:
            try:
                self._rpc("label.set_torrent", [torrent_hash, category])
            except DelugeError:
                pass
        return [torrent_hash]

    def recheck(self, torrent_hash: str) -> None:
        self._rpc("core.force_recheck", [[torrent_hash.lower()]])

    def start(self, torrent_hash: str) -> None:
        self._rpc("core.resume_torrent", [[torrent_hash.lower()]])

    def delete(self, torrent_hash: str, delete_files: bool = False) -> None:
        self._rpc("core.remove_torrent", [torrent_hash.lower(), bool(delete_files)])

    def is_complete(self, torrent: dict) -> bool:
        if not torrent:
            return False
        if torrent.get("state") == "Seeding":
            return True
        return bool(torrent.get("is_finished")) and torrent.get("state") != "Checking"

    def is_checking(self, torrent: dict) -> bool:
        return bool(torrent) and torrent.get("state") == "Checking"

    def is_error(self, torrent: dict) -> bool:
        return bool(torrent) and torrent.get("state") == "Error"
