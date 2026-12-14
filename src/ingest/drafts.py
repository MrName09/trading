"""F1 – draft-uri de ofertă extrase automat → data/deal_drafts.json (și reperele F3 din aceleași documente).

Ce se descarcă (și numai o dată):
  * candidații EDGAR cu scor ≥ extraction.min_candidate_score, pentru formularele din extraction.forms;
  * filing-urile tranzacțiilor urmărite puse în coadă de F2 (deal_filings_state.json → extract_queue).
Fiecare accession procesat este ținut minte în `processed`; documentele descărcate sunt păstrate și
într-un cache local (data/cache/docs, ignorat de git). Plafon de mărime și de documente pe rulare.

Nimic de aici nu ajunge automat în deals_manual.json: draftul este doar o propunere „de verificat”.
"""

from __future__ import annotations

import gzip
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from src.common.config import data_dir, load_settings, sec_user_agent
from src.common.deals import active_deals, deal_key
from src.common.http import HttpClient, HttpError
from src.common.jobs import JobRun
from src.common.storage import envelope, iso, parse_iso, read_items, read_json, write_json
from src.ingest import extract as X
from src.ingest.edgar import extract_document_text

log = logging.getLogger(__name__)


def doc_cache_path(ddir: Path, accession: str) -> Path:
    return ddir / "cache" / "docs" / f"{accession}.txt.gz"


def fetch_filing(client: HttpClient, ddir: Path, accession: str, url_txt: str, max_bytes: int) -> str:
    """Descarcă (parțial, până la max_bytes) sau citește din cache fișierul de depunere."""
    cache = doc_cache_path(ddir, accession)
    if cache.exists():
        return gzip.decompress(cache.read_bytes()).decode("utf-8", "replace")
    body = client.get_ok(url_txt, max_bytes=max_bytes)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(gzip.compress(body))
    return body.decode("utf-8", "replace")


def text_for_extraction(raw: str, form: str, exhibit_prefixes: list[str]) -> str:
    docs = X.split_documents(raw)
    if not docs:                       # fișier fără marcaje <DOCUMENT> (ex. HTML simplu)
        return extract_document_text(raw)
    chosen = X.select_documents(docs, form.split("/")[0], exhibit_prefixes)
    return " \n ".join(extract_document_text(body) for _, body in chosen)


def compare_with_deal(draft: dict[str, Any], deal: dict[str, Any], tolerance_days: int) -> dict[str, Any]:
    """Compară prețul/data extrase cu deals_manual.json (doar valorile cu încredere mare/medie)."""
    out: dict[str, Any] = {"status": "ok", "differences": []}
    price = draft["offer_price_cash"]
    if price["value"] is not None and price["confidence"] in ("mare", "mediu"):
        manual = deal.get("offer_price_cash")
        match = manual is not None and abs(float(manual) - float(price["value"])) < 0.005
        out["price"] = {"manual": manual, "extracted": price["value"], "match": match}
        if not match:
            out["differences"].append("price")
    prop = draft["proposed_close_date"]
    if prop["value"] and prop["confidence"] in ("mare", "mediu") and deal.get("expected_close_date"):
        delta = abs((datetime.fromisoformat(prop["value"]) -
                     datetime.fromisoformat(deal["expected_close_date"])).days)
        match = delta <= tolerance_days
        out["close_date"] = {"manual": deal["expected_close_date"], "extracted": prop["value"], "match": match,
                             "period_text": draft["closing_period"]["value"]}
        if not match:
            out["differences"].append("close_date")
    if out["differences"]:
        out["status"] = "mismatch"
    return out


def match_deal(meta: dict[str, Any], deals: list[dict[str, Any]], ciks: dict[str, int]) -> dict[str, Any] | None:
    for d in deals:
        if meta.get("deal_id") and deal_key(d) == meta["deal_id"]:
            return d
    for d in deals:
        if meta.get("ticker") and d["target_ticker"] == str(meta["ticker"]).upper():
            return d
        cik = ciks.get(deal_key(d))
        if cik and meta.get("cik") and int(meta["cik"]) == int(cik):
            return d
    return None


def gather_work(ddir: Path, cfg: dict[str, Any], processed: dict[str, Any]) -> list[dict[str, Any]]:
    """Lista de documente de procesat: întâi coada F2 (tranzacții urmărite), apoi candidații."""
    work: list[dict[str, Any]] = []
    state = read_json(ddir / "deal_filings_state.json", default={}) or {}
    for item in state.get("extract_queue", []):
        work.append({**item, "origin": "tracked_deal"})
    forms = set(cfg["forms"])
    cands = read_items(ddir / "candidates.json", "candidates")
    cands.sort(key=lambda c: c.get("filed_date") or "", reverse=True)
    for c in cands:
        if c.get("form") in forms and int(c.get("score") or 0) >= int(cfg["min_candidate_score"]):
            work.append({**c, "origin": "candidate"})
    seen: set[str] = set()
    out = []
    for w in work:
        acc = w.get("accession")
        p = processed.get(acc) or {}
        if not acc or acc in seen or p.get("status") == "ok":
            continue
        if p.get("status") == "error" and int(p.get("attempts", 0)) >= int(cfg["max_attempts"]):
            continue
        seen.add(acc)
        out.append(w)
    return out


def run_job(client: HttpClient | None = None) -> None:
    settings = load_settings()
    cfg = settings["extraction"]
    tol = int(cfg.get("compare_date_tolerance_days", 0))
    ddir = data_dir()
    path = ddir / "deal_drafts.json"
    with JobRun("drafts") as job:
        prev = read_json(path, default={}) or {}
        processed: dict[str, Any] = prev.get("processed", {})
        drafts = {d["accession"]: d for d in prev.get("drafts", [])}
        deals = active_deals(ddir)
        ciks = {k: v.get("cik") for k, v in
                ((read_json(ddir / "deal_filings_state.json", default={}) or {}).get("deals", {})).items()}
        work = gather_work(ddir, cfg, processed)
        job.stats["pending"] = len(work)
        work = work[: int(cfg["max_docs_per_run"])]
        if work:
            ua = sec_user_agent()
            own = client is None
            client = client or HttpClient(ua, rate_per_second=float(settings["edgar"]["max_requests_per_second"]))
            try:
                for w in work:
                    acc = w["accession"]
                    try:
                        raw = fetch_filing(client, ddir, acc, w["url_txt"], int(cfg["max_doc_bytes"]))
                    except HttpError as exc:
                        attempts = int((processed.get(acc) or {}).get("attempts", 0)) + 1
                        processed[acc] = {"status": "error", "attempts": attempts, "at": iso(), "error": str(exc)[:200]}
                        job.warn(f"Nu am putut descărca {acc} (încercarea {attempts}): {exc}")
                        continue
                    text = text_for_extraction(raw, w.get("form", ""), cfg["exhibit_prefixes"])
                    draft = X.build_draft(text, w)
                    deal = match_deal(w, deals, ciks)
                    draft.update({
                        "accession": acc, "form": w.get("form"), "filed_date": w.get("filed_date"),
                        "url_index": w.get("url_index"), "url_txt": w.get("url_txt"), "origin": w["origin"],
                        "cik": w.get("cik"), "deal_id": deal_key(deal) if deal else None,
                        "is_amendment": str(w.get("form", "")).endswith("/A"),
                        "truncated": len(raw.encode("utf-8", "ignore")) >= int(cfg["max_doc_bytes"]) - 16,
                        "created_at": iso(),
                    })
                    if deal:
                        draft["comparison"] = compare_with_deal(draft, deal, tol)
                    drafts[acc] = draft
                    processed[acc] = {"status": "ok", "at": iso()}
            finally:
                if own:
                    client.close()
        # coada F2 se golește pentru ce s-a procesat
        state_path = ddir / "deal_filings_state.json"
        state = read_json(state_path, default=None)
        if state and state.get("extract_queue"):
            state["extract_queue"] = [q for q in state["extract_queue"]
                                      if (processed.get(q["accession"]) or {}).get("status") != "ok"
                                      and int((processed.get(q["accession"]) or {}).get("attempts", 0))
                                      < int(cfg["max_attempts"])]
            write_json(state_path, state)
        cutoff = datetime.now(UTC) - timedelta(days=int(cfg["retention_days"]))
        keep = [d for d in drafts.values()
                if d.get("deal_id") or (parse_iso(d.get("created_at")) or cutoff) >= cutoff]
        keep.sort(key=lambda d: (d.get("filed_date") or "", d["accession"]), reverse=True)
        processed = {a: p for a, p in processed.items()
                     if (parse_iso(p.get("at")) or cutoff) >= cutoff - timedelta(days=30)}
        write_json(path, envelope("drafts", keep[:400], processed=processed,
                                  extractor_version=X.EXTRACTOR_VERSION))
        new = [d for d in drafts.values() if d.get("created_at", "") >= job.started_at]
        job.stats.update({"processed_now": len(new), "drafts_total": len(keep),
                          "mismatches": sum(1 for d in new if (d.get("comparison") or {}).get("status") == "mismatch"),
                          "requests": client.request_count if client else 0})
        job.message = f"Draft-uri noi: {len(new)} (în așteptare: {max(0, job.stats['pending'] - len(work))})"
