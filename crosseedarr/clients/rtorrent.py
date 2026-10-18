"""Адаптер rTorrent (XML-RPC через HTTP/httprpc)."""

from __future__ import annotations

import base64
import xml.etree.ElementTree as ET
import xmlrpc.client
from urllib.parse import unquote_plus

import requests

from .. import torrent as torrent_lib
from ..torrent_client import BaseTorrentClient, TorrentClientError


class RTorrentError(TorrentClientError):
    pass


# Колонки d.multicall2 у порядку індексів (див. мапінг нижче).
_D_COLUMNS = [
    "d.name=",            # 0  name
    "d.hash=",            # 1  hash
    "d.base_path=",       # 2  content_path
    "d.custom1=",         # 3  category (URL-encoded)
    "d.size_bytes=",      # 4  size
    "d.left_bytes=",      # 5  remaining
    "d.down.rate=",       # 6  dlspeed
    "d.ratio=",           # 7  ratio (*1000)
    "d.is_open=",         # 8
    "d.is_active=",       # 9
    "d.complete=",        # 10 is_complete
    "d.timestamp.finished=",  # 11
    "d.directory=",       # 12 save_path
    "d.up.rate=",         # 13 upspeed
    "d.peers_complete=",  # 14 num_seeds
    "d.hashing=",         # 15 is_checking
    "d.message=",         # 16 error message
]

_F_COLUMNS = ["f.path=", "f.size_bytes=", "f.completed_chunks=", "f.size_chunks="]


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _parse_value(value_el: ET.Element):
    child = next(iter(value_el), None)
    if child is None:
        return None
    tag = _local(child.tag)
    if tag in ("int", "i4", "i8"):
        return int(child.text or "0")
    if tag == "boolean":
        return (child.text or "0") == "1"
    if tag == "double":
        return float(child.text or "0")
    if tag == "base64":
        return base64.b64decode(child.text or "")
    if tag == "string":
        return child.text or ""
    if tag == "nil":
        return None
    if tag == "array":
        data = child.find("data")
        if data is None:
            return []
        return [_parse_value(v) for v in data.findall("value")]
    if tag == "struct":
        out: dict = {}
        for member in child.findall("member"):
            name_el = member.find("name")
            val_el = member.find("value")
            if name_el is not None and val_el is not None:
                out[name_el.text or ""] = _parse_value(val_el)
        return out
    return child.text


def _as_int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


class RTorrentClient(BaseTorrentClient):
    def __init__(
        self,
        host: str = "localhost",
        port: int = 8080,
        url_base: str = "RPC2",
        use_ssl: bool = False,
        username: str = "",
        password: str = "",
        **kwargs,
    ):
        scheme = "https" if use_ssl else "http"
        base = (url_base or "RPC2").strip("/")
        self.url = f"{scheme}://{host}:{port}/{base}"
        self.session = requests.Session()
        if username:
            self.session.auth = (username, password)
        self.timeout = int(kwargs.get("timeout", 60))
        self._id = 0

    def _call(self, method: str, *params):
        body = xmlrpc.client.dumps(tuple(params), methodname=method)
        if isinstance(body, str):
            body = body.encode("utf-8")
        resp = self.session.post(
            self.url,
            data=body,
            headers={"Content-Type": "text/xml"},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        try:
            root = ET.fromstring(resp.content)
        except ET.ParseError as exc:
            raise RTorrentError(f"rTorrent: невірна XML-відповідь: {exc}") from exc
        fault = root.find(".//fault")
        if fault is not None:
            struct = fault.find(".//struct")
            message = ""
            if struct is not None:
                for member in struct.findall("member"):
                    name = member.find("name")
                    val = member.find("value")
                    if name is not None and name.text == "faultString" and val is not None:
                        message = _parse_value(val) or ""
            raise RTorrentError(f"rTorrent fault: {message or fault.findtext('.//string')}")
        params_els = root.findall(".//params/param")
        values = [_parse_value(p.find("value")) for p in params_els if p.find("value") is not None]
        return values[0] if values else None

    def torrents(self, **params) -> list[dict]:
        rows = self._call("d.multicall2", "", "", *_D_COLUMNS)
        out: list[dict] = []
        for r in rows or []:
            if not isinstance(r, list) or len(r) < len(_D_COLUMNS):
                continue
            size = _as_int(r[4])
            left = _as_int(r[5])
            progress = (size - left) / size if size > 0 else 0.0
            complete = bool(_as_int(r[10]))
            active = bool(_as_int(r[9]))
            hashing = bool(_as_int(r[15]))
            if hashing:
                state = "checking"
            elif complete:
                state = "seeding"
            elif active:
                state = "downloading"
            else:
                state = "paused"
            category = unquote_plus(r[3]) if r[3] else None
            out.append(
                {
                    "hash": (r[1] or "").lower(),
                    "name": r[0],
                    "state": state,
                    "progress": progress,
                    "size": size,
                    "save_path": r[12],
                    "content_path": r[2],
                    "category": category,
                    "tags": "",
                    "ratio": _as_int(r[7]) / 1000.0,
                    "upspeed": _as_int(r[13]),
                    "dlspeed": _as_int(r[6]),
                    "num_seeds": _as_int(r[14]),
                    "message": r[16] or "",
                }
            )
        return out

    def torrent(self, torrent_hash: str) -> dict | None:
        for r in self.torrents():
            if r["hash"] == torrent_hash.lower():
                return r
        return None

    def trackers(self, torrent_hash: str) -> list[dict]:
        rows = self._call("t.multicall", torrent_hash.lower(), "", "t.url=")
        return [{"url": r[0]} for r in rows or [] if isinstance(r, list) and r and r[0]]

    def files(self, torrent_hash: str) -> list[dict]:
        rows = self._call("f.multicall", torrent_hash.lower(), "", *_F_COLUMNS)
        out: list[dict] = []
        for r in rows or []:
            if not isinstance(r, list) or len(r) < 4:
                continue
            done = _as_int(r[2])
            total = _as_int(r[3])
            out.append(
                {
                    "name": r[0],
                    "size": _as_int(r[1]),
                    "progress": done / total if total else 0.0,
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
        commands: list[str] = []
        if category:
            commands.append(f"d.custom1.set={category}")
        if savepath:
            commands.append(f"d.directory.set={savepath}")
        method = "load.raw" if paused else "load.raw_start"
        result = self._call(method, "", torrent_blob, *commands)
        if _as_int(result) != 0:
            raise RTorrentError(f"rTorrent відхилив додавання: {result!r}")
        try:
            return [torrent_lib.info_hash(torrent_blob)]
        except Exception:
            return []

    def recheck(self, torrent_hash: str) -> None:
        self._call("d.check_hash", torrent_hash.lower())

    def start(self, torrent_hash: str) -> None:
        self._call("d.start", torrent_hash.lower())

    def delete(self, torrent_hash: str, delete_files: bool = False) -> None:
        if delete_files:
            try:
                self._call("d.delete_tied", torrent_hash.lower())
            except Exception:
                pass
        self._call("d.erase", torrent_hash.lower())

    def is_complete(self, torrent: dict) -> bool:
        return bool(torrent) and torrent.get("state") == "seeding"

    def is_checking(self, torrent: dict) -> bool:
        return bool(torrent) and torrent.get("state") == "checking"

    def is_error(self, torrent: dict) -> bool:
        return bool(torrent) and bool((torrent.get("message") or "").strip())
