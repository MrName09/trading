"""Rulează pașii de ingestie în ordine: EDGAR → prețuri → știri → alerte.

Fiecare pas este izolat: dacă unul eșuează, ceilalți rulează în continuare, iar eroarea este
înregistrată în data/job_runs.json. Codul de ieșire este 1 doar dacă TOȚI pașii de ingestie au eșuat.

Aliasuri pentru --steps:
    all   = toți pașii (implicit)
    deals = pașii legați de tranzacțiile urmărite (fără EDGAR general și fără RSS)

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
from src.common.storage import iso  # noqa: E402
from src.ingest import deal_filings, deal_news, downside, drafts, edgar, milestones, news, prices  # noqa: E402

ALL_STEPS = ["edgar", "deal_filings", "drafts", "prices", "downside", "news", "deal_news", "calendar", "alerts"]
ALIASES = {
    "all": ALL_STEPS,
    "deals": ["deal_filings", "drafts", "prices", "downside", "deal_news", "calendar", "alerts"],
}
INGEST_STEPS = {"edgar", "prices", "news"}


def expand_steps(raw: str) -> list[str]:
    steps: list[str] = []
    for part in [s.strip() for s in raw.split(",") if s.strip()]:
        for step in ALIASES.get(part, [part]):
            if step not in steps:
                steps.append(step)
    return [s for s in ALL_STEPS if s in steps] + [s for s in steps if s not in ALL_STEPS]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--steps", default="all", help="pași separați prin virgulă sau un alias (all, deals)")
    parser.add_argument("--backfill-days", type=int, default=None)
    parser.add_argument("--test-tickers", action="store_true")
    parser.add_argument("--no-notify", action="store_true")
    args = parser.parse_args(argv)
    setup_logging()
    steps = expand_steps(args.steps)
    unknown = set(steps) - set(ALL_STEPS)
    if unknown:
        parser.error(f"pași necunoscuți: {sorted(unknown)}")

    t0 = iso()
    if "edgar" in steps:
        edgar.run_job(args.backfill_days)
    if "deal_filings" in steps:
        deal_filings.run_job()
    if "drafts" in steps:
        drafts.run_job()
    if "prices" in steps:
        prices.run_job(load_settings()["prices"]["test_tickers"] if args.test_tickers else None)
    if "downside" in steps:
        downside.run_job()
    if "news" in steps:
        news.run_job()
    if "deal_news" in steps:
        deal_news.run_job()
    if "calendar" in steps:
        milestones.run_job()
    if "alerts" in steps:
        alerts.run_job(notify=not args.no_notify)

    runs = [r for r in load_runs() if (r.get("started_at") or "") >= t0]
    ingest = [r for r in runs if r["job"] in INGEST_STEPS]
    print("\nRezumat:")
    for r in runs:
        print(f"  {r['job']:<13} {r['status']:<8} {r['duration_s']:>6}s  {r['message']}")
    if ingest and all(r["status"] == "error" for r in ingest):
        print("Toți pașii de ingestie au eșuat.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
