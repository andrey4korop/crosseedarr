"""Оркестрація крос-сіду: спільна логіка для CLI та веб-інтерфейсу."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Callable

from . import matcher
from . import torrent as torrent_lib
from .client_factory import create_client
from .prowlarr import Prowlarr, ProwlarrError, core_query
from .state import State, is_search_error
from .torrent_client import tracker_host

ProgressCallback = Callable[[int, int, str, str, dict], None]

# Наскільки розмір із Prowlarr може відрізнятися від джерела, щоб ми ще
# завантажили .torrent і звірили реальні файли. Фінальну звірку робить
# matcher.files_equal, тому цей допуск лише вирішує, чи варто качати метадані.
DEFAULT_SIZE_PROBE_TOLERANCE_BYTES = 64 * 1024 * 1024


def select_sources(client, ctx: SimpleNamespace, logger, hosts_cache: dict | None = None) -> list[dict]:
    if hosts_cache is None:
        hosts_cache = {}
    sources: list[dict] = []
    for torrent in client.torrents():
        if not client.is_complete(torrent):
            continue
        if ctx.source_category and torrent.get("category") != ctx.source_category:
            continue
        if ctx.source_tracker_host:
            key = torrent["hash"]
            if key not in hosts_cache:
                try:
                    hosts_cache[key] = [
                        tracker_host(tr.get("url", ""))
                        for tr in client.trackers(key)
                    ]
                except Exception:
                    hosts_cache[key] = []
            hosts = hosts_cache[key]
            if not any(ctx.source_tracker_host in host for host in hosts if host):
                continue
        sources.append(torrent)
    return sources


def merge_tags(source_tags: str | None, extra: str | None) -> str:
    tags: list[str] = []
    for part in (source_tags or "").split(","):
        part = part.strip()
        if part and part not in tags:
            tags.append(part)
    if extra and extra not in tags:
        tags.append(extra)
    return ", ".join(tags)


def reconcile_existing(
    client, state: State, ctx: SimpleNamespace, logger, sources: list[dict]
) -> int:
    source_hashes = {t["hash"] for t in sources}
    all_complete = [t for t in client.torrents() if getattr(client, "is_complete", lambda _: False)(t)]

    sig_by_hash: dict[str, tuple] = {}
    by_signature: dict[tuple, list[dict]] = {}
    for torrent in all_complete:
        try:
            files = [(f["name"], int(f["size"])) for f in client.files(torrent["hash"])]
        except Exception:
            continue
        sig = matcher.signature(files, ctx.ignore_root)
        if not sig:
            continue
        sig_by_hash[torrent["hash"]] = sig
        by_signature.setdefault(sig, []).append(torrent)

    def _target_rank(peer: dict) -> int:
        if ctx.target_tag and ctx.target_tag in (peer.get("tags") or ""):
            return 0
        if ctx.target_category and peer.get("category") == ctx.target_category:
            return 1
        return 2

    found = 0
    for source in sources:
        # Стан дивимось саме за цим правилом: інакше «added» з іншого
        # напрямку прихопив би джерело і змусив правило робити зайвий пошук.
        existing = state.get(source["hash"], ctx.rule_id)
        if existing and existing["status"] == "added":
            continue
        sig = sig_by_hash.get(source["hash"])
        if not sig:
            continue
        peers = [
            p
            for p in by_signature.get(sig, [])
            if p["hash"] != source["hash"] and p["hash"] not in source_hashes
        ]
        if not peers:
            continue
        peers.sort(key=_target_rank)
        target = peers[0]
        found += 1
        logger.info(
            "Уже крос-сідовано: %s  ⟵  %s%s",
            source.get("name"),
            target.get("name"),
            "  (dry-run: не записано)" if ctx.dry_run else "",
        )
        if ctx.dry_run:
            continue
        state.mark(
            source["hash"],
            source.get("name", ""),
            "added",
            rule_id=ctx.rule_id,
            rule_name=ctx.rule_name,
            target_hash=target["hash"],
            target_name=target.get("name"),
            detail="виявлено наявний крос-сід",
        )

    if found:
        logger.info("Наявних крос-сідів: %d", found)
    return found


def wait_for_check(
    client, torrent_hash: str, timeout: int, recheck_retries: int = 3
) -> tuple[bool, str]:
    deadline = time.time() + timeout
    issued = 1
    while time.time() < deadline:
        info = client.torrent(torrent_hash)
        if info is None:
            time.sleep(2)
            continue
        state = info.get("state")
        is_checking = client.is_checking(info)
        if is_checking:
            time.sleep(2)
            continue
        progress = info.get("progress") or 0.0
        try:
            progress = float(progress)
        except (TypeError, ValueError):
            progress = 0.0
        if getattr(client, "is_error", lambda _: False)(info):
            return False, str(state)
        if progress >= 0.999:
            return True, f"{state} progress={progress:.4f}"
        if issued < recheck_retries:
            try:
                client.recheck(torrent_hash)
            except Exception:
                pass
            issued += 1
            time.sleep(2)
            continue
        return False, f"{state} progress={progress:.4f}"
    return False, "timeout"


def fmt_eta(seconds: float) -> str:
    seconds = int(max(seconds, 0))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}г {minutes}хв"
    if minutes:
        return f"{minutes}хв {secs}с"
    return f"{secs}с"


def source_files_of(client, torrent_hash: str) -> list[tuple[str, int]]:
    return [(f["name"], int(f["size"])) for f in client.files(torrent_hash)]


def try_release(
    client,
    prowlarr: Prowlarr,
    state: State,
    ctx: SimpleNamespace,
    torrent: dict,
    release: dict,
    source_files: list[tuple[str, int]],
    total_bytes: int,
    logger,
) -> str | None:
    source_hash = torrent["hash"]
    source_name = torrent.get("name", "")
    title = release.get("title", "?")
    size = release.get("size")
    if isinstance(size, (int, float)):
        delta = abs(int(size) - total_bytes)
        exact_tolerance = getattr(
            ctx, "size_tolerance_bytes", getattr(ctx, "size_tolerance", 0)
        )
        probe_tolerance = max(
            exact_tolerance,
            getattr(ctx, "size_probe_tolerance_bytes", DEFAULT_SIZE_PROBE_TOLERANCE_BYTES),
        )
        if delta > probe_tolerance:
            return None
        if delta > exact_tolerance:
            logger.info(
                "  ~ розмір із Prowlarr відрізняється на %d байт — перевіряю файли .torrent",
                delta,
            )

    link = prowlarr.download_link_of(release)
    if not link:
        return None
    indexer_id = prowlarr.indexer_of(release)
    try:
        blob = prowlarr.download_torrent(link, indexer_id)
    except ProwlarrError as exc:
        logger.warning("  ! не вдалось завантажити .torrent '%s': %s", title, exc)
        return None
    if blob is None:
        return None

    try:
        candidate_files = torrent_lib.parse_files(blob)
    except Exception as exc:  # noqa: BLE001
        logger.warning("  ! не вдалось розібрати .torrent '%s': %s", title, exc)
        return None

    if not matcher.files_equal(
        source_files, candidate_files, ctx.ignore_root, ctx.compare_sizes
    ):
        logger.info("  x %s — файли не збігаються", title)
        return None

    logger.info("  + ЗБІГ: %s (indexer=%s)", title, indexer_id)

    if ctx.dry_run:
        return "matched"

    target_hash = torrent_lib.info_hash(blob)
    if client.torrent(target_hash):
        logger.info("  цільовий торрент уже присутній у клієнті (%s)", target_hash)
        state.mark(
            source_hash, source_name, "added",
            rule_id=ctx.rule_id, rule_name=ctx.rule_name,
            target_hash=target_hash, target_name=title,
            indexer_id=indexer_id, detail="already present",
        )
        return "added"

    save_path = torrent.get("save_path") or torrent.get("content_path")
    category = torrent.get("category") or ctx.target_category
    tags = merge_tags(torrent.get("tags"), ctx.target_tag)
    added_ids = client.add(
        blob,
        savepath=save_path,
        category=category,
        tags=tags,
        paused=True,
    )
    target_hash = added_ids[0] if added_ids else target_hash
    info = client.wait_for_torrent(target_hash, timeout=ctx.register_timeout)
    if info is None:
        logger.error("  ! цільовий торрент не з'явився в клієнті за %dс", ctx.register_timeout)
        if ctx.remove_on_failed_check:
            client.delete(target_hash)
            logger.info("  цільовий торрент видалено")
        state.mark(
            source_hash, source_name, "error",
            rule_id=ctx.rule_id, rule_name=ctx.rule_name,
            target_hash=target_hash, target_name=title,
            indexer_id=indexer_id, detail="torrent not registered",
        )
        return "error"
    is_checking = getattr(client, "is_checking", lambda _: False)(info)
    if not is_checking:
        try:
            client.recheck(target_hash)
        except Exception:
            pass
    ok, status = wait_for_check(client, target_hash, ctx.recheck_timeout)

    if not ok:
        logger.error("  ! recheck не зійшовся (%s)", status)
        if ctx.remove_on_failed_check:
            client.delete(target_hash)
            logger.info("  цільовий торрент видалено")
        state.mark(
            source_hash, source_name, "error",
            rule_id=ctx.rule_id, rule_name=ctx.rule_name,
            target_hash=target_hash, target_name=title,
            indexer_id=indexer_id, detail=f"check failed: {status}",
        )
        return "error"

    client.start(target_hash)
    state.mark(
        source_hash, source_name, "added",
        rule_id=ctx.rule_id, rule_name=ctx.rule_name,
        target_hash=target_hash, target_name=title, indexer_id=indexer_id,
    )
    logger.info("  додано й поставлено на роздачу: %s", target_hash)
    return "added"


def process_one(
    client,
    prowlarr: Prowlarr,
    state: State,
    ctx: SimpleNamespace,
    torrent: dict,
    logger,
    index: int = 0,
    total_count: int = 0,
    eta: str = "",
) -> str:
    source_hash = torrent["hash"]
    source_name = torrent.get("name", "")

    source_files = source_files_of(client, source_hash)
    total_bytes = sum(size for _, size in source_files)
    prefix = f"[{index}/{total_count}]" if total_count else ""
    suffix = f" | залишилось ~{eta}" if eta else ""
    logger.info(
        "%s Обробка: %s (%d файлів, %d байт)%s",
        prefix, source_name, len(source_files), total_bytes, suffix,
    )

    query = core_query(source_name)
    releases = prowlarr.search(
        query,
        indexer_ids=ctx.indexer_ids,
        categories=ctx.categories,
        limit=ctx.search_limit,
    )
    logger.info("  Prowlarr: %d результат(ів) [запит: %s]", len(releases), query)

    for release in releases:
        result = try_release(
            client, prowlarr, state, ctx, torrent, release,
            source_files, total_bytes, logger,
        )
        if result is not None:
            return result

    if not ctx.dry_run:
        state.mark(source_hash, source_name, "no_match", rule_id=ctx.rule_id, rule_name=ctx.rule_name)
    return "no_match"


def build_context(cfg: dict, dry_run: bool = False) -> SimpleNamespace:
    pr_cfg = cfg["prowlarr"]
    m_cfg = cfg.get("matching", {})
    rt_cfg = cfg.get("runtime", {})
    st_cfg = cfg.get("state", {}) or {}
    return SimpleNamespace(
        rules=cfg.get("rules") or [],
        search_limit=int(pr_cfg.get("search_limit", 100)),
        compare_sizes=bool(m_cfg.get("compare_sizes", True)),
        ignore_root=bool(m_cfg.get("ignore_root_folder", True)),
        size_tolerance_bytes=int(m_cfg.get("size_tolerance_bytes", 0)),
        size_probe_tolerance_bytes=int(
            m_cfg.get("size_probe_tolerance_bytes", DEFAULT_SIZE_PROBE_TOLERANCE_BYTES)
        ),
        recheck_timeout=int(rt_cfg.get("recheck_timeout_sec", 1800)),
        register_timeout=int(rt_cfg.get("register_timeout_sec", 30)),
        remove_on_failed_check=bool(rt_cfg.get("remove_on_failed_check", True)),
        retry_no_match=bool(st_cfg.get("retry_no_match", True)),
        no_match_retry_days=max(0, int(st_cfg.get("no_match_retry_days", 0) or 0)),
        retry_search_errors=bool(st_cfg.get("retry_search_errors", True)),
        dry_run=dry_run,
    )


def rule_context(base: SimpleNamespace, rule: dict) -> SimpleNamespace:
    """Повертає контекст одного напрямку (правила) на основі глобального."""
    return SimpleNamespace(
        **vars(base),
        rule_id=rule.get("id") or "",
        rule_name=rule.get("name") or rule.get("id") or "",
        source_tracker_host=(rule.get("source_tracker_host") or "").lower(),
        source_category=rule.get("source_category"),
        indexer_ids=rule.get("target_indexer_ids") or [],
        categories=rule.get("target_categories") or [],
        target_category=rule.get("target_category"),
        target_tag=rule.get("target_tag"),
    )


def enabled_rules(base: SimpleNamespace) -> list[dict]:
    return [r for r in base.rules if isinstance(r, dict) and r.get("enabled", True)]


def build_clients(cfg: dict) -> tuple[object, Prowlarr]:
    client = create_client(cfg)
    pr_cfg = cfg["prowlarr"]
    prowlarr = Prowlarr(
        pr_cfg["url"],
        pr_cfg["api_key"],
        float(pr_cfg.get("request_delay", 1.0)),
        retries=int(pr_cfg.get("search_retries", 2)),
    )
    return client, prowlarr


def state_path(cfg: dict) -> str:
    return (cfg.get("state") or {}).get("db_path") or "./crosseedarr.db"


def run_sync(
    cfg: dict,
    dry_run: bool = False,
    logger=None,
    progress_cb: ProgressCallback | None = None,
    stop_event=None,
) -> dict:
    base = build_context(cfg, dry_run)
    client, prowlarr = build_clients(cfg)
    rules = enabled_rules(base)
    legacy = None
    if len(rules) == 1:
        legacy = (rules[0].get("id") or "", rules[0].get("name") or rules[0].get("id") or "")
    state = State(state_path(cfg), legacy_rule=legacy)

    stats = {"matched": 0, "added": 0, "no_match": 0, "error": 0, "skipped": 0}
    try:
        hosts_cache: dict = {}
        rule_sources: list[tuple[SimpleNamespace, list[dict]]] = []
        total = 0
        for rule in rules:
            ctx = rule_context(base, rule)
            sources = select_sources(client, ctx, logger, hosts_cache)
            logger.info("Правило '%s': торрентів-джерел %d", ctx.rule_name, len(sources))
            rule_sources.append((ctx, sources))
            total += len(sources)

        for ctx, sources in rule_sources:
            reconcile_existing(client, state, ctx, logger, sources)

        started = time.time()
        index = 0
        stopped = False
        # Записи `no_match`, новіші за цю відмітку, не перешукуються.
        cutoff = None
        if base.retry_no_match and base.no_match_retry_days > 0:
            cutoff_dt = datetime.now(timezone.utc) - timedelta(days=base.no_match_retry_days)
            cutoff = cutoff_dt.isoformat(timespec="seconds")
            logger.info(
                "Повторний пошук для `no_match` — не раніше ніж за %d дн.",
                base.no_match_retry_days,
            )
        for ctx, sources in rule_sources:
            if stopped:
                break
            logger.info("== Напрямок: %s ==", ctx.rule_name)
            for torrent in sources:
                if stop_event is not None and stop_event.is_set():
                    logger.info("Зупинку запитано користувачем — перериваю")
                    stopped = True
                    break
                index += 1
                source_hash = torrent["hash"]
                source_name = torrent.get("name", "")
                done = index - 1
                elapsed = time.time() - started
                processed = done - stats["skipped"]
                eta = fmt_eta((elapsed / processed) * (total - done)) if processed else "?"
                if progress_cb:
                    progress_cb(index, total, source_name, eta, stats)
                row = state.get(source_hash, ctx.rule_id)
                if state.is_done(
                    source_hash, ctx.rule_id, base.retry_no_match, cutoff,
                    base.retry_search_errors,
                ):
                    stats["skipped"] += 1
                    if (row or {}).get("status") == "no_match":
                        logger.info(
                            "[%d/%d] пропущено (нещодавно перевірено, наступний пошук через %d дн.) | залишилось ~%s",
                            index, total, base.no_match_retry_days, eta,
                        )
                    else:
                        logger.info(
                            "[%d/%d] пропущено (уже оброблено) | залишилось ~%s", index, total, eta
                        )
                    continue
                if (row or {}).get("status") == "error" and is_search_error(row.get("detail")):
                    logger.info(
                        "[%d/%d] повторюю після помилки пошуку (%s) | залишилось ~%s",
                        index, total, row.get("detail"), eta,
                    )
                try:
                    stats[
                        process_one(
                            client, prowlarr, state, ctx, torrent, logger,
                            index=index, total_count=total, eta=eta,
                        )
                    ] += 1
                except Exception as exc:  # noqa: BLE001
                    stats["error"] += 1
                    logger.exception(
                        "Помилка обробки '%s' (%s): %s", source_name, source_hash, exc
                    )
                    if not base.dry_run:
                        state.mark(
                            source_hash, source_name, "error",
                            rule_id=ctx.rule_id, rule_name=ctx.rule_name, detail=str(exc),
                        )
    finally:
        state.close()

    logger.info(
        "Підсумок: додано=%d, матчів(dry-run)=%d, без матчу=%d, помилок=%d, пропущено=%d",
        stats["added"], stats["matched"], stats["no_match"], stats["error"], stats["skipped"],
    )
    return stats


def _manual_context(base: SimpleNamespace, release: dict) -> SimpleNamespace:
    """Контекст для ручного крос-сіду: підбирає правило за індексером релізу."""
    indexer = Prowlarr.indexer_of(release)
    rule = None
    if indexer is not None:
        for candidate in enabled_rules(base):
            if indexer in (candidate.get("target_indexer_ids") or []):
                rule = candidate
                break
    if rule is None:
        rule = {"id": "__manual__", "name": "ручний"}
    return rule_context(base, rule)


def manual_crossseed(
    cfg: dict,
    source_hash: str,
    release: dict,
    dry_run: bool = False,
    logger=None,
) -> tuple[str, str]:
    base = build_context(cfg, dry_run)
    client, prowlarr = build_clients(cfg)
    state = State(state_path(cfg))
    try:
        ctx = _manual_context(base, release)
        torrent = client.torrent(source_hash)
        if not torrent:
            return "error", "джерельний торрент не знайдено у торрент-клієнті"
        source_files = source_files_of(client, source_hash)
        total_bytes = sum(size for _, size in source_files)
        logger.info(
            "Ручний крос-сід: %s ⟶ %s", torrent.get("name"), release.get("title")
        )
        result = try_release(
            client, prowlarr, state, ctx, torrent, release,
            source_files, total_bytes, logger,
        )
        if result is None:
            return "no_match", "файли/розмір не збігаються"
        return result, "готово"
    finally:
        state.close()
