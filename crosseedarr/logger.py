"""Логування у stdout та (опційно) у файл + кільцевий буфер для веб-UI."""

from __future__ import annotations

import collections
import logging
import sys
import threading
from datetime import datetime

_MEMORY: "MemoryLogHandler | None" = None

_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
_LEVEL_RANK = {name: i for i, name in enumerate(_LEVELS)}


class MemoryLogHandler(logging.Handler):
    """Тримає останні N записів логу в пам'яті для відображення у веб-UI."""

    def __init__(self, capacity: int = 2000):
        super().__init__()
        self._records: collections.deque = collections.deque(maxlen=capacity)
        self._lock = threading.Lock()

    def emit(self, record: logging.LogRecord) -> None:
        entry = {
            "ts": datetime.fromtimestamp(record.created).strftime("%Y-%m-%d %H:%M:%S"),
            "level": record.levelname,
            "message": record.getMessage(),
        }
        with self._lock:
            self._records.append(entry)

    def recent(self, lines: int = 300, level: str | None = None, query: str | None = None) -> list[dict]:
        with self._lock:
            items = list(self._records)
        if level and level.upper() in _LEVEL_RANK:
            threshold = _LEVEL_RANK[level.upper()]
            items = [e for e in items if _LEVEL_RANK.get(e["level"], 0) >= threshold]
        if query:
            needle = query.lower()
            items = [
                e for e in items
                if needle in e["message"].lower() or needle in e["level"].lower()
            ]
        if lines and lines > 0:
            items = items[-lines:]
        return items


def setup_logger(log_file: str | None = None) -> logging.Logger:
    global _MEMORY
    logger = logging.getLogger("crosseedarr")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")

    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(fmt)
    logger.addHandler(stream)

    memory = MemoryLogHandler()
    memory.setFormatter(fmt)
    logger.addHandler(memory)
    _MEMORY = memory

    if log_file:
        handler = logging.FileHandler(log_file, encoding="utf-8")
        handler.setFormatter(fmt)
        logger.addHandler(handler)

    return logger


def recent_logs(lines: int = 300, level: str | None = None, query: str | None = None) -> list[dict]:
    """Повертає останні записи логу з пам'яті."""
    if _MEMORY is None:
        return []
    return _MEMORY.recent(lines=lines, level=level, query=query)
