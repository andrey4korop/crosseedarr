"""Клієнт Prowlarr API v1 (пошук та завантаження .torrent)."""

from __future__ import annotations

import re
import time
from urllib.parse import urlparse

import requests

_EXT_RE = re.compile(r"\.(mkv|mp4|avi|ts|m2ts|mov|wmv|flv|webm|iso|m4v|mpg|mpeg)$", re.I)
# Дужкові групи-мітки (напр. [Ukr][Hurtom]) заважають пошуку на трекерах.
# Провідну дужкову групу (напр. "[REC]") лишаємо — вона частина назви.
_BRACKET_RE = re.compile(r"(?<!^)\[[^\]]*\]")
_YEAR_RE = re.compile(r"\b(19|20)\d{2}\b")


def query_from_name(name: str) -> str:
    """Нормалізує назву торрента до пошукового запиту для Prowlarr."""
    query = _EXT_RE.sub("", name.strip())
    query = _BRACKET_RE.sub(" ", query)
    query = re.sub(r"\s+", " ", query).strip()
    return query or name


def core_query(name: str) -> str:
    """Запит «назва + рік» без технічних токенів.

    Трекери часто індексують лише назву/рік, тож токени на кшталт `H264`,
    `WEB-DL`, `1080p` роблять строго-AND-пошук безрезультатним. Беремо фрагмент
    до останнього року в назві; якщо року немає — повертаємо очищену назву.
    """
    cleaned = query_from_name(name)
    matches = list(_YEAR_RE.finditer(cleaned))
    if not matches:
        return cleaned
    end = matches[-1].end()
    if end < len(cleaned) and cleaned[end] == ")":
        end += 1
    return cleaned[:end].strip(" -_.") or cleaned


class ProwlarrError(RuntimeError):
    pass


class Prowlarr:
    def __init__(
        self,
        url: str,
        api_key: str,
        request_delay: float = 1.0,
        timeout: int = 60,
        retries: int = 2,
    ):
        self.base = url.rstrip("/")
        self.timeout = timeout
        self.request_delay = request_delay
        self.retries = max(int(retries), 1)
        self.session = requests.Session()
        self.session.headers.update({"X-Api-Key": api_key, "Accept": "application/json"})

    def search(
        self,
        query: str,
        indexer_ids: list[int] | None = None,
        categories: list[int] | None = None,
        limit: int = 100,
    ) -> list[dict]:
        params: list[tuple[str, str]] = [("query", query), ("type", "search"), ("limit", str(limit))]
        for indexer_id in indexer_ids or []:
            params.append(("indexerIds", str(indexer_id)))
        for category in categories or []:
            params.append(("categories", str(category)))

        url = f"{self.base}/api/v1/search"
        last_error: Exception | None = None
        for attempt in range(self.retries):
            try:
                resp = self.session.get(url, params=params, timeout=self.timeout)
            except requests.RequestException as exc:
                last_error = exc
            else:
                # Prowlarr віддає 400, коли індексер тимчасово збоїть/лімітує.
                if resp.status_code == 200:
                    results = resp.json()
                    if not isinstance(results, list):
                        raise ProwlarrError(f"неочікувана відповідь пошуку: {type(results)!r}")
                    time.sleep(self.request_delay)
                    return results
                last_error = ProwlarrError(f"HTTP {resp.status_code} для пошуку")
                if resp.status_code not in (400, 408, 429, 500, 502, 503, 504):
                    break

            if attempt < self.retries - 1:
                time.sleep(self.request_delay * (attempt + 1))

        raise last_error if last_error else ProwlarrError("невідома помилка пошуку")

    def indexers(self) -> list[dict]:
        """Список індексерів Prowlarr (для випадаючих списків у веб-UI)."""
        resp = self.session.get(f"{self.base}/api/v1/indexer", timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else []

    def download_torrent(self, link: str, indexer_id: int | None = None) -> bytes | None:
        """Повертає байти .torrent. None — якщо доступний лише magnet/не .torrent."""
        if not link:
            return None
        if link.startswith("magnet:"):
            return None

        candidates: list[tuple[str, dict]] = []
        # Прямий downloadUrl з відповіді пошуку вже містить усі потрібні параметри.
        if link.startswith(("http://", "https://")):
            candidates.append((link, {}))
        # Фолбек: запит .torrent через API індексатора Prowlarr.
        if indexer_id is not None:
            candidates.append(
                (f"{self.base}/api/v1/indexer/{indexer_id}/download", {"link": link})
            )

        last_error: Exception | None = None
        for url, params in candidates:
            try:
                resp = self.session.get(url, params=params or None, timeout=self.timeout)
                if resp.status_code == 200 and resp.content.startswith(b"d"):
                    time.sleep(self.request_delay)
                    return resp.content
                last_error = ProwlarrError(f"HTTP {resp.status_code} для {url}")
            except requests.RequestException as exc:  # noqa: PERF203
                last_error = exc

        if last_error:
            raise ProwlarrError(str(last_error))
        return None

    @staticmethod
    def indexer_of(release: dict) -> int | None:
        value = release.get("indexerId")
        return int(value) if value is not None else None

    @staticmethod
    def download_link_of(release: dict) -> str | None:
        for key in ("downloadUrl", "magnetUrl", "guid"):
            value = release.get(key)
            if isinstance(value, str) and value:
                return value
        return None

    @staticmethod
    def host_of(release: dict) -> str:
        url = release.get("infoUrl") or release.get("downloadUrl") or ""
        return (urlparse(url).hostname or "").lower()
