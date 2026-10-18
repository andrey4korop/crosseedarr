"""Мінімальний bencode-декодер/енкодер і робота з метаданими .torrent.

Без зовнішніх залежностей, щоб не тягнути зайві пакети.
"""

from __future__ import annotations

import hashlib


class BencodeError(ValueError):
    pass


def _decode(data: bytes, idx: int):
    if idx >= len(data):
        raise BencodeError("несподіваний кінець даних")
    char = data[idx : idx + 1]

    if char == b"i":
        end = data.index(b"e", idx)
        return int(data[idx + 1 : end]), end + 1

    if char == b"l":
        idx += 1
        items = []
        while data[idx : idx + 1] != b"e":
            value, idx = _decode(data, idx)
            items.append(value)
        return items, idx + 1

    if char == b"d":
        idx += 1
        result: dict = {}
        while data[idx : idx + 1] != b"e":
            key, idx = _decode(data, idx)
            value, idx = _decode(data, idx)
            if isinstance(key, bytes):
                key = key.decode("utf-8", "replace")
            result[key] = value
        return result, idx + 1

    if char.isdigit():
        colon = data.index(b":", idx)
        length = int(data[idx:colon])
        start = colon + 1
        return data[start : start + length], start + length

    raise BencodeError(f"невідомий тип на позиції {idx}: {char!r}")


def bdecode(data: bytes):
    value, _ = _decode(data, 0)
    return value


def bencode(obj) -> bytes:
    if isinstance(obj, bool):
        raise BencodeError("bool не кодується")
    if isinstance(obj, int):
        return b"i%de" % obj
    if isinstance(obj, bytes):
        return b"%d:%s" % (len(obj), obj)
    if isinstance(obj, str):
        raw = obj.encode("utf-8")
        return b"%d:%s" % (len(raw), raw)
    if isinstance(obj, (list, tuple)):
        return b"l" + b"".join(bencode(x) for x in obj) + b"e"
    if isinstance(obj, dict):
        out = [b"d"]
        for key in sorted(obj.keys(), key=lambda k: k.encode("utf-8") if isinstance(k, str) else k):
            out.append(bencode(key))
            out.append(bencode(obj[key]))
        out.append(b"e")
        return b"".join(out)
    raise BencodeError(f"не підтримується тип {type(obj)!r}")


def _as_text(value) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return str(value)


def parse_info(blob: bytes) -> dict:
    meta = bdecode(blob)
    if not isinstance(meta, dict) or "info" not in meta:
        raise BencodeError("у .torrent відсутній ключ 'info'")
    return meta["info"]


def info_hash(blob: bytes) -> str:
    """v1 infohash = SHA1 від bencode(info)."""
    return hashlib.sha1(bencode(parse_info(blob))).hexdigest()


def files_from_info(info: dict) -> list[tuple[str, int]]:
    """Повертає [(відносний_шлях, розмір)] включно з кореневою папкою."""
    root = _as_text(info.get("name", ""))
    if "files" in info:
        result: list[tuple[str, int]] = []
        for entry in info["files"]:
            parts = [_as_text(p) for p in entry["path"]]
            rel = "/".join([root, *parts]) if root else "/".join(parts)
            result.append((rel, int(entry["length"])))
        return result
    return [(root, int(info["length"]))]


def parse_files(blob: bytes) -> list[tuple[str, int]]:
    return files_from_info(parse_info(blob))
