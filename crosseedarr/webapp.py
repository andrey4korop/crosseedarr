"""Веб-інтерфейс crosseedarr: JSON API + односторінковий UI."""

from __future__ import annotations

import argparse
import threading
import sys
import time

from flask import Flask, jsonify, request, render_template, Response

from . import __version__, core
from .client_factory import create_client
from .config import (
    config_warnings,
    editable_view,
    load_config,
    load_raw,
    mask_secrets,
    save_config,
)
from .logger import recent_logs, setup_logger
from .prowlarr import Prowlarr, ProwlarrError, core_query
from .runner import AutoSync, JobManager, RunManager
from .state import State

CLIENT_TTL = 300.0
CLIENT_COUNT_TTL = 30.0


def load_config_lax(path: str) -> dict:
    """Читає конфіг без перевірки повноти — щоб веб-UI стартував і дозволяв
    дозаповнити налаштування замість помилки."""
    return load_config(path, validate=False)

_STATE_LABELS = {
    "uploading": "роздається",
    "stalledUP": "роздається",
    "forcedUP": "роздається",
    "queuedUP": "у черзі",
    "checkingUP": "перевірка",
    "pausedUP": "пауза",
    "stoppedUP": "зупинено",
    "downloading": "завантаження",
    "stalledDL": "завантаження",
    "metaDL": "метадані",
    "queuedDL": "у черзі",
    "checkingDL": "перевірка",
    "pausedDL": "пауза",
    "stoppedDL": "зупинено",
    "error": "помилка",
    "missingFiles": "немає файлів",
    "moving": "переміщення",
}


def human_size(num) -> str:
    try:
        value = float(num)
    except (TypeError, ValueError):
        return "?"
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(value) < 1024.0:
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} {unit}"
        value /= 1024.0
    return f"{value:.1f} PiB"


class ClientProvider:
    """Кешує торрент-клієнт/Prowlarr за сигнатурою підключення."""

    def __init__(self, config_path: str):
        self.config_path = config_path
        self._lock = threading.Lock()
        self._sig = None
        self._built_at = 0.0
        self._client = None
        self._pr: Prowlarr | None = None

    @staticmethod
    def _signature(cfg: dict) -> tuple:
        dc = cfg.get("download_client") or {}
        pr = cfg.get("prowlarr", {})
        rules = cfg.get("rules") or []
        rules_sig = tuple(
            (r.get("id"), r.get("enabled", True), r.get("source_tracker_host"),
             r.get("source_category"), tuple(r.get("target_indexer_ids") or []),
             tuple(r.get("target_categories") or []))
            for r in rules if isinstance(r, dict)
        )
        return (
            tuple(sorted(dc.items())),
            pr.get("url"), pr.get("api_key"), pr.get("request_delay", 1.0), pr.get("search_retries", 2),
            rules_sig,
        )

    def get(self) -> tuple[object, Prowlarr]:
        cfg = load_config_lax(self.config_path)
        sig = self._signature(cfg)
        with self._lock:
            fresh = self._client is not None and sig == self._sig and (time.time() - self._built_at) < CLIENT_TTL
            if not fresh:
                self._client, self._pr = core.build_clients(cfg)
                self._sig = sig
                self._built_at = time.time()
            return self._client, self._pr

    def invalidate(self) -> None:
        with self._lock:
            self._sig = None
            self._client = None
            self._pr = None


def create_app(config_path: str) -> Flask:
    app = Flask(__name__, template_folder="web/templates", static_folder="web/static")
    app.config["JSON_AS_ASCII"] = False
    provider = ClientProvider(config_path)
    runner = RunManager(config_path)
    jobs = JobManager()
    logger = __import__("logging").getLogger("crosseedarr")
    autosync = AutoSync(config_path, runner, logger)
    autosync.start()

    def _db() -> State:
        return State(core.state_path(load_config_lax(config_path)))

    _client_count: dict = {"ts": 0.0, "value": None}

    def _client_torrents_count() -> int | None:
        """Кількість торрентів у клієнті (з кешем, щоб не смикати API часто)."""
        now = time.time()
        if now - _client_count["ts"] < CLIENT_COUNT_TTL and _client_count["value"] is not None:
            return _client_count["value"]
        try:
            tc, _ = provider.get()
            value = len(tc.torrents())
        except Exception:  # noqa: BLE001
            return None
        _client_count["ts"] = now
        _client_count["value"] = value
        return value

    def _auth() -> tuple[str, str] | None:
        web = load_config_lax(config_path).get("web", {})
        user = web.get("username") or ""
        password = web.get("password") or ""
        if not user and not password:
            return None
        return user, password

    @app.before_request
    def _require_auth():
        creds = _auth()
        if creds is None:
            return None
        auth = request.authorization
        if not auth or auth.username != creds[0] or (auth.password or "") != creds[1]:
            return Response(
                "Потрібна авторизація", 401,
                {"WWW-Authenticate": 'Basic realm="crosseedarr"'},
            )
        return None

    # ---------- UI ----------
    @app.route("/")
    def index():
        return render_template("index.html")

    # ---------- Огляд ----------
    @app.get("/api/summary")
    def api_summary():
        cfg = load_config_lax(config_path)
        with_client = request.args.get("client", "0") in ("1", "true", "yes")
        state = _db()
        try:
            counts = state.counts()
            last_ts = state.last_ts()
            by_rule = {r["rule_id"]: r for r in state.counts_by_rule()}
        finally:
            state.close()
        rules = []
        for rule in cfg.get("rules") or []:
            if not isinstance(rule, dict):
                continue
            rid = rule.get("id") or ""
            entry = by_rule.get(rid, {})
            rules.append({
                "id": rid,
                "name": rule.get("name") or rid,
                "enabled": bool(rule.get("enabled", True)),
                "source_tracker_host": rule.get("source_tracker_host"),
                "source_category": rule.get("source_category"),
                "target_indexer_ids": rule.get("target_indexer_ids") or [],
                "target_categories": rule.get("target_categories") or [],
                "added": entry.get("added", 0),
                "no_match": entry.get("no_match", 0),
                "error": entry.get("error", 0),
                "total": entry.get("total", 0),
            })
        return jsonify({
            "counts": counts,
            "last_ts": last_ts,
            "rules": rules,
            "db_path": core.state_path(cfg),
            "log_file": cfg.get("runtime", {}).get("log_file"),
            "config_path": config_path,
            "dry_run": bool(cfg.get("runtime", {}).get("dry_run")),
            "auto_sync": autosync.status(),
            "running": runner.running,
            "config_warnings": config_warnings(cfg),
            "client_torrents": _client_torrents_count() if with_client else None,
            "version": _version(),
        })

    # ---------- Зв'язки ----------
    @app.get("/api/pairs")
    def api_pairs():
        status = request.args.get("status") or None
        query = request.args.get("q") or None
        rule_id = request.args.get("rule_id") or None
        page = max(int(request.args.get("page", 1)), 1)
        page_size = min(max(int(request.args.get("page_size", 50)), 1), 500)
        enrich = request.args.get("enrich", "1") not in ("0", "false", "")
        order = request.args.get("order", "ts")
        direction = request.args.get("direction", "desc")

        state = _db()
        try:
            rows = state.list_entries(
                status=status, query=query, rule_id=rule_id, limit=page_size,
                offset=(page - 1) * page_size, order=order, direction=direction,
            )
            total = state.count_filtered(status=status, query=query, rule_id=rule_id)
        finally:
            state.close()

        if enrich:
            client_map, client = _client_map(provider)
            for row in rows:
                _enrich_pair(row, client_map, client)
        return jsonify({"items": rows, "total": total, "page": page, "page_size": page_size})

    @app.get("/api/pairs/<source_hash>")
    def api_pair(source_hash: str):
        rule_id = request.args.get("rule_id")
        state = _db()
        try:
            row = state.get(source_hash, rule_id)
        finally:
            state.close()
        if not row:
            return jsonify({"error": "не знайдено"}), 404
        _enrich_pair(row, *_client_map(provider))
        return jsonify(row)

    @app.delete("/api/pairs/<source_hash>")
    def api_pair_delete(source_hash: str):
        rule_id = request.args.get("rule_id")
        state = _db()
        try:
            ok = state.delete(source_hash, rule_id)
        finally:
            state.close()
        return jsonify({"deleted": ok})

    @app.post("/api/pairs/reset")
    def api_pairs_reset():
        """Скидає записи за фільтрами (напр. усі `no_match` правила), щоб
        наступний прогін перешукав їх заново."""
        body = request.get_json(silent=True) or {}
        status = body.get("status") or None
        rule_id = body.get("rule_id") or None
        if status is None and rule_id is None:
            return jsonify({"error": "вкажіть status або rule_id"}), 400
        state = _db()
        try:
            removed = state.delete_filtered(status=status, rule_id=rule_id)
        finally:
            state.close()
        logger.info(
            "Скинуто записів стану: %d (status=%s, rule_id=%s)", removed, status, rule_id
        )
        return jsonify({"removed": removed})

    @app.get("/api/pairs/<source_hash>/torrents")
    def api_pair_torrents(source_hash: str):
        """Повертає інфо source/target торрентів із торрент-клієнта."""
        rule_id = request.args.get("rule_id")
        state = _db()
        try:
            row = state.get(source_hash, rule_id)
        finally:
            state.close()
        if not row:
            return jsonify({"error": "не знайдено"}), 404
        try:
            client, _ = provider.get()
            src = client.torrent(source_hash)
            tgt = client.torrent(row["target_hash"]) if row.get("target_hash") else None
        except Exception as exc:  # noqa: BLE001
            return jsonify({"error": str(exc)}), 502
        return jsonify({"source": src, "target": tgt})

    # ---------- Торренти клієнта ----------
    @app.get("/api/torrents")
    def api_torrents():
        try:
            client, _ = provider.get()
            torrents = client.torrents()
        except Exception as exc:  # noqa: BLE001
            return jsonify({"error": str(exc)}), 502

        state = _db()
        try:
            entries = state.list_entries(limit=100000)
        finally:
            state.close()
        sources = {e["source_hash"] for e in entries}
        targets = {e["target_hash"] for e in entries if e.get("target_hash")}

        query = (request.args.get("q") or "").lower()
        out = []
        for t in torrents:
            if query and query not in (t.get("name") or "").lower():
                continue
            role = "target" if t["hash"] in targets else ("source" if t["hash"] in sources else "other")
            out.append({
                "hash": t["hash"],
                "name": t.get("name"),
                "state": t.get("state"),
                "state_human": _STATE_LABELS.get(t.get("state"), t.get("state")),
                "progress": t.get("progress"),
                "size": t.get("size"),
                "size_human": human_size(t.get("size")),
                "category": t.get("category"),
                "tags": t.get("tags"),
                "ratio": t.get("ratio"),
                "upspeed": t.get("upspeed"),
                "dlspeed": t.get("dlspeed"),
                "num_seeds": t.get("num_seeds"),
                "role": role,
            })
        return jsonify({"items": out, "total": len(out)})

    # ---------- Конфіг ----------
    @app.get("/api/config")
    def api_config_get():
        return jsonify(mask_secrets(editable_view(config_path)))

    @app.put("/api/config")
    def api_config_put():
        body = request.get_json(silent=True) or {}
        try:
            new_raw = save_config(config_path, body)
        except Exception as exc:  # noqa: BLE001
            return jsonify({"error": str(exc)}), 400
        provider.invalidate()
        try:
            autosync.refresh()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Автосинхронізація: конфіг ще не готовий: %s", exc)
        logger.info("Конфігурацію оновлено через веб-UI")
        return jsonify(mask_secrets(editable_view(config_path)))

    @app.post("/api/test/download_client")
    def api_test_download_client():
        body = request.get_json(silent=True) or {}
        try:
            if body:
                cfg = load_config_lax(config_path)
                dc = {**cfg.get("download_client", {}), **body}
                merged = dict(cfg)
                merged["download_client"] = dc
                tc = create_client(merged)
            else:
                tc, _ = provider.get()
            torrents = tc.torrents()
            return jsonify({"ok": True, "torrents": len(torrents)})
        except Exception as exc:  # noqa: BLE001
            return jsonify({"ok": False, "error": str(exc)}), 502

    @app.post("/api/test/prowlarr")
    def api_test_prowlarr():
        body = request.get_json(silent=True) or {}
        try:
            if body:
                cfg = load_config_lax(config_path)
                pr_cfg = {**cfg.get("prowlarr", {}), **body}
                pr = Prowlarr(pr_cfg["url"], pr_cfg["api_key"])
            else:
                _, pr = provider.get()
            indexers = pr.indexers()
            return jsonify({"ok": True, "indexers": len(indexers)})
        except Exception as exc:  # noqa: BLE001
            return jsonify({"ok": False, "error": str(exc)}), 502

    # ---------- Логи ----------
    @app.get("/api/logs")
    def api_logs():
        lines = int(request.args.get("lines", 300))
        level = request.args.get("level") or None
        query = request.args.get("q") or None
        return jsonify({"items": recent_logs(lines=lines, level=level, query=query)})

    # ---------- Пошук ----------
    @app.get("/api/indexers")
    def api_indexers():
        try:
            _, pr = provider.get()
            items = [
                {
                    "id": i.get("id"),
                    "name": i.get("name"),
                    "enable": i.get("enable"),
                    "protocol": i.get("protocol"),
                }
                for i in pr.indexers()
            ]
            return jsonify({"items": items})
        except Exception as exc:  # noqa: BLE001
            return jsonify({"error": str(exc)}), 502

    @app.get("/api/search")
    def api_search():
        q = request.args.get("q") or ""
        if not q.strip():
            return jsonify({"error": "порожній запит"}), 400
        normalize = request.args.get("normalize", "0") in ("1", "true")
        query = core_query(q) if normalize else q
        indexers = _int_list(request.args.get("indexers"))
        categories = _int_list(request.args.get("categories"))
        limit = min(max(int(request.args.get("limit", 100)), 1), 500)
        try:
            _, pr = provider.get()
            results = pr.search(query, indexer_ids=indexers, categories=categories, limit=limit)
        except (ProwlarrError, Exception) as exc:  # noqa: BLE001
            return jsonify({"error": str(exc)}), 502
        return jsonify({
            "query": query,
            "suggested_query": core_query(q),
            "count": len(results),
            "results": [_normalize_release(r) for r in results],
        })

    @app.get("/api/search/local")
    def api_search_local():
        q = (request.args.get("q") or "").lower()
        limit = min(max(int(request.args.get("limit", 50)), 1), 200)
        try:
            tc, _ = provider.get()
            torrents = tc.torrents()
        except Exception as exc:  # noqa: BLE001
            return jsonify({"error": str(exc)}), 502
        out = []
        for t in torrents:
            if q and q not in (t.get("name") or "").lower():
                continue
            out.append({
                "hash": t["hash"],
                "name": t.get("name"),
                "state": t.get("state"),
                "state_human": _STATE_LABELS.get(t.get("state"), t.get("state")),
                "size": t.get("size"),
                "size_human": human_size(t.get("size")),
                "complete": getattr(tc, "is_complete", lambda _: False)(t),
            })
            if len(out) >= limit:
                break
        return jsonify({"items": out})

    @app.post("/api/crossseed")
    def api_crossseed():
        body = request.get_json(silent=True) or {}
        source_hash = body.get("source_hash")
        release = body.get("release")
        if not source_hash or not isinstance(release, dict):
            return jsonify({"error": "потрібні source_hash і release"}), 400
        dry_run = bool(body.get("dry_run"))
        job_id = jobs.submit(
            core.manual_crossseed, load_config_lax(config_path),
            source_hash, release, dry_run, logger,
        )
        return jsonify({"job_id": job_id}), 202

    @app.get("/api/jobs/<job_id>")
    def api_job(job_id: str):
        job = jobs.get(job_id)
        if not job:
            return jsonify({"error": "не знайдено"}), 404
        return jsonify(job)

    # ---------- Прогін ----------
    @app.post("/api/run")
    def api_run():
        body = request.get_json(silent=True) or {}
        dry_run = bool(body.get("dry_run"))
        started = runner.start(dry_run=dry_run)
        return jsonify({"started": started, "running": runner.running}), (200 if started else 409)

    @app.get("/api/run/status")
    def api_run_status():
        status = runner.status()
        status["recent_logs"] = recent_logs(lines=40)
        status["auto_sync"] = autosync.status()
        return jsonify(status)

    @app.post("/api/run/stop")
    def api_run_stop():
        return jsonify({"stopping": runner.stop()})

    return app


def _version() -> str:
    from . import __version__

    return __version__


def _int_list(value: str | None) -> list[int]:
    if not value:
        return []
    out = []
    for part in value.split(","):
        part = part.strip()
        if part:
            try:
                out.append(int(part))
            except ValueError:
                pass
    return out


def _client_map(provider: ClientProvider) -> tuple[dict | None, object | None]:
    try:
        tc, _ = provider.get()
        return {t["hash"]: t for t in tc.torrents()}, tc
    except Exception:  # noqa: BLE001
        return None, None


def _enrich_pair(row: dict, client_map: dict | None, client=None) -> None:
    row["source_state"] = None
    row["source_state_human"] = None
    row["target_state"] = None
    row["target_state_human"] = None
    row["target_progress"] = None
    row["target_seeding"] = None
    row["target_upspeed"] = None
    row["target_ratio"] = None
    row["client_available"] = client_map is not None
    if client_map is None:
        return
    src = client_map.get(row.get("source_hash"))
    if src:
        row["source_state"] = src.get("state")
        row["source_state_human"] = _STATE_LABELS.get(src.get("state"), src.get("state"))
    tgt = client_map.get(row.get("target_hash")) if row.get("target_hash") else None
    if tgt:
        row["target_state"] = tgt.get("state")
        row["target_state_human"] = _STATE_LABELS.get(tgt.get("state"), tgt.get("state"))
        row["target_progress"] = tgt.get("progress")
        row["target_seeding"] = getattr(client, "is_complete", lambda _: False)(tgt)
        row["target_upspeed"] = tgt.get("upspeed")
        row["target_ratio"] = tgt.get("ratio")


def _normalize_release(release: dict) -> dict:
    size = release.get("size")
    return {
        "title": release.get("title", "?"),
        "size": size,
        "size_human": human_size(size) if size is not None else "?",
        "indexer": release.get("indexer"),
        "indexerId": release.get("indexerId"),
        "seeders": release.get("seeders"),
        "leechers": release.get("leechers"),
        "publishDate": release.get("publishDate"),
        "downloadUrl": release.get("downloadUrl"),
        "magnetUrl": release.get("magnetUrl"),
        "infoUrl": release.get("infoUrl"),
        "guid": release.get("guid"),
        "protocol": release.get("protocol"),
        "categories": release.get("categories"),
    }


def parse_web_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="crosseedarr web", description="Веб-інтерфейс crosseedarr")
    parser.add_argument("--config", default="config.yaml", help="шлях до config.yaml")
    parser.add_argument("--host", default=None, help="адреса (типово web.host з конфігу)")
    parser.add_argument("--port", type=int, default=None, help="порт (типово web.port з конфігу)")
    parser.add_argument("--debug", action="store_true", help="режим налагодження Flask")
    parser.add_argument("--version", action="version", version=f"crosseedarr {__version__}")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_web_args(argv if argv is not None else sys.argv[1:])
    try:
        cfg = load_config_lax(args.config)
    except FileNotFoundError:
        print(f"Файл конфігу не знайдено: {args.config}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"Помилка конфігу: {exc}", file=sys.stderr)
        return 2
    logger = setup_logger(cfg.get("runtime", {}).get("log_file"))
    web_cfg = cfg.get("web", {}) or {}
    host = args.host or web_cfg.get("host") or "0.0.0.0"
    port = args.port or int(web_cfg.get("port") or 8085)

    problems = config_warnings(cfg)
    if problems:
        logger.warning(
            "Конфіг неповний — веб-UI стартує, завершіть налаштування на вкладці «Налаштування»:"
        )
        for problem in problems:
            logger.warning("  • %s", problem)

    if not (web_cfg.get("username") or web_cfg.get("password")):
        logger.warning("Веб-UI запущено без авторизації (web.username/password не задані)")

    app = create_app(args.config)
    logger.info("Веб-UI доступний на http://%s:%d", host, port)
    app.run(host=host, port=port, threaded=True, debug=args.debug, use_reloader=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
