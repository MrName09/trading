"""Generează datele DEMO (fictive) din site/demo/. Companiile și tickerele (DMO1…) NU există.

    python scripts/make_demo_data.py
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "site" / "demo"
NOW = datetime(2026, 12, 11, 21, 0, tzinfo=UTC)


def ts(hours_ago: float) -> str:
    return (NOW - timedelta(hours=hours_ago)).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def dump(name: str, payload: dict) -> None:
    payload = {"schema_version": 1, "demo": True, "generated_at": ts(0), **payload}
    (OUT / name).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    note = "DATE FICTIVE – companie inventată, doar pentru demonstrație"
    dump("deals.json", {"deals": [
        {"id": "DMO4-demo", "target_ticker": "DMO4", "target_name": "Exemplu Delta Corp. (fictivă)",
         "acquirer_name": "Cumpărător Omega Ltd. (fictiv)", "offer_price_cash": 18.0, "expected_dividends": 0,
         "demo_close_in_days": 75, "status": "pending", "filing_url": None, "notes": note, "demo": True},
    ]})
    dump("deals_manual.json", {"deals": [
        {"id": "DMO1-demo", "target_ticker": "DMO1", "target_name": "Exemplu Alfa Inc. (fictivă)",
         "acquirer_name": "Grupul Beta Holdings (fictiv)", "offer_price_cash": 100.0, "expected_dividends": 0,
         "downside_price": 70.0, "demo_close_in_days": 180, "status": "active", "filing_url": None,
         "notes": note, "demo": True},
        {"id": "DMO2-demo", "target_ticker": "DMO2", "target_name": "Exemplu Gamma Therapeutics (fictivă)",
         "acquirer_name": "Pharma Sigma (fictiv)", "offer_price_cash": 42.5, "expected_dividends": 0.25,
         "downside_price": 25.0, "demo_close_in_days": 95, "status": "active", "filing_url": None,
         "notes": note, "demo": True},
        {"id": "DMO3-demo", "target_ticker": "DMO3", "target_name": "Exemplu Epsilon Software (fictivă)",
         "acquirer_name": "Fond de investiții Zeta (fictiv)", "offer_price_cash": 31.0, "expected_dividends": 0,
         "downside_price": 22.0, "demo_close_in_days": 40, "status": "active", "filing_url": None,
         "notes": note + "; prețul a depășit oferta", "demo": True},
    ]})
    dump("prices_latest.json", {"prices": {
        "DMO1": {"ticker": "DMO1", "price": 95.0, "source": "demo", "quote_time": ts(1), "fetched_at": ts(0.5),
                 "cross_check": {"source": "demo-2", "price": 95.05, "diff_pct": 0.053, "ok": True}},
        "DMO2": {"ticker": "DMO2", "price": 40.1, "source": "demo", "quote_time": ts(1), "fetched_at": ts(0.5),
                 "cross_check": {"source": "demo-2", "price": 40.8, "diff_pct": 1.746, "ok": False}},
        "DMO3": {"ticker": "DMO3", "price": 31.4, "source": "demo", "quote_time": ts(1), "fetched_at": ts(0.5),
                 "cross_check": None},
        "DMO4": {"ticker": "DMO4", "price": 17.62, "source": "demo", "quote_time": ts(1), "fetched_at": ts(0.5),
                 "cross_check": None},
    }})
    snippet = ("UNITED STATES SECURITIES AND EXCHANGE COMMISSION Washington, D.C. 20549 FORM 8-K CURRENT REPORT "
               "[TEXT DEMO FICTIV] Item 1.01 Entry into a Material Definitive Agreement. On December 10, 2026, "
               "Exemplu Kappa Inc. entered into an Agreement and Plan of Merger ... each share will be converted "
               "into the right to receive $27.00 per share in cash, without interest ...")
    dump("candidates.json", {"candidates": [
        {"accession": "0000000000-26-000001", "form": "8-K", "filed_date": "2026-12-10",
         "company_name": "Exemplu Kappa Inc. (fictivă)", "cik": 1, "ticker": "DMO5", "all_tickers": ["DMO5"],
         "filer_name": "Exemplu Kappa Inc. (fictivă)", "filer_cik": 1, "filer_ticker": "DMO5", "items": ["1.01", "9.01"],
         "score": 10, "matched_keywords": ["agreement and plan of merger", "per share in cash", "in cash, without interest"],
         "snippet": snippet, "context": "…converted into the right to receive $27.00 per share in cash, without interest…",
         "url_index": "https://www.sec.gov/", "url_txt": "https://www.sec.gov/", "source": "demo",
         "found_at": ts(3), "status": "new", "demo": True},
        {"accession": "0000000000-26-000002", "form": "SC TO-T", "filed_date": "2026-12-09",
         "company_name": "Exemplu Lambda Devices (fictivă)", "cik": 2, "ticker": "DMO6", "all_tickers": ["DMO6"],
         "filer_name": "Achizitor Mu Corp. (fictiv)", "filer_cik": 3, "filer_ticker": None, "items": [],
         "score": 8, "matched_keywords": ["tender offer", "offer to purchase", "in cash, without interest"],
         "snippet": "[TEXT DEMO FICTIV] Offer to Purchase for Cash All Outstanding Shares ...",
         "context": "…Offer to Purchase for Cash all outstanding shares at $12.50 per share…",
         "url_index": "https://www.sec.gov/", "url_txt": "https://www.sec.gov/", "source": "demo",
         "found_at": ts(28), "status": "new", "demo": True},
        {"accession": "0000000000-26-000003", "form": "425", "filed_date": "2026-12-08",
         "company_name": "Exemplu Nu Bancorp (fictivă)", "cik": 4, "ticker": None, "all_tickers": [],
         "filer_name": "Exemplu Xi Financial (fictiv)", "filer_cik": 5, "filer_ticker": None, "items": [],
         "score": 4, "matched_keywords": ["merger agreement", "termination fee"],
         "snippet": "[TEXT DEMO FICTIV] Communication pursuant to Rule 425 ...", "context": "",
         "url_index": "https://www.sec.gov/", "url_txt": "https://www.sec.gov/", "source": "demo",
         "found_at": ts(50), "status": "new", "demo": True},
    ]})
    dump("news.json", {"feeds": {"demo-feed": "ok (4)"}, "items": [
        {"id": "demo1", "title": "[DEMO] Exemplu Kappa (NYSE: DMO5) semnează un acord de fuziune la 27$ pe acțiune",
         "url": "https://example.com/demo-1", "published": ts(4), "summary": "Știre fictivă pentru demonstrație.",
         "source": "demo-feed", "ma": True, "ma_keywords": ["merger"], "tickers": ["DMO5"], "demo": True},
        {"id": "demo2", "title": "[DEMO] Achizitor Mu lansează o ofertă publică pentru Exemplu Lambda (NASDAQ: DMO6)",
         "url": "https://example.com/demo-2", "published": ts(27), "summary": "Știre fictivă pentru demonstrație.",
         "source": "demo-feed", "ma": True, "ma_keywords": ["tender offer"], "tickers": ["DMO6"], "demo": True},
        {"id": "demo3", "title": "[DEMO] Exemplu Gamma (NASDAQ: DMO2) primește aprobarea autorităților",
         "url": "https://example.com/demo-3", "published": ts(30), "summary": "Știre fictivă pentru demonstrație.",
         "source": "demo-feed", "ma": True, "ma_keywords": ["acquisition"], "tickers": ["DMO2"], "demo": True},
        {"id": "demo4", "title": "[DEMO] Raport trimestrial fără legătură cu fuziuni",
         "url": "https://example.com/demo-4", "published": ts(40), "summary": "Știre fictivă pentru demonstrație.",
         "source": "demo-feed", "ma": False, "ma_keywords": [], "tickers": [], "demo": True},
    ]})
    dump("alerts.json", {"state": {}, "alerts": [
        {"id": "d1", "key": "demo:1", "type": "candidate", "severity": "info", "title": "Candidat nou: Exemplu Kappa Inc. (DMO5)",
         "message": "8-K din 2026-12-10, scor 10", "ticker": "DMO5", "link": "https://www.sec.gov/", "created_at": ts(3),
         "notify": ["issue_digest"], "notified": {"issue": 1}, "demo": True},
        {"id": "d2", "key": "demo:2", "type": "spread_negative", "severity": "warning", "title": "DMO3: spread negativ (-1,27%)",
         "message": "Prețul a depășit oferta – piața poate anticipa o ofertă mai mare.", "ticker": "DMO3", "link": None,
         "created_at": ts(5), "notify": [], "notified": {}, "demo": True},
        {"id": "d3", "key": "demo:3", "type": "price_mismatch", "severity": "warning", "title": "DMO2: surse de preț diferite (1,75%)",
         "message": "demo=40.1 vs demo-2=40.8", "ticker": "DMO2", "link": None, "created_at": ts(6),
         "notify": [], "notified": {}, "demo": True},
        {"id": "d4", "key": "demo:4", "type": "job_errors", "severity": "error", "title": "Jobul „news” a eșuat de 3 ori la rând",
         "message": "Toate sursele de știri au eșuat", "ticker": None, "link": None, "created_at": ts(70),
         "notify": ["issue_errors"], "notified": {"issue": 2}, "demo": True},
    ]})
    runs = []
    for i, h in enumerate([2.5, 2.0, 1.5, 1.0, 0.5]):
        runs += [
            {"job": "edgar", "started_at": ts(h), "finished_at": ts(h - 0.01), "duration_s": 21.4, "status": "ok",
             "message": f"{i % 2} candidați noi din {12 + i} filing-uri noi", "stats": {}, "warnings": [], "errors": []},
            {"job": "prices", "started_at": ts(h - 0.01), "finished_at": ts(h - 0.02), "duration_s": 4.2,
             "status": "warning", "message": "4/4 prețuri", "stats": {},
             "warnings": ["DMO2: demo=40.1000 vs demo-2=40.8000 (diferență 1.75% > 1.0%)"], "errors": []},
            {"job": "news", "started_at": ts(h - 0.02), "finished_at": ts(h - 0.03), "duration_s": 6.8, "status": "ok",
             "message": "3 știri noi (4 în total)", "stats": {}, "warnings": [], "errors": []},
            {"job": "alerts", "started_at": ts(h - 0.03), "finished_at": ts(h - 0.031), "duration_s": 0.3, "status": "ok",
             "message": "Alerte noi: 1", "stats": {}, "warnings": [], "errors": []},
        ]
    dump("job_runs.json", {"runs": runs})
    print(f"Date demo scrise în {OUT}")


if __name__ == "__main__":
    main()
