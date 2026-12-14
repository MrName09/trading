"""Rulează pașii de ingestie în ordine: EDGAR → prețuri → știri → alerte.

Fiecare pas este izolat: dacă unul eșuează, ceilalți rulează în continuare, iar eroarea este
înregistrată în data/job_runs.json. Codul de ieșire este 1 doar dacă TOȚI pașii de ingestie au eșuat.

Exemple:
    python -m scripts.run_pipeline                       # toți pașii
    python -m scripts.run_pipeline --steps edgar --backfill-days 7
    python -m scripts.run_pipeline --steps prices --test-tickers
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.common import alerts  # noqa: E402
from src.common.config import load_settings  # noqa: E402
from src.common.jobs import load_runs, setup_logging  # noqa: E402
from src.ingest import edgar, news, prices  # noqa: E402

ALL_STEPS = ["edgar", "prices", "news", "alerts"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--steps", default=",".join(ALL_STEPS), help="pași separați prin virgulă")
    parser.add_argument("--backfill-days", type=int, default=None)
    parser.add_argument("--test-tickers", action="store_true")
    parser.add_argument("--no-notify", action="store_true")
    args = parser.parse_args(argv)
    setup_logging()
    steps = [s.strip() for s in args.steps.split(",") if s.strip()]
    unknown = set(steps) - set(ALL_STEPS)
    if unknown:
        parser.error(f"pași necunoscuți: {sorted(unknown)}")

    before = len(load_runs())
    if "edgar" in steps:
        edgar.run_job(args.backfill_days)
    if "prices" in steps:
        prices.run_job(load_settings()["prices"]["test_tickers"] if args.test_tickers else None)
    if "news" in steps:
        news.run_job()
    if "alerts" in steps:
        alerts.run_job(notify=not args.no_notify)

    runs = load_runs()[before:] if before < 500 else load_runs()[-len(steps):]
    ingest = [r for r in runs if r["job"] in ("edgar", "prices", "news")]
    print("\nRezumat:")
    for r in runs:
        print(f"  {r['job']:<7} {r['status']:<8} {r['duration_s']:>6}s  {r['message']}")
    if ingest and all(r["status"] == "error" for r in ingest):
        print("Toți pașii de ingestie au eșuat.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
