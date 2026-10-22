"""Фоновий прогон синхронізації зі станом прогресу для веб-UI."""

from __future__ import annotations

import logging
import threading
import time
import uuid

from . import core
from .config import (
    AUTO_SYNC_DEFAULT_INTERVAL_HOURS,
    AUTO_SYNC_MIN_INTERVAL_HOURS,
    load_config,
)


class RunManager:
    """Керує одним фоновим прогоном синхронізації."""

    def __init__(self, config_path: str):
        self.config_path = config_path
        self.logger = logging.getLogger("crosseedarr")
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._state: dict = self._idle_state()

    @staticmethod
    def _idle_state() -> dict:
        return {
            "running": False,
            "dry_run": False,
            "started": None,
            "finished": None,
            "stats": {"matched": 0, "added": 0, "no_match": 0, "error": 0, "skipped": 0},
            "current": None,
            "index": 0,
            "total": 0,
            "eta": "",
            "error": None,
        }

    @property
    def running(self) -> bool:
        with self._lock:
            return self._state["running"]

    def start(self, dry_run: bool = False) -> bool:
        with self._lock:
            if self._state["running"]:
                return False
            self._state = self._idle_state()
            self._state["running"] = True
            self._state["dry_run"] = dry_run
            self._state["started"] = time.time()
            self._stop.clear()
        self._thread = threading.Thread(target=self._run, args=(dry_run,), daemon=True)
        self._thread.start()
        return True

    def stop(self) -> bool:
        with self._lock:
            if not self._state["running"]:
                return False
        self._stop.set()
        return True

    def status(self) -> dict:
        with self._lock:
            return dict(self._state)

    def _progress(self, index: int, total: int, name: str, eta: str, stats: dict) -> None:
        with self._lock:
            self._state["index"] = index
            self._state["total"] = total
            self._state["current"] = name
            self._state["eta"] = eta
            self._state["stats"] = dict(stats)

    def _run(self, dry_run: bool) -> None:
        try:
            cfg = load_config(self.config_path)
            stats = core.run_sync(
                cfg,
                dry_run=dry_run,
                logger=self.logger,
                progress_cb=self._progress,
                stop_event=self._stop,
            )
            with self._lock:
                self._state["stats"] = stats
        except Exception as exc:  # noqa: BLE001
            self.logger.exception("Прогон завершився помилкою: %s", exc)
            with self._lock:
                self._state["error"] = str(exc)
        finally:
            with self._lock:
                self._state["running"] = False
                self._state["finished"] = time.time()
                self._state["current"] = None
                self._state["eta"] = ""


class AutoSync:
    """Планувальник автосинхронізації за інтервалом із config.yaml.

    Читає `runtime.auto_sync` та `runtime.auto_sync_interval_hours` на кожному
    тіку, тож зміни в config.yaml (у т.ч. збережені з веб-UI) застосовуються
    без перезапуску. Запускає прогін через наявний RunManager, якщо той вільний.
    """

    def __init__(self, config_path: str, run_manager: "RunManager",
                 logger: logging.Logger, tick: float = 5.0):
        self.config_path = config_path
        self.runner = run_manager
        self.logger = logger
        self._tick = max(1.0, float(tick))
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._tick_lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._enabled = False
        self._interval = AUTO_SYNC_DEFAULT_INTERVAL_HOURS * 3600
        self._anchor: float | None = None      # відлік до наступного запуску
        self._last_run: float | None = None
        self._was_running = False
        self._logged_error = False

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        try:
            self.refresh()
        except Exception as exc:  # noqa: BLE001
            self.logger.exception("Автосинхронізація: початковий тік: %s", exc)
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    def wake(self) -> None:
        """Негайно перечитати конфіг (напр. після збереження з веб-UI)."""
        self._wake.set()

    def refresh(self) -> None:
        """Синхронно перечитати конфіг (для обробника збереження налаштувань)."""
        with self._tick_lock:
            self._run_tick()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._wake.wait(self._tick)
            self._wake.clear()
            if self._stop.is_set():
                break
            try:
                self._tick_once()
            except Exception as exc:  # noqa: BLE001
                if not self._logged_error:
                    self.logger.exception("Автосинхронізація: помилка тіку: %s", exc)
                    self._logged_error = True

    def _tick_once(self) -> None:
        with self._tick_lock:
            self._run_tick()

    def _run_tick(self) -> None:
        # Читаємо без перевірки повноти: планувальнику достатньо runtime-полів,
        # а неповний конфіг не має ламати збереження налаштувань із веб-UI.
        cfg = load_config(self.config_path, validate=False)
        runtime = cfg.get("runtime") or {}
        enabled = bool(runtime.get("auto_sync"))
        hours = runtime.get("auto_sync_interval_hours")
        try:
            hours = int(hours) if hours is not None else AUTO_SYNC_DEFAULT_INTERVAL_HOURS
        except (TypeError, ValueError):
            hours = AUTO_SYNC_DEFAULT_INTERVAL_HOURS
        hours = max(AUTO_SYNC_MIN_INTERVAL_HOURS, hours)
        interval = hours * 3600
        now = time.time()

        if self.runner.running:
            with self._lock:
                self._interval = interval
                if enabled and not self._enabled:
                    self._enabled = True
                    self._anchor = now
                elif not enabled:
                    self._enabled = False
                    self._anchor = None
                self._was_running = True
            return

        with self._lock:
            self._interval = interval
            if enabled and not self._enabled:
                self._enabled = True
                self._anchor = now
            elif not enabled:
                self._enabled = False
                self._anchor = None
            if self._was_running:
                # Прогін щойно завершився — чекаємо повний інтервал.
                self._was_running = False
                self._anchor = now if self._enabled else None
                return
            anchor = self._anchor
            enabled = self._enabled

        if enabled and anchor is not None and now - anchor >= interval:
            dry_run = bool(runtime.get("dry_run"))
            if self.runner.start(dry_run=dry_run):
                started = time.time()
                with self._lock:
                    self._anchor = started
                    self._last_run = started
                self.logger.info(
                    "Автосинхронізація: старт прогону (dry_run=%s, інтервал %d год)",
                    dry_run, hours,
                )

    def status(self) -> dict:
        with self._lock:
            now = time.time()
            next_at = None
            seconds_to_next = None
            if self._enabled and self._anchor is not None:
                next_at = self._anchor + self._interval
                seconds_to_next = max(0, int(round(next_at - now)))
            return {
                "enabled": self._enabled,
                "interval_hours": round(self._interval / 3600, 2),
                "interval_sec": self._interval,
                "last_run": self._last_run,
                "next_run": next_at,
                "seconds_to_next": seconds_to_next,
            }


class JobManager:
    """Запускає довільні задачі у фоні та зберігає їх результат за id."""

    def __init__(self, capacity: int = 100):
        self._jobs: dict[str, dict] = {}
        self._order: list[str] = []
        self._capacity = capacity
        self._lock = threading.Lock()

    def submit(self, fn, *args, **kwargs) -> str:
        job_id = uuid.uuid4().hex
        with self._lock:
            self._jobs[job_id] = {
                "id": job_id,
                "status": "running",
                "created": time.time(),
                "finished": None,
                "result": None,
                "error": None,
            }
            self._order.append(job_id)
            while len(self._order) > self._capacity:
                self._jobs.pop(self._order.pop(0), None)

        def _worker() -> None:
            try:
                result = fn(*args, **kwargs)
                with self._lock:
                    job = self._jobs.get(job_id)
                    if job is not None:
                        job.update(status="done", result=result)
            except Exception as exc:  # noqa: BLE001
                with self._lock:
                    job = self._jobs.get(job_id)
                    if job is not None:
                        job.update(status="error", error=str(exc))
            finally:
                with self._lock:
                    job = self._jobs.get(job_id)
                    if job is not None:
                        job["finished"] = time.time()

        threading.Thread(target=_worker, daemon=True).start()
        return job_id

    def get(self, job_id: str) -> dict | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None
