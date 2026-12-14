"""Creează fișierele de date goale (dacă lipsesc). Nu suprascrie nimic existent.

    python scripts/init_data.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.common.config import data_dir  # noqa: E402
from src.common.storage import envelope, iso, write_json  # noqa: E402

FILES = {
    "candidates.json": lambda: envelope("candidates", []),
    "deals.json": lambda: envelope("deals", [], note="Rezervat pentru tranzacții confirmate automat "
                                                     "(etapa următoare). Momentan gol."),
    "deals_manual.json": lambda: {"schema_version": 1, "deals": []},
    "prices_latest.json": lambda: {"schema_version": 1, "generated_at": iso(), "prices": {}},
    "news.json": lambda: envelope("items", [], feeds={}),
    "alerts.json": lambda: {"schema_version": 1, "generated_at": iso(), "state": {}, "alerts": []},
    "job_runs.json": lambda: envelope("runs", []),
    "edgar_state.json": lambda: {"seen": {}, "indexes_done": [], "pending": {}},
    # Fișiere noi (F1–F7); se creează automat la prima rulare după actualizare
    "deal_drafts.json": lambda: envelope("drafts", [], processed={}),
    "deal_filings_state.json": lambda: {"schema_version": 1, "generated_at": iso(), "deals": {}},
    "downside_auto.json": lambda: {"schema_version": 1, "generated_at": iso(), "deals": {}},
    "milestones.json": lambda: envelope("items", []),
    "deal_news.json": lambda: {"schema_version": 1, "generated_at": iso(), "deals": {}, "finnhub_last": {}},
}


def main() -> None:
    ddir = data_dir()
    (ddir / "prices").mkdir(parents=True, exist_ok=True)
    keep = ddir / "prices" / ".gitkeep"
    if not keep.exists():
        keep.write_text("", encoding="utf-8")
    for name, factory in FILES.items():
        path = ddir / name
        if path.exists():
            print(f"există deja: {path}")
            continue
        write_json(path, factory())
        print(f"creat: {path}")


if __name__ == "__main__":
    main()
