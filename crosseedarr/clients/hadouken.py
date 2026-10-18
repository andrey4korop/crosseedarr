"""Адаптер Hadouken (JSON-RPC WebUI API)."""

from __future__ import annotations

import base64
import itertools
import os

import requests

from ..torrent_client import BaseTorrentClient, TorrentClientError


class HadoukenError(TorrentClientError):
    pass


def _parse_state(state: int, is_finished: bool) -> str:
    if state & 2:
        return "checking"
    if is_finished:
        return "seeding"
    if state & 32:
        return "paused"
    if state & 1:
        return "downloading"
    if state & 64:
        return "queued"
    return "unknown"


class HadoukenClient(BaseTorrentClient):
    def __init__(
        self,
        host: str = "localhost",
        port: int = 7070,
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
        self.url = base.rstrip("/") + "/api"
        self.session = requests.Session()
        self.session.auth = (username, password)
        self.timeout = int(kwargs.get("timeout", 60))
        self._ids = itertools.count(1)

    def _rpc(self, method: str, params: list):
        payload = {"jsonrpc": "2.0", "method": method, "params": params, "id": str(next(self._ids))}
        resp = self.session.post(self.url, json=payload, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        if data.get("error") is not None:
            raise HadoukenError(f"Hadouken error: {data['error']}")
        return data.get("result")

    def _list(self) -> list[list]:
        result = self._rpc("webui.list", []) or {}
        return result.get("torrents") or []

    def torrents(self, **params) -> list[dict]:
        out: list[dict] = []
        for row in self._list():
            if not isinstance(row, list) or len(row) < 27:
                continue
            progress = (row[4] or 0) / 1000.0
            save_path = row[26] or ""
            name = row[2] or ""
            out.append(
                {
                    "hash": (row[0] or "").lower(),
                    "name": name,
                    "state": _parse_state(row[1] or 0, progress >= 1.0),
                    "progress": progress,
                    "size": row[3],
                    "save_path": save_path,
                    "content_path": os.path.join(save_path, name) if save_path else name,
                    "category": row[11] or None,
                    "tags": "",
                    "ratio": None,
                    "upspeed": None,
                    "dlspeed": row[9],
                    "num_seeds": None,
                    "message": row[21] or "",
                }
            )
        return out

    def torrent(self, torrent_hash: str) -> dict | None:
        for r in self.torrents():
            if r["hash"] == torrent_hash.lower():
                return r
        return None

    def trackers(self, torrent_hash: str) -> list[dict]:
        try:
            result = self._rpc("webui.getProperties", [torrent_hash.upper()]) or {}
        except HadoukenError:
            return []
        props = result.get("props") or []
        urls: list[str] = []
        for prop in props:
            blob = prop.get("trackers") if isinstance(prop, dict) else None
            if isinstance(blob, str):
                urls.extend(line.strip() for line in blob.split("\r\n") if line.strip())
        return [{"url": u} for u in urls]

    def files(self, torrent_hash: str) -> list[dict]:
        try:
            result = self._rpc("webui.getFiles", [torrent_hash.upper()]) or {}
        except HadoukenError:
            return []
        entries = result.get("files") or []
        # entries = [hash, [[path, size, progressBytes, priority, ...], ...]]
        rows = entries[1] if len(entries) > 1 and isinstance(entries[1], list) else []
        out: list[dict] = []
        for r in rows:
            if not isinstance(r, list) or len(r) < 3:
                continue
            size = r[1] or 0
            out.append(
                {
                    "name": r[0],
                    "size": size,
                    "progress": (r[2] / size) if size else 0.0,
                }
            )
        return out

    def add(
        self,
        torrent_blob: bytes,
        savepath: str,
        category: str | None = None,
        tags: str | None = None,
        paused: bool = True,
    ) -> list[str]:
        options: dict = {}
        if category:
            options["label"] = category
        blob_b64 = base64.b64encode(torrent_blob).decode("ascii")
        torrent_hash = self._rpc("webui.addTorrent", ["file", blob_b64, options])
        if not torrent_hash:
            raise HadoukenError("Hadouken не повернув hash доданого торрента")
        return [str(torrent_hash).lower()]

    def recheck(self, torrent_hash: str) -> None:
        self._rpc("webui.perform", ["recheck", [torrent_hash.upper()]])

    def start(self, torrent_hash: str) -> None:
        self._rpc("webui.perform", ["start", [torrent_hash.upper()]])

    def delete(self, torrent_hash: str, delete_files: bool = False) -> None:
        action = "removedata" if delete_files else "remove"
        self._rpc("webui.perform", [action, [torrent_hash.upper()]])

    def is_complete(self, torrent: dict) -> bool:
        return bool(torrent) and torrent.get("state") == "seeding"

    def is_checking(self, torrent: dict) -> bool:
        return bool(torrent) and torrent.get("state") == "checking"

    def is_error(self, torrent: dict) -> bool:
        return bool(torrent) and bool((torrent.get("message") or "").strip())
