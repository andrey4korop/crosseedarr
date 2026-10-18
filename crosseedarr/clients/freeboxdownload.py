"""Адаптер Freebox Download (Freebox OS HTTP API + HMAC-SHA1)."""

from __future__ import annotations

import base64
import hashlib
import hmac

import requests

from ..torrent_client import BaseTorrentClient, TorrentClientError


class FreeboxDownloadError(TorrentClientError):
    pass


_COMPLETE_STATES = {"done", "seeding"}
_CHECKING_STATES = {"checking", "repairing"}


class FreeboxDownloadClient(BaseTorrentClient):
    def __init__(
        self,
        host: str = "mafreebox.freebox.fr",
        port: int = 443,
        use_ssl: bool = True,
        api_url: str = "/api/v1",
        url_base: str = "",
        app_id: str = "",
        app_token: str = "",
        verify_ssl: bool = True,
        **kwargs,
    ):
        scheme = "https" if use_ssl else "http"
        prefix = (api_url or url_base or "/api/v1").strip("/")
        self.base = f"{scheme}://{host}:{port}/{prefix}"
        self.app_id = app_id
        self.app_token = app_token
        self.verify_ssl = verify_ssl
        self.timeout = int(kwargs.get("timeout", 60))
        self.session = requests.Session()
        self._token: str | None = None
        self._login()

    def _login(self) -> None:
        self._token = None
        info = self._request("GET", "/login", auth=True) or {}
        challenge = info.get("challenge") or ""
        password = hmac.new(
            self.app_token.encode("utf-8"),
            challenge.encode("utf-8"),
            hashlib.sha1,
        ).hexdigest()
        result = self._request(
            "POST",
            "/login/session",
            json={"app_id": self.app_id, "password": password},
            auth=True,
        ) or {}
        self._token = result.get("session_token")
        if not self._token:
            raise FreeboxDownloadError("Freebox: не отримано session_token (перевірте app_id/app_token)")

    def _request(self, method: str, path: str, *, auth: bool = False, retry: bool = True, **kwargs):
        headers = kwargs.pop("headers", {})
        if self._token and not auth:
            headers["X-Fbx-App-Auth"] = self._token
        resp = self.session.request(
            method,
            self.base + path,
            headers=headers,
            timeout=self.timeout,
            verify=self.verify_ssl,
            **kwargs,
        )
        if resp.status_code in (401, 403) and retry and not auth:
            self._login()
            return self._request(method, path, auth=auth, retry=False, headers=headers, **kwargs)
        resp.raise_for_status()
        payload = resp.json()
        if not payload.get("success", False):
            code = payload.get("error_code")
            if code in ("auth_required", "invalid_token", "pending_token") and retry and not auth:
                self._login()
                return self._request(method, path, auth=auth, retry=False, headers=headers, **kwargs)
            raise FreeboxDownloadError(
                f"Freebox error: {code or payload.get('msg') or 'unknown'}"
            )
        return payload.get("result")

    @staticmethod
    def _decode_dir(value: str | None) -> str:
        if not value:
            return ""
        try:
            return base64.b64decode(value).decode("utf-8", "replace")
        except Exception:
            return ""

    def torrents(self, **params) -> list[dict]:
        tasks = self._request("GET", "/downloads/") or []
        out: list[dict] = []
        for t in tasks:
            if not isinstance(t, dict) or t.get("type") != "bt":
                continue
            save_path = self._decode_dir(t.get("download_dir"))
            name = t.get("name") or ""
            rx_bytes = t.get("rx_bytes") or 0
            tx_bytes = t.get("tx_bytes") or 0
            out.append(
                {
                    "hash": (t.get("info_hash") or "").lower(),
                    "name": name,
                    "state": t.get("status") or "",
                    "progress": (t.get("rx_pct") or 0) / 10000.0,
                    "size": t.get("size"),
                    "save_path": save_path,
                    "content_path": f"{save_path}/{name}" if save_path else name,
                    "category": None,
                    "tags": "",
                    "ratio": (tx_bytes / rx_bytes) if rx_bytes else 0.0,
                    "upspeed": t.get("tx_rate"),
                    "dlspeed": t.get("rx_rate"),
                    "num_seeds": 0,
                    "message": t.get("error") or "",
                }
            )
        return out

    def torrent(self, torrent_hash: str) -> dict | None:
        for r in self.torrents():
            if r["hash"] == torrent_hash.lower():
                return r
        return None

    def trackers(self, torrent_hash: str) -> list[dict]:
        return []

    def files(self, torrent_hash: str) -> list[dict]:
        return []

    def _find_id(self, torrent_hash: str) -> int | None:
        tasks = self._request("GET", "/downloads/") or []
        for t in tasks:
            if isinstance(t, dict) and (t.get("info_hash") or "").lower() == torrent_hash.lower():
                return t.get("id")
        return None

    def add(
        self,
        torrent_blob: bytes,
        savepath: str,
        category: str | None = None,
        tags: str | None = None,
        paused: bool = True,
    ) -> list[str]:
        data: dict = {}
        if savepath:
            data["download_dir"] = base64.b64encode(savepath.encode("utf-8")).decode("ascii")
        files = {"download_file": ("torrent.torrent", torrent_blob, "application/x-bittorrent")}
        result = self._request("POST", "/downloads/add", data=data, files=files) or {}
        task_id = result.get("id")
        if paused and task_id is not None:
            self._request("PUT", f"/downloads/{task_id}", json={"status": "stopped"})
        info_hash = result.get("info_hash")
        if info_hash:
            return [str(info_hash).lower()]
        return [str(task_id)] if task_id is not None else []

    def recheck(self, torrent_hash: str) -> None:
        # Freebox не має окремої операції recheck — керуємо через stop/start.
        task_id = self._find_id(torrent_hash)
        if task_id is None:
            return
        self._request("PUT", f"/downloads/{task_id}", json={"status": "stopped"})
        self._request("PUT", f"/downloads/{task_id}", json={"status": "downloading"})

    def start(self, torrent_hash: str) -> None:
        task_id = self._find_id(torrent_hash)
        if task_id is not None:
            self._request("PUT", f"/downloads/{task_id}", json={"status": "downloading"})

    def delete(self, torrent_hash: str, delete_files: bool = False) -> None:
        task_id = self._find_id(torrent_hash)
        if task_id is None:
            return
        path = f"/downloads/{task_id}/erase" if delete_files else f"/downloads/{task_id}"
        self._request("DELETE", path)

    def is_complete(self, torrent: dict) -> bool:
        return bool(torrent) and torrent.get("state") in _COMPLETE_STATES

    def is_checking(self, torrent: dict) -> bool:
        return bool(torrent) and torrent.get("state") in _CHECKING_STATES

    def is_error(self, torrent: dict) -> bool:
        return bool(torrent) and torrent.get("state") == "error"
