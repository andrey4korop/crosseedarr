"""Адаптер Transmission (JSON-RPC)."""

from __future__ import annotations

import base64
from typing import Any

import requests

from ..torrent_client import BaseTorrentClient, TorrentClientError


class TransmissionError(TorrentClientError):
    pass


class TransmissionClient(BaseTorrentClient):
    def __init__(
        self,
        host: str = "localhost",
        port: int = 9091,
        url_base: str = "/transmission",
        use_ssl: bool = False,
        username: str = "",
        password: str = "",
        **kwargs,
    ):
        if url_base.endswith("/"):
            url_base = url_base[:-1]
        if not url_base:
            url_base = "/transmission"
        scheme = "https" if use_ssl else "http"
        self.base = f"{scheme}://{host}:{port}{url_base}/rpc"
        self.session = requests.Session()
        if username or password:
            self.session.auth = (username, password)
        self._session_id: str | None = None
        self.timeout = int(kwargs.get("timeout", 60))

    def _rpc(self, method: str, arguments: dict | None = None) -> dict:
        payload = {"method": method}
        if arguments is not None:
            payload["arguments"] = arguments
        headers = {"Content-Type": "application/json"}
        if self._session_id:
            headers["X-Transmission-Session-Id"] = self._session_id
        resp = self.session.post(self.base, json=payload, headers=headers, timeout=self.timeout)
        if resp.status_code == 409:
            self._session_id = resp.headers.get("X-Transmission-Session-Id")
            headers["X-Transmission-Session-Id"] = self._session_id
            resp = self.session.post(self.base, json=payload, headers=headers, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        if data.get("result") != "success":
            raise TransmissionError(f"Transmission RPC error: {data}")
        return data.get("arguments", {})

    def torrents(self, **params) -> list[dict]:
        fields = [
            "id",
            "hashString",
            "name",
            "status",
            "percentDone",
            "totalSize",
            "downloadDir",
            "labels",
            "uploadRatio",
            "rateUpload",
            "rateDownload",
            "peersConnected",
            "eta",
            "addedDate",
        ]
        args = {"fields": fields}
        if params:
            pass
        res = self._rpc("torrent-get", args)
        out: list[dict] = []
        for t in res.get("torrents", []):
            state = _transmission_state(t.get("status"))
            out.append(
                {
                    "hash": t.get("hashString"),
                    "name": t.get("name"),
                    "state": state,
                    "progress": t.get("percentDone"),
                    "size": t.get("totalSize"),
                    "save_path": t.get("downloadDir"),
                    "content_path": t.get("downloadDir"),
                    "category": None,
                    "tags": ",".join(t.get("labels") or []),
                    "ratio": t.get("uploadRatio"),
                    "upspeed": t.get("rateUpload"),
                    "dlspeed": t.get("rateDownload"),
                    "num_seeds": t.get("peersConnected"),
                }
            )
        return out

    def torrent(self, torrent_hash: str) -> dict | None:
        rows = self.torrents()
        for r in rows:
            if r["hash"].lower() == torrent_hash.lower():
                return r
        return None

    def trackers(self, torrent_hash: str) -> list[dict]:
        args = {"ids": self._get_ids_by_hash(torrent_hash), "fields": ["trackerStats"]}
        res = self._rpc("torrent-get", args)
        out: list[dict] = []
        for t in res.get("torrents", []):
            for tr in t.get("trackerStats", []):
                out.append({"url": tr.get("host") or tr.get("announce") or ""})
        return out

    def _get_ids_by_hash(self, torrent_hash: str) -> list[int]:
        res = self._rpc("torrent-get", {"fields": ["id", "hashString"]})
        for t in res.get("torrents", []):
            if t.get("hashString", "").lower() == torrent_hash.lower():
                return [t["id"]]
        return []

    def files(self, torrent_hash: str) -> list[dict]:
        args = {"ids": self._get_ids_by_hash(torrent_hash), "fields": ["files"]}
        res = self._rpc("torrent-get", args)
        out: list[dict] = []
        for t in res.get("torrents", []):
            for f in t.get("files", []):
                out.append({"name": f.get("name"), "size": f.get("length"), "progress": f.get("bytesCompleted") / f.get("length") if f.get("length") else 0})
        return out

    def add(
        self,
        torrent_blob: bytes,
        savepath: str,
        category: str | None = None,
        tags: str | None = None,
        paused: bool = True,
    ) -> list[str]:
        metainfo = base64.b64encode(torrent_blob).decode("ascii")
        args: dict[str, Any] = {
            "metainfo": metainfo,
            "paused": paused,
            "download-dir": savepath,
        }
        if tags:
            args["labels"] = [t.strip() for t in tags.split(",") if t.strip()]
        res = self._rpc("torrent-add", args)
        tr = res.get("torrent-added") or res.get("torrent-duplicate")
        if not tr:
            return []
        return [tr.get("hashString")] if tr.get("hashString") else []

    def recheck(self, torrent_hash: str) -> None:
        ids = self._get_ids_by_hash(torrent_hash)
        if not ids:
            return
        self._rpc("torrent-verify", {"ids": ids})

    def start(self, torrent_hash: str) -> None:
        ids = self._get_ids_by_hash(torrent_hash)
        if not ids:
            return
        self._rpc("torrent-start", {"ids": ids})

    def delete(self, torrent_hash: str, delete_files: bool = False) -> None:
        ids = self._get_ids_by_hash(torrent_hash)
        if not ids:
            return
        self._rpc("torrent-remove", {"ids": ids, "delete-local-data": delete_files})

    def is_complete(self, torrent: dict) -> bool:
        state = torrent.get("state") if torrent else None
        return state in ("seeding", "seeded", "stoppedUP", "pausedUP")

    def is_checking(self, torrent: dict) -> bool:
        state = torrent.get("state") if torrent else None
        return state in ("checking", "checkwait")

    def is_error(self, torrent: dict) -> bool:
        return False


def _transmission_state(status: int | None) -> str:
    if status is None:
        return ""
    return {0: "stopped", 1: "checkwait", 2: "checking", 3: "downloading", 4: "downloadwait", 5: "seeding", 6: "seedwait"}.get(status, str(status))
