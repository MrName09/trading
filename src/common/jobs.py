"""Evidența rulărilor (data/job_runs.json, ultimele 500) și configurarea logării."""

from __future__ import annotations

import logging
import sys
import time
import traceback
from pathlib import Path
from typing import Any

from .config import data_dir
from .storage import envelope, iso, read_items, write_json

MAX_RUNS = 500
log = logging.getLogger(__name__)


def setup_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(
        level=level,
        stream=sys.stdout,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
        force=True,
    )
    # httpx loghează URL-uri complete (cu parametri) la INFO; le ascundem ca să nu apară chei în loguri.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def runs_path() -> Path:
    return data_dir() / "job_runs.json"


def load_runs() -> list[dict[str, Any]]:
    return read_items(runs_path(), "runs")


def save_run(run: dict[str, Any]) -> None:
    runs = load_runs()
    runs.append(run)
    runs = runs[-MAX_RUNS:]
    write_json(runs_path(), envelope("runs", runs))


def consecutive_failures(job: str, runs: list[dict[str, Any]] | None = None) -> int:
    count = 0
    for run in reversed(runs if runs is not None else load_runs()):
        if run.get("job") != job:
            continue
        if run.get("status") == "error":
            count += 1
        else:
            break
    return count


class JobRun:
    """Context manager: măsoară durata, prinde excepțiile și salvează rularea.

    Folosire:
        with JobRun("prices") as job:
            job.stats["tickers"] = 10
            job.warn("Diferență de preț ...")
    O excepție este înregistrată ca status "error" și NU se propagă (celelalte joburi continuă).
    """

    def __init__(self, job: str, persist: bool = True):
        self.job = job
        self.persist = persist
        self.stats: dict[str, Any] = {}
        self.warnings: list[str] = []
        self.errors: list[str] = []
        self.status = "ok"
        self.message = ""
        self._t0 = 0.0
        self.started_at = ""

    def warn(self, message: str) -> None:
        log.warning("[%s] %s", self.job, message)
        self.warnings.append(message)

    def error(self, message: str) -> None:
        log.error("[%s] %s", self.job, message)
        self.errors.append(message)

    def __enter__(self) -> JobRun:
        self._t0 = time.monotonic()
        self.started_at = iso()
        log.info("=== Pornesc jobul %s ===", self.job)
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        if exc is not None:
            self.errors.append(f"{exc_type.__name__}: {exc}")
            log.error("[%s] eșec: %s\n%s", self.job, exc, "".join(traceback.format_tb(tb)[-3:]))
        if self.errors:
            self.status = "error"
        elif self.warnings:
            self.status = "warning"
        if not self.message:
            self.message = self.errors[0] if self.errors else ("avertismente" if self.warnings else "ok")
        record = {
            "job": self.job,
            "started_at": self.started_at,
            "finished_at": iso(),
            "duration_s": round(time.monotonic() - self._t0, 2),
            "status": self.status,
            "message": self.message[:500],
            "stats": self.stats,
            "warnings": [w[:300] for w in self.warnings[:50]],
            "errors": [e[:500] for e in self.errors[:20]],
        }
        if self.persist:
            save_run(record)
        log.info("=== Jobul %s s-a terminat: %s (%.1fs) ===", self.job, self.status, record["duration_s"])
        return True  # înghițim excepția: un job căzut nu oprește restul
