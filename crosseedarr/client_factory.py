"""Фабрика торрент-клієнтів."""

from __future__ import annotations

from typing import Any

from .clients.aria2 import Aria2Client
from .clients.blackhole import BlackholeClient
from .clients.deluge import DelugeClient
from .clients.downloadstation import DownloadStationClient
from .clients.flood import FloodClient
from .clients.freeboxdownload import FreeboxDownloadClient
from .clients.hadouken import HadoukenClient
from .clients.qbittorrent import QBittorrentClient
from .clients.rqbit import RQBitClient
from .clients.rtorrent import RTorrentClient
from .clients.transmission import TransmissionClient
from .clients.utorrent import UTorrentClient
from .clients.vuze import VuzeClient


def create_client(cfg: dict[str, Any]):
    dc = cfg.get("download_client") or {}
    t = (dc.get("type") or "").lower() or "qbittorrent"
    if t == "qbittorrent":
        return QBittorrentClient(
            url=dc.get("url"),
            username=dc.get("username") or "",
            password=dc.get("password") or "",
            verify_ssl=bool(dc.get("verify_ssl", True)),
            timeout=int(dc.get("timeout", 60)),
        )
    if t == "transmission":
        return TransmissionClient(
            host=dc.get("host") or "localhost",
            port=int(dc.get("port") or 9091),
            url_base=dc.get("url_base") or "/transmission",
            use_ssl=bool(dc.get("use_ssl", False)),
            username=dc.get("username") or "",
            password=dc.get("password") or "",
        )
    if t == "aria2":
        return Aria2Client(
            host=dc.get("host") or "localhost",
            port=int(dc.get("port") or 6800),
            rpc_path=dc.get("rpc_path") or dc.get("url_base") or "/jsonrpc",
            use_ssl=bool(dc.get("use_ssl", False)),
            secret_token=dc.get("secret_token") or dc.get("api_key") or "",
        )
    if t == "flood":
        return FloodClient(
            host=dc.get("host") or "localhost",
            port=int(dc.get("port") or 3000),
            use_ssl=bool(dc.get("use_ssl", False)),
            url_base=dc.get("url_base") or "",
            username=dc.get("username") or "",
            password=dc.get("password") or "",
        )
    if t == "rqbit":
        return RQBitClient(
            host=dc.get("host") or "localhost",
            port=int(dc.get("port") or 8000),
            use_ssl=bool(dc.get("use_ssl", False)),
            url_base=dc.get("url_base") or "",
            username=dc.get("username") or "",
            password=dc.get("password") or "",
            api_key=dc.get("api_key") or "",
        )
    if t == "utorrent":
        return UTorrentClient(
            host=dc.get("host") or "localhost",
            port=int(dc.get("port") or 8080),
            use_ssl=bool(dc.get("use_ssl", False)),
            url_base=dc.get("url_base") or "",
            username=dc.get("username") or "",
            password=dc.get("password") or "",
        )
    if t == "downloadstation":
        return DownloadStationClient(
            host=dc.get("host") or "localhost",
            port=int(dc.get("port") or 5000),
            use_ssl=bool(dc.get("use_ssl", False)),
            url_base=dc.get("url_base") or "",
            username=dc.get("username") or "",
            password=dc.get("password") or "",
            folder=dc.get("folder") or "",
        )
    if t == "rtorrent":
        return RTorrentClient(
            host=dc.get("host") or "localhost",
            port=int(dc.get("port") or 8080),
            url_base=dc.get("url_base") or "RPC2",
            use_ssl=bool(dc.get("use_ssl", False)),
            username=dc.get("username") or "",
            password=dc.get("password") or "",
        )
    if t == "deluge":
        return DelugeClient(
            host=dc.get("host") or "localhost",
            port=int(dc.get("port") or 8112),
            url_base=dc.get("url_base") or "",
            use_ssl=bool(dc.get("use_ssl", False)),
            username=dc.get("username") or "",
            password=dc.get("password") or "",
        )
    if t == "vuze":
        return VuzeClient(
            host=dc.get("host") or "localhost",
            port=int(dc.get("port") or 9091),
            url_base=dc.get("url_base") or "/transmission",
            use_ssl=bool(dc.get("use_ssl", False)),
            username=dc.get("username") or "",
            password=dc.get("password") or "",
        )
    if t == "hadouken":
        return HadoukenClient(
            host=dc.get("host") or "localhost",
            port=int(dc.get("port") or 7070),
            use_ssl=bool(dc.get("use_ssl", False)),
            url_base=dc.get("url_base") or "",
            username=dc.get("username") or "",
            password=dc.get("password") or "",
        )
    if t in ("freebox", "freeboxdownload"):
        return FreeboxDownloadClient(
            host=dc.get("host") or "mafreebox.freebox.fr",
            port=int(dc.get("port") or 443),
            use_ssl=bool(dc.get("use_ssl", True)),
            api_url=dc.get("api_url") or dc.get("url_base") or "/api/v1",
            app_id=dc.get("app_id") or "",
            app_token=dc.get("app_token") or "",
            verify_ssl=bool(dc.get("verify_ssl", True)),
        )
    if t == "blackhole":
        return BlackholeClient(
            torrent_folder=dc.get("torrent_folder") or "",
            magnet_file_folder=dc.get("magnet_file_folder") or "",
            magnet_file_extension=dc.get("magnet_file_extension") or ".magnet",
            save_magnet_files=bool(dc.get("save_magnet_files", False)),
            save_path=dc.get("save_path") or "",
            read_only=bool(dc.get("read_only", True)),
        )
    return QBittorrentClient(
            url=dc.get("url"),
            username=dc.get("username") or "",
            password=dc.get("password") or "",
            verify_ssl=bool(dc.get("verify_ssl", True)),
            timeout=int(dc.get("timeout", 60)),
    )
