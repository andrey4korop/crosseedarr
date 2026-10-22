from __future__ import annotations

from .aria2 import Aria2Client, Aria2Error
from .blackhole import BlackholeClient, BlackholeError
from .deluge import DelugeClient, DelugeError
from .downloadstation import DownloadStationClient, DownloadStationError
from .flood import FloodClient, FloodError
from .freeboxdownload import FreeboxDownloadClient, FreeboxDownloadError
from .hadouken import HadoukenClient, HadoukenError
from .qbittorrent import (
    QBittorrent,
    QBittorrentClient,
    QBittorrentError,
)
from .rqbit import RQBitClient, RQBitError
from .rtorrent import RTorrentClient, RTorrentError
from .transmission import TransmissionClient, TransmissionError
from .utorrent import UTorrentClient, UTorrentError
from .vuze import VuzeClient, VuzeError

__all__ = [
    "Aria2Client",
    "Aria2Error",
    "BlackholeClient",
    "BlackholeError",
    "DelugeClient",
    "DelugeError",
    "DownloadStationClient",
    "DownloadStationError",
    "FloodClient",
    "FloodError",
    "FreeboxDownloadClient",
    "FreeboxDownloadError",
    "HadoukenClient",
    "HadoukenError",
    "QBittorrent",
    "QBittorrentClient",
    "QBittorrentError",
    "RQBitClient",
    "RQBitError",
    "RTorrentClient",
    "RTorrentError",
    "TransmissionClient",
    "TransmissionError",
    "UTorrentClient",
    "UTorrentError",
    "VuzeClient",
    "VuzeError",
]
