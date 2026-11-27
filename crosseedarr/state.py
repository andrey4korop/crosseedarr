"""SQLite-стан: які джерельні торренти вже оброблені (окремо за кожним напрямком)."""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone

_SCHEMA = """
CREATE TABLE IF NOT EXISTS processed (
    source_hash TEXT NOT NULL,
    rule_id     TEXT NOT NULL DEFAULT '',
    source_name TEXT,
    rule_name   TEXT,
    target_hash TEXT,
    target_name TEXT,
    indexer_id  INTEGER,
    status      TEXT,
    detail      TEXT,
    ts          TEXT,
    PRIMARY KEY (source_hash, rule_id)
);
CREATE INDEX IF NOT EXISTS idx_processed_status ON processed(status);
CREATE INDEX IF NOT EXISTS idx_processed_target ON processed(target_hash);
CREATE INDEX IF NOT EXISTS idx_processed_ts ON processed(ts);
CREATE INDEX IF NOT EXISTS idx_processed_rule ON processed(rule_id);
"""

_COLUMNS = [
    "source_hash",
    "rule_id",
    "source_name",
    "rule_name",
    "target_hash",
    "target_name",
    "indexer_id",
    "status",
    "detail",
    "ts",
]

_SELECT = (
    "SELECT source_hash, rule_id, source_name, rule_name, target_hash, target_name, "
    "indexer_id, status, detail, ts FROM processed"
)

_STATUSES = ("added", "matched", "no_match", "error", "skipped")

# Prowlarr повертає 400/429/5xx, коли індексер тимчасово збоїть або лімітує.
# Такі помилки не є ознакою того, що матчу немає — їх варто перевірити ще раз.
_SEARCH_ERROR_RE = re.compile(
    r"(?:HTTP\s+(?:400|408|429|5\d\d)\s+для\s+пошуку|помилка\s+пошуку)",
    re.IGNORECASE,
)


def is_search_error(detail: str | None) -> bool:
    """Чи є `detail` тимчасовою помилкою пошуку Prowlarr."""
    return bool(detail and _SEARCH_ERROR_RE.search(detail))


def _row_to_dict(row) -> dict:
    return dict(zip(_COLUMNS, row))


def _parse_ts(value: str | None) -> datetime | None:
    """Розбирає ISO-таймстемп зі `mark()`; None — якщо формат невідомий."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def ts_ge(value: str | None, cutoff: str) -> bool:
    """`value` не раніше за `cutoff`. Непарні формати вважаємо старими."""
    ts = _parse_ts(value)
    limit = _parse_ts(cutoff)
    if ts is None or limit is None:
        return False
    if ts.tzinfo is None and limit.tzinfo is not None:
        ts = ts.replace(tzinfo=limit.tzinfo)
    return ts >= limit


class State:
    def __init__(
        self,
        db_path: str,
        legacy_rule: tuple[str, str] | None = None,
    ):
        self.conn = sqlite3.connect(db_path)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._migrate(legacy_rule)
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def _migrate(self, legacy_rule: tuple[str, str] | None) -> None:
        """Перебудовує стару таблицю (без rule_id) під складений ключ."""
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(processed)").fetchall()}
        if not cols or "rule_id" in cols:
            return
        old_rows = self.conn.execute(
            "SELECT source_hash, source_name, target_hash, target_name, "
            "indexer_id, status, detail, ts FROM processed"
        ).fetchall()
        self.conn.execute("ALTER TABLE processed RENAME TO processed_legacy")
        self.conn.executescript(_SCHEMA)
        if legacy_rule:
            rid, rname = legacy_rule[0], (legacy_rule[1] or legacy_rule[0])
        else:
            rid, rname = "", "(застаріле)"
        self.conn.executemany(
            "INSERT INTO processed "
            "(source_hash, rule_id, source_name, rule_name, target_hash, target_name, "
            "indexer_id, status, detail, ts) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(r[0], rid, r[1], rname, r[2], r[3], r[4], r[5], r[6], r[7]) for r in old_rows],
        )
        self.conn.execute("DROP TABLE processed_legacy")
        self.conn.commit()

    def get(self, source_hash: str, rule_id: str | None = None) -> dict | None:
        if rule_id is None:
            row = self.conn.execute(
                _SELECT + " WHERE source_hash = ? ORDER BY ts DESC LIMIT 1",
                (source_hash,),
            ).fetchone()
        else:
            row = self.conn.execute(
                _SELECT + " WHERE source_hash = ? AND rule_id = ?",
                (source_hash, rule_id),
            ).fetchone()
        if not row:
            return None
        return _row_to_dict(row)

    def is_done(
        self,
        source_hash: str,
        rule_id: str,
        retry_no_match: bool,
        no_match_cutoff: str | None = None,
        retry_search_errors: bool = False,
    ) -> bool:
        """Чи джерело вже оброблено й не потребує повторного пошуку.

        `no_match_cutoff` — ISO-таймстемп: записи `no_match`, новіші за нього,
        не перешукуються (щоб не робити десятки марних запитів до Prowlarr
        на кожному прогоні). Старіші — перешукуються, якщо `retry_no_match`.

        Тимчасові помилки пошуку Prowlarr (HTTP 400/429/5xx) повторюються на
        наступному прогоні, якщо `retry_search_errors`.
        """
        row = self.get(source_hash, rule_id)
        if not row:
            return False
        if row["status"] == "no_match" and retry_no_match:
            if no_match_cutoff and ts_ge(row.get("ts"), no_match_cutoff):
                return True
            return False
        if (
            row["status"] == "error"
            and retry_search_errors
            and is_search_error(row.get("detail"))
        ):
            return False
        return True

    def mark(
        self,
        source_hash: str,
        source_name: str,
        status: str,
        rule_id: str = "",
        rule_name: str | None = None,
        target_hash: str | None = None,
        target_name: str | None = None,
        indexer_id: int | None = None,
        detail: str | None = None,
    ) -> None:
        self.conn.execute(
            "INSERT INTO processed "
            "(source_hash, rule_id, source_name, rule_name, target_hash, target_name, "
            "indexer_id, status, detail, ts) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(source_hash, rule_id) DO UPDATE SET "
            "source_name=excluded.source_name, rule_name=excluded.rule_name, "
            "target_hash=excluded.target_hash, target_name=excluded.target_name, "
            "indexer_id=excluded.indexer_id, status=excluded.status, "
            "detail=excluded.detail, ts=excluded.ts",
            (
                source_hash,
                rule_id,
                source_name,
                rule_name,
                target_hash,
                target_name,
                indexer_id,
                status,
                detail,
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            ),
        )
        self.conn.commit()

    def delete(self, source_hash: str, rule_id: str | None = None) -> bool:
        if rule_id is None:
            cur = self.conn.execute(
                "DELETE FROM processed WHERE source_hash = ?", (source_hash,)
            )
        else:
            cur = self.conn.execute(
                "DELETE FROM processed WHERE source_hash = ? AND rule_id = ?",
                (source_hash, rule_id),
            )
        self.conn.commit()
        return cur.rowcount > 0

    def delete_filtered(self, status: str | None = None, rule_id: str | None = None) -> int:
        """Видаляє записи за фільтрами (напр. скинути всі `no_match` правила)."""
        where: list[str] = []
        params: list = []
        if status:
            where.append("status = ?")
            params.append(status)
        if rule_id:
            where.append("rule_id = ?")
            params.append(rule_id)
        sql = "DELETE FROM processed"
        if where:
            sql += " WHERE " + " AND ".join(where)
        cur = self.conn.execute(sql, params)
        self.conn.commit()
        return cur.rowcount

    def counts(self) -> dict:
        rows = self.conn.execute(
            "SELECT status, COUNT(*) FROM processed GROUP BY status"
        ).fetchall()
        result = {status: 0 for status in _STATUSES}
        total = 0
        for status, count in rows:
            result[status] = int(count)
            total += int(count)
        result["total"] = total
        return result

    def counts_by_rule(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT rule_id, rule_name, status, COUNT(*) FROM processed "
            "GROUP BY rule_id, rule_name, status"
        ).fetchall()
        by_rule: dict[tuple[str, str | None], dict] = {}
        for rule_id, rule_name, status, count in rows:
            entry = by_rule.setdefault(
                (rule_id, rule_name),
                {"rule_id": rule_id, "rule_name": rule_name, "total": 0},
            )
            entry[status] = int(count)
            entry["total"] += int(count)
        return list(by_rule.values())

    def last_ts(self) -> str | None:
        row = self.conn.execute("SELECT MAX(ts) FROM processed").fetchone()
        return row[0] if row else None

    def list_entries(
        self,
        status: str | None = None,
        query: str | None = None,
        limit: int = 50,
        offset: int = 0,
        order: str = "ts",
        direction: str = "desc",
        rule_id: str | None = None,
    ) -> list[dict]:
        where: list[str] = []
        params: list = []
        if status:
            where.append("status = ?")
            params.append(status)
        if rule_id:
            where.append("rule_id = ?")
            params.append(rule_id)
        if query:
            where.append("(source_name LIKE ? OR target_name LIKE ? OR source_hash LIKE ? OR target_hash LIKE ?)")
            like = f"%{query}%"
            params.extend([like, like, like, like])

        allowed_order = {"ts", "source_name", "target_name", "status"}
        order_col = order if order in allowed_order else "ts"
        direction_sql = "ASC" if str(direction).lower() == "asc" else "DESC"

        sql = _SELECT
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += f" ORDER BY {order_col} {direction_sql} LIMIT ? OFFSET ?"
        params.extend([int(limit), int(offset)])

        return [_row_to_dict(row) for row in self.conn.execute(sql, params).fetchall()]

    def count_filtered(
        self, status: str | None = None, query: str | None = None, rule_id: str | None = None
    ) -> int:
        where: list[str] = []
        params: list = []
        if status:
            where.append("status = ?")
            params.append(status)
        if rule_id:
            where.append("rule_id = ?")
            params.append(rule_id)
        if query:
            where.append("(source_name LIKE ? OR target_name LIKE ? OR source_hash LIKE ? OR target_hash LIKE ?)")
            like = f"%{query}%"
            params.extend([like, like, like, like])
        sql = "SELECT COUNT(*) FROM processed"
        if where:
            sql += " WHERE " + " AND ".join(where)
        row = self.conn.execute(sql, params).fetchone()
        return int(row[0]) if row else 0

    def close(self) -> None:
        self.conn.close()
