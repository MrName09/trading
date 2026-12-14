"""Generarea alertelor (data/alerts.json) și notificarea lor (GitHub Issues, opțional ntfy.sh).

Alertele sunt deduplicate printr-o cheie stabilă (`key`); o alertă cu aceeași cheie nu se repetă.
"""

from __future__ import annotations

import argparse
import hashlib
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from .config import data_dir, load_settings
from .deals import deal_key, deal_metrics, latest_prices, load_deals
from .jobs import JobRun, consecutive_failures, load_runs, setup_logging
from .storage import iso, parse_iso, read_items, read_json, write_json

log = logging.getLogger(__name__)
JOBS = ("edgar", "prices", "news")


def _alert(key: str, type_: str, severity: str, title: str, message: str, now: datetime,
           ticker: str | None = None, link: str | None = None, notify: list[str] | None = None,
           extra: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "id": hashlib.sha1(key.encode(), usedforsecurity=False).hexdigest()[:12],
        "key": key, "type": type_, "severity": severity, "title": title, "message": message,
        "ticker": ticker, "link": link, "created_at": iso(now),
        "notify": notify or [], "notified": {}, **(extra or {}),
    }


def build_alerts(ddir: Path, settings: dict[str, Any], state: dict[str, Any],
                 now: datetime | None = None) -> list[dict[str, Any]]:
    """Calculează alertele candidate (încă nededuplicate) și actualizează `state`."""
    now = now or datetime.now(UTC)
    cfg = settings["alerts"]
    tax = float(settings["tax"]["default_capital_gains_tax_pct"])
    out: list[dict[str, Any]] = []

    # 1. Candidați noi din EDGAR
    for c in read_items(ddir / "candidates.json", "candidates"):
        if c.get("status") != "new":
            continue
        notify = ["issue_digest", "ntfy"] if c.get("score", 0) >= cfg["issue_min_candidate_score"] else []
        name = c.get("company_name") or "?"
        tick = c.get("ticker")
        out.append(_alert(
            f"candidate:{c['accession']}", "candidate", "info",
            f"Candidat nou: {name}" + (f" ({tick})" if tick else ""),
            f"{c.get('form')} din {c.get('filed_date')}, scor {c.get('score')}; cuvinte: "
            + ", ".join(c.get("matched_keywords", [])[:6]),
            now, ticker=tick, link=c.get("url_index"), notify=notify,
            extra={"score": c.get("score"), "form": c.get("form")},
        ))

    # 2. Tranzacții active: spread, termene, prețuri
    deals, errors = load_deals(ddir)
    prices = latest_prices(ddir)
    spread_state = state.setdefault("spreads", {})
    for err in errors:
        out.append(_alert(f"deal_invalid:{err}", "deal_invalid", "warning", "Intrare invalidă în tranzacții",
                          err, now, notify=["ntfy"]))
    for d in deals:
        if d.get("status") not in ("active", "pending"):
            continue
        k, t = deal_key(d), d["target_ticker"]
        p = prices.get(t)
        if not p:
            out.append(_alert(f"no_price:{k}:{now.date()}", "no_price", "warning", f"Lipsește prețul pentru {t}",
                              "Jobul de prețuri nu a întors încă un preț pentru această tranzacție.", now, ticker=t))
            continue
        fetched = parse_iso(p.get("fetched_at"))
        if fetched and now - fetched > timedelta(hours=cfg["stale_prices_hours"]) and now.weekday() < 5:
            out.append(_alert(f"stale_price:{t}:{now.date()}", "stale_price", "warning", f"Preț vechi pentru {t}",
                              f"Ultimul preț este din {p.get('fetched_at')}.", now, ticker=t))
        m = deal_metrics(d, float(p["price"]), tax, now.date())
        if m is None:
            continue
        if "error" in m:
            if m.get("days", 1) <= 0:
                out.append(_alert(f"overdue:{k}:{d.get('expected_close_date')}", "overdue", "warning",
                                  f"{t}: data estimată de închidere a trecut",
                                  f"Data estimată {d.get('expected_close_date')} a trecut; actualizează "
                                  "statusul sau data în deals_manual.json.", now, ticker=t, notify=["ntfy"]))
            continue
        spread_pct = m["gross_spread"] * 100
        prev = spread_state.get(k)
        if cfg["spread_negative_alert"] and spread_pct < 0 and (prev is None or prev >= 0):
            out.append(_alert(f"spread_negative:{k}:{now.date()}", "spread_negative", "warning",
                              f"{t}: spread negativ ({spread_pct:.2f}%)",
                              "Prețul a depășit oferta – piața poate anticipa o ofertă mai mare sau datele sunt "
                              "greșite.", now, ticker=t, notify=["ntfy"]))
        if prev is not None and abs(spread_pct - prev) >= cfg["spread_change_alert_pct_points"]:
            out.append(_alert(f"spread_move:{k}:{iso(now)}", "spread_move", "warning",
                              f"{t}: spread modificat de la {prev:.2f}% la {spread_pct:.2f}%",
                              "Schimbare mare de spread – verifică știrile și filing-urile.", now, ticker=t,
                              notify=["ntfy"]))
            spread_state[k] = round(spread_pct, 4)
        elif prev is None:
            spread_state[k] = round(spread_pct, 4)
        if 0 < m["days"] <= cfg["closing_soon_days"]:
            out.append(_alert(f"closing_soon:{k}:{d.get('expected_close_date')}", "closing_soon", "info",
                              f"{t}: închidere estimată în {m['days']} zile", "", now, ticker=t))
        cc = p.get("cross_check")
        if cc and not cc.get("ok", True):
            out.append(_alert(f"price_mismatch:{t}:{now.date()}", "price_mismatch", "warning",
                              f"{t}: surse de preț diferite ({cc.get('diff_pct')}%)",
                              f"{p.get('source')}={p.get('price')} vs {cc.get('source')}={cc.get('price')}",
                              now, ticker=t))

    # 3. Știri M&A despre tickere urmărite
    watched = {d["target_ticker"] for d in deals if d.get("status") in ("active", "pending")}
    watched |= {c.get("ticker") for c in read_items(ddir / "candidates.json", "candidates") if c.get("ticker")}
    for n in read_items(ddir / "news.json", "items")[:300]:
        hits = sorted(set(n.get("tickers", [])) & watched)
        if n.get("ma") and hits:
            out.append(_alert(f"news:{n.get('id')}", "news", "info", f"Știre despre {', '.join(hits)}",
                              n.get("title", ""), now, ticker=hits[0], link=n.get("url")))

    # 4. Erori repetate ale joburilor
    runs = load_runs()
    for job in JOBS:
        streak = consecutive_failures(job, runs)
        if streak >= cfg["repeated_error_threshold"]:
            failed = [r for r in runs if r.get("job") == job][-streak:]
            first = failed[0]
            out.append(_alert(f"job_errors:{job}:{first.get('started_at')}", "job_errors", "error",
                              f"Jobul „{job}” a eșuat de {streak} ori la rând",
                              failed[-1].get("message", ""), now, notify=["issue_errors", "ntfy"],
                              extra={"job": job}))
    return out


def merge_alerts(existing: list[dict[str, Any]], new: list[dict[str, Any]], retention_days: int,
                 max_items: int, now: datetime) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    keys = {a["key"] for a in existing}
    added = [a for a in new if a["key"] not in keys]
    cutoff = now - timedelta(days=retention_days)
    allv = [a for a in existing + added if (parse_iso(a.get("created_at")) or now) >= cutoff]
    allv.sort(key=lambda a: a.get("created_at", ""), reverse=True)
    return allv[:max_items], added


def run_job(notify: bool = True) -> None:
    settings = load_settings()
    ddir = data_dir()
    path = ddir / "alerts.json"
    with JobRun("alerts") as job:
        now = datetime.now(UTC)
        prev = read_json(path, default={}) or {}
        state = prev.get("state", {})
        new = build_alerts(ddir, settings, state, now)
        merged, added = merge_alerts(prev.get("alerts", []), new, int(settings["alerts"]["retention_days"]),
                                     int(settings["alerts"]["max_items"]), now)
        job.stats["new_alerts"] = len(added)
        if notify and added:
            from .notify import dispatch  # import târziu: evită dependența în teste simple
            result = dispatch(added)
            job.stats["notify"] = result
            for w in result.get("warnings", []):
                job.warn(w)
        payload = {"schema_version": 1, "generated_at": iso(now), "state": state, "alerts": merged}
        write_json(path, payload)
        job.message = f"Alerte noi: {len(added)}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Generează alerte și trimite notificări")
    parser.add_argument("--no-notify", action="store_true")
    args = parser.parse_args()
    setup_logging()
    run_job(notify=not args.no_notify)


if __name__ == "__main__":
    main()
