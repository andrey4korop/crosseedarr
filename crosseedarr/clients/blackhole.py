"""Адаптер «blackhole» — записує .torrent у теку, яку підхоплює зовнішній клієнт.

Такий «клієнт» не вміє опитувати завантаження, перевіряти дані чи керувати
роздачею — він лише кладе `.torrent` (за потреби й `.magnet`) у watch-теку.
"""

from __future__ import annotations

import glob
import os
import re

from .. import torrent as torrent_lib
from ..torrent_client import BaseTorrentClient, TorrentClientError


class BlackholeError(TorrentClientError):
    pass


_BAD_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def _sanitize(name: str) -> str:
    cleaned = _BAD_CHARS.sub("_", (name or "").strip()).strip(" .")
    return cleaned or "torrent"


class BlackholeClient(BaseTorrentClient):
    def __init__(
        self,
        torrent_folder: str,
        magnet_file_folder: str = "",
        magnet_file_extension: str = ".magnet",
        save_magnet_files: bool = False,
        save_path: str = "",
        read_only: bool = True,
        **kwargs,
    ):
        if not torrent_folder:
            raise BlackholeError("blackhole: потрібен torrent_folder")
        self.torrent_folder = torrent_folder
        self.magnet_folder = magnet_file_folder or torrent_folder
        self.magnet_extension = (magnet_file_extension or ".magnet").lstrip(".") or "magnet"
        self.save_magnet_files = save_magnet_files
        self.save_path = save_path
        self.read_only = read_only
        os.makedirs(self.torrent_folder, exist_ok=True)

    def _target_path(self, name: str, info_hash: str) -> str:
        base = _sanitize(name)
        candidate = os.path.join(self.torrent_folder, f"{base}.torrent")
        if os.path.exists(candidate):
            try:
                with open(candidate, "rb") as fh:
                    if torrent_lib.info_hash(fh.read()) != info_hash:
                        candidate = os.path.join(self.torrent_folder, f"{base}-{info_hash[:8]}.torrent")
            except Exception:
                candidate = os.path.join(self.torrent_folder, f"{base}-{info_hash[:8]}.torrent")
        return candidate

    def torrents(self, **params) -> list[dict]:
        return []

    def torrent(self, torrent_hash: str) -> dict | None:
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
            info_hash = torrent_lib.info_hash(torrent_blob)
            info = torrent_lib.parse_info(torrent_blob)
            name = info.get("name")
            if isinstance(name, bytes):
                name = name.decode("utf-8", "replace")
        except Exception as exc:  # noqa: BLE001
            raise BlackholeError(f"blackhole: не вдалось розібрати .torrent: {exc}") from exc
        if not name:
            name = info_hash
        path = self._target_path(str(name), info_hash)
        tmp = f"{path}.tmp"
        with open(tmp, "wb") as fh:
            fh.write(torrent_blob)
        os.replace(tmp, path)
        return [info_hash]

    def recheck(self, torrent_hash: str) -> None:
        pass

    def start(self, torrent_hash: str) -> None:
        pass

    def delete(self, torrent_hash: str, delete_files: bool = False) -> None:
        for folder in {self.torrent_folder, self.magnet_folder}:
            for path in glob.glob(os.path.join(folder, "*.torrent")):
                try:
                    with open(path, "rb") as fh:
                        if torrent_lib.info_hash(fh.read()) == torrent_hash.lower():
                            os.remove(path)
                except Exception:
                    continue

    def is_complete(self, torrent: dict) -> bool:
        return False

    def is_checking(self, torrent: dict) -> bool:
        return False

    def is_error(self, torrent: dict) -> bool:
        return False
