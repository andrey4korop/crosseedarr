"""Завантаження та підготовка конфігурації (YAML + підстановка env-змінних).

`load_raw`/`save_config` використовують ruamel.yaml (round-trip), щоб редагування
з веб-UI зберігало коментарі та порядок у файлі. Для CLI достатньо PyYAML.
"""

from __future__ import annotations

import os
import re
from typing import Any

import yaml

_ENV_RE = re.compile(r"\$\{([^}]+)\}")

# Дозволені для редагування з веб-UI поля (захист від запису довільного YAML).
EDITABLE: dict[str, list[str]] = {
    "download_client": [
        "type", "url", "host", "port", "url_base", "use_ssl", "rpc_path",
        "username", "password", "api_key", "secret_token", "folder",
        "verify_ssl", "timeout",
        "app_id", "app_token", "api_url",
        "torrent_folder", "magnet_file_folder", "magnet_file_extension",
        "save_magnet_files", "read_only", "save_path",
    ],
    "prowlarr": [
        "url", "api_key", "search_limit", "request_delay", "search_retries",
    ],
    "matching": [
        "compare_sizes", "ignore_root_folder",
        "size_tolerance_bytes", "size_probe_tolerance_bytes",
    ],
    "state": [
        "db_path", "retry_no_match", "no_match_retry_days", "retry_search_errors",
    ],
    "runtime": [
        "dry_run", "recheck_timeout_sec", "register_timeout_sec",
        "remove_on_failed_check", "log_file",
        "auto_sync", "auto_sync_interval_hours",
    ],
    "web": ["host", "port", "username", "password"],
}

# Напрямки крос-сіду (rules) — список об'єктів, редагується окремо від EDITABLE.
RULE_KEYS = [
    "id", "name", "enabled",
    "source_tracker_host", "source_category",
    "target_indexer_ids", "target_categories",
    "target_category", "target_tag",
]
_RULE_STR_KEYS = ("source_tracker_host", "source_category", "target_category", "target_tag")
_RULE_INTLIST_KEYS = ("target_indexer_ids", "target_categories")

_SECRET_KEYS = {"api_key", "password", "secret_token", "app_token"}

# Мінімальний інтервал автосинхронізації (години).
AUTO_SYNC_MIN_INTERVAL_HOURS = 1
AUTO_SYNC_DEFAULT_INTERVAL_HOURS = 24

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slug(text: str) -> str:
    return _SLUG_RE.sub("-", (text or "").strip().lower()).strip("-")


def _coerce_intlist(value: Any) -> list[int]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        items = value
    elif isinstance(value, str):
        items = [p for p in value.split(",")]
    else:
        items = [value]
    out: list[int] = []
    for item in items:
        try:
            out.append(int(str(item).strip()))
        except (TypeError, ValueError):
            pass
    return out


def sanitize_rule(raw: Any) -> dict:
    """Залишає лише дозволені ключі правила й приводить типи."""
    if not isinstance(raw, dict):
        raw = {}
    out: dict[str, Any] = {
        "id": str(raw.get("id") or "").strip(),
        "name": str(raw.get("name") or "").strip(),
        "enabled": bool(raw.get("enabled", True)),
    }
    for key in _RULE_STR_KEYS:
        value = raw.get(key)
        out[key] = None if value is None or value == "" else str(value).strip()
    for key in _RULE_INTLIST_KEYS:
        out[key] = _coerce_intlist(raw.get(key))
    return out


def normalize_rules(rules: list) -> list[dict]:
    """Санитизує правила й гарантує унікальні стабільні id."""
    out: list[dict] = []
    seen: set[str] = set()
    for raw in rules:
        rule = sanitize_rule(raw)
        base = rule["id"] or _slug(rule["name"]) or "rule"
        rid = base
        n = 2
        while rid in seen:
            rid = f"{base}-{n}"
            n += 1
        rule["id"] = rid
        seen.add(rid)
        out.append(rule)
    return out


def _expand(obj: Any) -> Any:
    if isinstance(obj, str):
        return _ENV_RE.sub(lambda m: os.environ.get(m.group(1), ""), obj)
    if isinstance(obj, dict):
        return {k: _expand(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_expand(v) for v in obj]
    return obj


def expand_env(obj: Any) -> Any:
    """Публічна підстановка ${VAR} зі змінних середовища."""
    return _expand(obj)


def load_config(path: str, *, validate: bool = True) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}
    cfg = _expand(raw)
    if validate:
        _validate(cfg)
    return cfg


def config_warnings(cfg: dict) -> list[str]:
    """Повертає список проблем конфігу (порожній — конфіг повний).

    Веб-UI використовує це, щоб показати, чого бракує, замість відмови стартувати:
    інтерфейс має піднятися, щоб користувач міг дозаповнити налаштування.
    """
    problems: list[str] = []
    dc = cfg.get("download_client") or {}
    dc_type = (dc.get("type") or "qbittorrent").lower()
    if dc_type == "qbittorrent":
        if not dc.get("url"):
            problems.append("config: download_client.url (qbittorrent) обов'язковий")
    elif dc_type == "blackhole":
        if not dc.get("torrent_folder"):
            problems.append(
                "config: download_client.torrent_folder обов'язковий для типу 'blackhole'"
            )
    elif dc_type in ("freebox", "freeboxdownload"):
        if not dc.get("app_id") or not dc.get("app_token"):
            problems.append(
                "config: download_client.app_id і app_token обов'язкові для типу 'freebox'"
            )
    else:
        if not dc.get("host"):
            problems.append(f"config: download_client.host обов'язковий для типу '{dc_type}'")

    if not cfg.get("prowlarr", {}).get("url"):
        problems.append("config: prowlarr.url обов'язковий")
    if not cfg.get("prowlarr", {}).get("api_key"):
        problems.append("config: prowlarr.api_key обов'язковий")

    rules = cfg.get("rules")
    if not isinstance(rules, list) or not rules:
        problems.append("config: потрібен непорожній список rules (напрямків)")
    else:
        seen_ids: set[str] = set()
        for i, rule in enumerate(rules, 1):
            if not isinstance(rule, dict):
                problems.append(f"config: rules[{i}] має бути об'єктом")
                continue
            rid = rule.get("id")
            if not rid:
                problems.append(f"config: rules[{i}].id обов'язковий")
                continue
            if rid in seen_ids:
                problems.append(f"config: дубль id правила '{rid}'")
            seen_ids.add(rid)
            if not rule.get("enabled", True):
                continue
            label = rule.get("name") or rid
            if not rule.get("source_tracker_host") and not rule.get("source_category"):
                problems.append(
                    f"config: правило '{label}': потрібен source_tracker_host або source_category"
                )
            if not rule.get("target_indexer_ids"):
                problems.append(
                    f"config: правило '{label}': потрібен непорожній target_indexer_ids"
                )

    interval = (cfg.get("runtime") or {}).get("auto_sync_interval_hours")
    if interval is not None:
        try:
            interval_i = int(interval)
        except (TypeError, ValueError):
            problems.append("config: runtime.auto_sync_interval_hours має бути цілим числом")
        else:
            if interval_i < AUTO_SYNC_MIN_INTERVAL_HOURS:
                problems.append(
                    f"config: runtime.auto_sync_interval_hours має бути >= "
                    f"{AUTO_SYNC_MIN_INTERVAL_HOURS} год"
                )

    retry_days = (cfg.get("state") or {}).get("no_match_retry_days")
    if retry_days is not None:
        try:
            days_i = int(retry_days)
        except (TypeError, ValueError):
            problems.append("config: state.no_match_retry_days має бути цілим числом")
        else:
            if days_i < 0:
                problems.append("config: state.no_match_retry_days має бути >= 0")
    return problems


def _validate(cfg: dict) -> None:
    problems = config_warnings(cfg)
    if problems:
        raise ValueError(problems[0])


def _ruamel():
    try:
        from ruamel.yaml import YAML  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "для редагування конфігу з веб-UI потрібен ruamel.yaml "
            "(pip install ruamel.yaml)"
        ) from exc
    y = YAML()
    y.preserve_quotes = True
    y.width = 4096
    # Зберігаємо звичне `null` замість порожнього скаляра.
    y.representer.add_representer(
        type(None),
        lambda rep, _data: rep.represent_scalar("tag:yaml.org,2002:null", "null"),
    )
    return y


def _to_plain(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _to_plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_plain(v) for v in obj]
    return obj


def load_raw(path: str) -> dict:
    """Читає конфіг без підстановки env (для відображення/редагування)."""
    try:
        y = _ruamel()
        with open(path, "r", encoding="utf-8") as fh:
            data = y.load(fh) or {}
        return _to_plain(data)
    except RuntimeError:
        with open(path, "r", encoding="utf-8") as fh:
            return yaml.safe_load(fh) or {}


def editable_view(path: str) -> dict:
    """Повертає лише дозволені для редагування поля (raw, ${VAR} як є)."""
    raw = load_raw(path)
    view: dict[str, Any] = {}
    for section, keys in EDITABLE.items():
        section_view: dict[str, Any] = {}
        src = raw.get(section) or {}
        for key in keys:
            if key in src:
                section_view[key] = src[key]
        if section_view:
            view[section] = section_view
    rules = raw.get("rules")
    if isinstance(rules, list):
        cleaned: list[dict] = []
        for rule in rules:
            if isinstance(rule, dict):
                cleaned.append({k: rule.get(k) for k in RULE_KEYS if k in rule})
        view["rules"] = cleaned
    return view


def _is_empty(value: Any) -> bool:
    return value is None or value == ""


def _unchanged(existing: Any, incoming: Any) -> bool:
    """Порівнює значення, вважаючи null і "" еквівалентними (щоб не переписувати)."""
    if _is_empty(existing) and _is_empty(incoming):
        return True
    return _to_plain(existing) == incoming


def save_config(path: str, updates: dict) -> dict:
    """Точково оновлює whitelist-поля, зберігаючи коментарі. Повертає новий raw.

    Незмінені значення не переписуються — це зберігає оригінальне форматування
    (inline-списки, лапки, коментарі).
    """
    y = _ruamel()
    with open(path, "r", encoding="utf-8") as fh:
        data = y.load(fh) or {}

    for section, keys in EDITABLE.items():
        incoming = updates.get(section)
        if not isinstance(incoming, dict):
            continue
        if section not in data or data[section] is None:
            data[section] = {}
        for key in keys:
            if key not in incoming:
                continue
            # Ніколи не записуємо масковані секрети назад у файл.
            if key in _SECRET_KEYS and incoming[key] == "********":
                continue
            if _unchanged(data[section].get(key), incoming[key]):
                continue
            data[section][key] = incoming[key]

    if "rules" in updates and isinstance(updates["rules"], list):
        data["rules"] = normalize_rules(updates["rules"])

    # Навмисно не валидуємо повноту тут: веб-UI має дозволяти зберігати
    # налаштування покроково. Проблеми конфігу повертає `config_warnings`,
    # а повний прогін (`load_config(validate=True)`) все одно їх відхилить.

    with open(path, "w", encoding="utf-8") as fh:
        y.dump(data, fh)
    return _to_plain(data)


def mask_secrets(view: dict) -> dict:
    """Маскує секрети для відображення (не для запису)."""
    out = _to_plain(view)
    for section, keys in EDITABLE.items():
        sec = out.get(section)
        if not isinstance(sec, dict):
            continue
        for key in keys:
            if key in _SECRET_KEYS and isinstance(sec.get(key), str) and sec[key]:
                if not sec[key].startswith("${"):
                    sec[key] = "********"
    return out
