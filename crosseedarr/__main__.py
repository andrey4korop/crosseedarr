"""Точка входу crosseedarr: крос-сід між трекерами через торрент-клієнт + Prowlarr.

Підкоманди:
  (без підкоманди)  — запуск синхронізації
  web               — веб-інтерфейс
"""

from __future__ import annotations

import argparse
import sys

from . import __version__, core
from .config import load_config
from .logger import setup_logger

USAGE = "crosseedarr [web] [--config config.yaml] [--dry-run]"


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="crosseedarr",
        description="Крос-сід торрентів із трекера A на трекер B через торрент-клієнт + Prowlarr.",
    )
    parser.add_argument("--config", default="config.yaml", help="шлях до config.yaml")
    parser.add_argument("--dry-run", action="store_true", help="лише логувати матчі, нічого не додавати")
    parser.add_argument("--version", action="version", version=f"crosseedarr {__version__}")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if argv and argv[0] == "web":
        from .webapp import main as web_main

        return web_main(argv[1:])

    args = parse_args(argv)
    try:
        cfg = load_config(args.config)
    except FileNotFoundError:
        print(f"Файл конфігу не знайдено: {args.config}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"Помилка конфігу: {exc}", file=sys.stderr)
        return 2
    logger = setup_logger(cfg.get("runtime", {}).get("log_file"))
    dry_run = args.dry_run or bool(cfg.get("runtime", {}).get("dry_run"))

    if dry_run:
        logger.info("DRY-RUN: торренти додаватися не будуть")

    try:
        stats = core.run_sync(cfg, dry_run=dry_run, logger=logger)
    except Exception as exc:  # noqa: BLE001
        logger.error("Не вдалось підключитися до торрент-клієнта/Prowlarr: %s", exc)
        return 1

    return 1 if stats["error"] else 0


if __name__ == "__main__":
    sys.exit(main())
