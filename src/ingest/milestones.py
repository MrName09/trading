"""F3 – calendarul de repere (data/milestones.json) pentru tranzacțiile urmărite.

Surse, în ordinea încrederii:
  * reperele manuale din deals_manual.json (câmpul opțional `milestones`) și `expected_close_date`;
  * reperele extrase din filing-uri (deal_drafts.json, legate de tranzacție prin deal_id).
Pentru fiecare tip de reper se păstrează valorile din cel mai recent filing care îl menționează.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from src.common.config import data_dir
from src.common.deals import active_deals, deal_key
from src.common.jobs import JobRun
from src.common.storage import envelope, read_items, write_json
from src.ingest.extract import MILESTONE_LABELS


def build_items(deals: list[dict[str, Any]], drafts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    by_deal: dict[str, list[dict[str, Any]]] = {}
    for d in drafts:
        if d.get("deal_id"):
            by_deal.setdefault(d["deal_id"], []).append(d)
    for deal in deals:
        k = deal_key(deal)
        base = {"deal_id": k, "ticker": deal["target_ticker"], "target_name": deal.get("target_name")}
        if deal.get("expected_close_date"):
            items.append({**base, "type": "expected_close", "label": "Închiderea estimată (din deals_manual.json)",
                          "date": deal["expected_close_date"], "source": "manual", "confidence": "manual",
                          "verify": False, "snippet": None, "url": deal.get("filing_url")})
        for m in deal.get("milestones") or []:
            items.append({**base, "type": m["type"], "label": m.get("label") or MILESTONE_LABELS.get(m["type"]),
                          "date": m["date"], "source": "manual", "confidence": "manual", "verify": False,
                          "snippet": m.get("notes"), "url": m.get("url")})
        taken: set[str] = set()
        for dr in sorted(by_deal.get(k, []), key=lambda x: (x.get("filed_date") or "", x["accession"]), reverse=True):
            extracted = list(dr.get("milestones") or [])
            prop = dr.get("proposed_close_date") or {}
            if prop.get("value"):
                extracted.append({**prop, "type": "expected_close", "date": prop["value"],
                                  "label": "Închiderea estimată (din filing): " + str(
                                      (dr.get("closing_period") or {}).get("value") or "")})
            types_here = set()
            for m in extracted:
                if m["type"] in taken:
                    continue
                types_here.add(m["type"])
                items.append({**base, "type": m["type"], "label": m.get("label") or MILESTONE_LABELS.get(m["type"]),
                              "date": m.get("date"), "source": "filing", "confidence": m.get("confidence"),
                              "verify": True, "snippet": m.get("snippet"), "url": m.get("url") or dr.get("url_index"),
                              "accession": dr["accession"], "form": dr.get("form"), "filed_date": dr.get("filed_date"),
                              "note": m.get("note")})
            taken |= types_here
    items.sort(key=lambda i: (i.get("date") or "9999-99-99", i["ticker"], i["type"]))
    return items


def run_job(today: date | None = None) -> None:
    ddir = data_dir()
    with JobRun("calendar") as job:
        today = today or datetime.now(UTC).date()
        items = build_items(active_deals(ddir), read_items(ddir / "deal_drafts.json", "drafts"))
        upcoming = [i for i in items if i.get("date") and 0 <= (date.fromisoformat(i["date"]) - today).days <= 30]
        write_json(ddir / "milestones.json", envelope("items", items))
        job.stats.update({"items": len(items), "next_30_days": len(upcoming)})
        job.message = f"Repere: {len(items)} ({len(upcoming)} în următoarele 30 de zile)"
