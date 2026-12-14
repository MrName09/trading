"""F2 – filing-uri noi și amendamente pentru tranzacțiile urmărite → data/deal_filings_state.json.

Pentru fiecare tranzacție activă/în așteptare din deals_manual.json:
  * CIK-ul se rezolvă din ticker cu fișierul oficial SEC (păstrat apoi în stare, deci o singură dată);
  * se citește lista oficială de filing-uri recente (data.sec.gov/submissions) – 1 cerere pe tranzacție;
  * se adaugă și candidații EDGAR deja găsiți pentru aceeași companie (ex. SC TO-T depus de cumpărător);
  * prima verificare doar „memorează” filing-urile existente (fără alerte) și pune în coadă cel mai recent
    document relevant pentru extragerea F1; la rulările următoare, filing-urile noi sunt marcate „nou”,
    amendamentele (/A) explicit, iar cele relevante sunt puse în coada de re-extragere (F1).
Nu modifică niciodată deals_manual.json.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from src.common.config import data_dir, load_settings, sec_user_agent
from src.common.deals import active_deals, deal_key
from src.common.http import HttpClient, HttpError
from src.common.jobs import JobRun
from src.common.storage import iso, parse_iso, read_items, read_json, write_json
from src.ingest.edgar import SEC, TickerMap, filing_index_url, load_ticker_map

log = logging.getLogger(__name__)
SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik:010d}.json"


def normalize_form(form: str) -> str:
    f = (form or "").upper().strip()
    f = f.replace("SCHEDULE ", "SC ").replace("13E-3", "13E3").replace("14D-9", "14D9")
    return f


def parse_submissions(payload: dict[str, Any]) -> list[dict[str, Any]]:
    recent = (payload.get("filings") or {}).get("recent") or {}
    accs = recent.get("accessionNumber") or []
    out = []
    for i, acc in enumerate(accs):
        def col(name: str, i: int = i) -> Any:
            values = recent.get(name) or []
            return values[i] if i < len(values) else None
        items = [x.strip() for x in str(col("items") or "").split(",") if x.strip()]
        out.append({"accession": acc, "form": normalize_form(col("form") or ""), "filed_date": col("filingDate"),
                    "items": items, "primary_document": col("primaryDocument")})
    return out


def is_relevant(f: dict[str, Any], cfg: dict[str, Any]) -> bool:
    form = f["form"]
    if form in ("8-K", "8-K/A"):
        return bool(set(f.get("items") or []) & set(cfg["eight_k_items"])) or not f.get("items")
    return form in set(cfg["forms"]) or form in set(cfg["completion_forms"])


def wants_extraction(f: dict[str, Any], cfg: dict[str, Any]) -> bool:
    form = f["form"]
    if form in ("8-K", "8-K/A"):
        return bool(set(f.get("items") or []) & {"1.01", "8.01"})
    return form in set(cfg["extract_forms"])


def is_completion(f: dict[str, Any], cfg: dict[str, Any]) -> bool:
    if f["form"] in set(cfg["completion_forms"]):
        return True
    return f["form"] == "8-K" and bool(set(f.get("items") or []) & {"2.01", "5.01"})


def queue_item(f: dict[str, Any], cik: int, deal: dict[str, Any]) -> dict[str, Any]:
    return {"accession": f["accession"], "form": f["form"], "filed_date": f.get("filed_date"),
            "items": f.get("items") or [], "cik": cik, "ticker": deal["target_ticker"],
            "company_name": deal.get("target_name"), "deal_id": deal_key(deal),
            "url_index": filing_index_url(cik, f["accession"]),
            "url_txt": f"{SEC}/Archives/edgar/data/{int(cik)}/{f['accession']}.txt"}


def check_deal(deal: dict[str, Any], st: dict[str, Any], filings: list[dict[str, Any]], cfg: dict[str, Any],
               now: datetime) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Actualizează starea unei tranzacții; întoarce (stare, elemente noi pentru coada de extragere)."""
    cik = st["cik"]
    seen = set(st.get("seen", []))
    baseline = not st.get("baseline_at")
    rel = [f for f in filings if is_relevant(f, cfg)]
    rel.sort(key=lambda f: (f.get("filed_date") or "", f["accession"]), reverse=True)
    known = {f["accession"]: f for f in st.get("filings", [])}
    queue: list[dict[str, Any]] = []
    for f in rel:
        if f["accession"] in seen:
            continue
        entry = {**f, "url_index": filing_index_url(cik, f["accession"]),
                 "is_amendment": f["form"].endswith("/A"), "is_new": not baseline, "first_seen_at": iso(now),
                 "completion": is_completion(f, cfg), "extract": wants_extraction(f, cfg)}
        known[f["accession"]] = entry
        seen.add(f["accession"])
        if not baseline and entry["extract"]:
            queue.append(queue_item(f, cik, deal))
    if baseline:
        st["baseline_at"] = iso(now)
        latest = next((f for f in rel if wants_extraction(f, cfg)), None)
        if latest:
            queue.append(queue_item(latest, cik, deal))
    keep = sorted(known.values(), key=lambda f: (f.get("filed_date") or "", f["accession"]), reverse=True)
    st["filings"] = keep[: int(cfg["keep_filings"])]
    st["seen"] = sorted(seen)[-800:]
    st["checked_at"] = iso(now)
    done = next((f for f in keep if f.get("completion")), None)
    st["completion"] = {k: done[k] for k in ("accession", "form", "filed_date", "url_index")} if done else None
    cutoff = now - timedelta(days=int(cfg["new_badge_days"]))
    news = [f for f in keep if f.get("is_new") and (parse_iso(f.get("first_seen_at")) or now) >= cutoff]
    st["latest_new"] = news[0] if news else None
    return st, queue


def run_job(client: HttpClient | None = None, now: datetime | None = None) -> None:
    settings = load_settings()
    cfg = settings["deal_filings"]
    ddir = data_dir()
    path = ddir / "deal_filings_state.json"
    with JobRun("deal_filings") as job:
        now = now or datetime.now(UTC)
        state = read_json(path, default=None) or {"schema_version": 1, "deals": {}}
        state.setdefault("deals", {})
        queue: list[dict[str, Any]] = list(state.get("extract_queue", []))
        deals = active_deals(ddir)
        job.stats["deals"] = len(deals)
        if not deals:
            job.message = "Nicio tranzacție urmărită"
            write_json(path, {**state, "generated_at": iso(now)})
            return
        ua = sec_user_agent()
        own = client is None
        client = client or HttpClient(ua, rate_per_second=float(settings["edgar"]["max_requests_per_second"]))
        try:
            tmap: TickerMap | None = None
            cands = read_items(ddir / "candidates.json", "candidates")
            new_total = 0
            for deal in deals:
                k = deal_key(deal)
                st = state["deals"].setdefault(k, {})
                st["ticker"] = deal["target_ticker"]
                if not st.get("cik") or st.get("cik_ticker") != deal["target_ticker"]:
                    if tmap is None:
                        try:
                            tmap = load_ticker_map(client, ddir / "cache")
                        except (HttpError, ValueError) as exc:
                            job.warn(f"Fișierul CIK→ticker indisponibil: {exc}")
                            tmap = TickerMap()
                    cik = next((c for c, ts in tmap.mapping.items() if deal["target_ticker"] in ts), None)
                    if not cik:
                        job.warn(f"{deal['target_ticker']}: CIK negăsit pentru ticker")
                        continue
                    st.update({"cik": cik, "cik_ticker": deal["target_ticker"], "cik_source": "company_tickers.json"})
                try:
                    body = client.get_ok(SUBMISSIONS.format(cik=int(st["cik"])))
                    filings = parse_submissions(json.loads(body))
                except (HttpError, ValueError) as exc:
                    job.warn(f"{deal['target_ticker']}: lista de filing-uri indisponibilă: {exc}")
                    continue
                for c in cands:   # filing-uri depuse de alții despre țintă (ex. SC TO-T de la cumpărător)
                    if (c.get("cik") and int(c["cik"]) == int(st["cik"])) or c.get("ticker") == deal["target_ticker"]:
                        filings.append({"accession": c["accession"], "form": normalize_form(c.get("form", "")),
                                        "filed_date": c.get("filed_date"), "items": c.get("items") or []})
                before = len(st.get("seen", []))
                st, q = check_deal(deal, st, filings, cfg, now)
                state["deals"][k] = st
                if before:
                    new_total += len(st.get("seen", [])) - before
                queue.extend(q)
            uniq: dict[str, dict[str, Any]] = {}
            for q in queue:
                uniq.setdefault(q["accession"], q)
            state["extract_queue"] = list(uniq.values())[-50:]
            state.update({"schema_version": 1, "generated_at": iso(now)})
            write_json(path, state)
            job.stats.update({"new_filings": new_total, "queued_for_extraction": len(state["extract_queue"]),
                              "requests": client.request_count})
            job.message = f"Filing-uri noi la tranzacțiile urmărite: {new_total}"
        finally:
            if own:
                client.close()


def load_state(ddir=None) -> dict[str, Any]:
    return ((read_json((ddir or data_dir()) / "deal_filings_state.json", default={}) or {}).get("deals", {}))
