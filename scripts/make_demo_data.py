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
         "source": "demo-feed", "ma": True, "ma_keywords": ["tender offer"], "tickers": ["DMO6"], "demo": True,
         "risk_tags": [{"category": "competing", "label": "Ofertă concurentă", "severity": "medium", "keyword": "competing offer"}]},
        {"id": "demo3", "title": "[DEMO] Exemplu Gamma (NASDAQ: DMO2) primește aprobarea autorităților",
         "url": "https://example.com/demo-3", "published": ts(30), "summary": "Știre fictivă pentru demonstrație.",
         "source": "demo-feed", "ma": True, "ma_keywords": ["acquisition"], "tickers": ["DMO2"], "demo": True,
         "risk_tags": [{"category": "positive", "label": "Semnale pozitive", "severity": "positive", "keyword": "approval received"}]},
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

    # ---- Fișiere noi (F1–F7), tot fictive
    def fld(value, conf="mare", snip=None, note=None):
        return {"value": value, "snippet": snip, "confidence": conf, "verify": True, "url": "https://www.sec.gov/", "note": note}

    kappa_snip = "...converted into the right to receive $27.00 per share in cash, without interest [TEXT DEMO FICTIV]"
    dump("deal_drafts.json", {"processed": {}, "extractor_version": 1, "drafts": [
        {"accession": "0000000000-26-000001", "form": "8-K", "filed_date": "2026-12-10", "origin": "candidate",
         "url_index": "https://www.sec.gov/", "deal_id": None, "is_amendment": False, "status": "de verificat",
         "target_name": fld("Exemplu Kappa Inc. (fictivă)"), "target_ticker": fld("DMO5"),
         "acquirer_name": fld("Cumpărător Rho Partners (fictiv)", "mediu"), "financing": fld(None, "mic"),
         "offer_price_cash": fld(27.0, "mare", kappa_snip), "consideration_type": fld("cash", "mare", kappa_snip),
         "consideration_label": "cash", "announced_date": fld("2026-12-10", "mare"),
         "closing_period": fld("first half of 2027", "mare"), "proposed_close_date": fld("2027-06-30", "mare"),
         "milestones": [], "flags": [], "excluded_reason": None,
         "verify_list": ["Verifică toate valorile în documentul original (link) înainte de a le copia.",
                         "Cumpărătorul: încredere mediu – verifică."],
         "proposal_block": {"id": "DMO5-2026-12", "target_ticker": "DMO5", "target_name": "Exemplu Kappa Inc. (fictivă)",
                            "acquirer_name": "Cumpărător Rho Partners (fictiv)", "offer_price_cash": 27.0,
                            "expected_dividends": 0, "downside_price": None, "announced_date": "2026-12-10",
                            "expected_close_date": "2027-06-30", "status": "pending", "filing_url": "https://www.sec.gov/",
                            "notes": "Draft automat DEMO – DE VERIFICAT"}},
        {"accession": "0000000000-26-000003", "form": "425", "filed_date": "2026-12-08", "origin": "candidate",
         "url_index": "https://www.sec.gov/", "deal_id": None, "is_amendment": False, "status": "de verificat",
         "target_name": fld("Exemplu Nu Bancorp (fictivă)"), "target_ticker": fld(None, "mic"),
         "acquirer_name": fld("Exemplu Xi Financial (fictiv)", "mic"), "financing": fld(None, "mic"),
         "offer_price_cash": fld(None, "mic"), "consideration_type": fld("stock", "mediu", "0.85 shares of Xi common stock for each share (Exchange Ratio) [DEMO]"),
         "consideration_label": "acțiuni", "announced_date": fld(None, "mic"), "closing_period": fld(None, "mic"),
         "proposed_close_date": fld(None, "mic"), "milestones": [], "flags": [], "proposal_block": None,
         "excluded_reason": "Contraprestație acțiuni – exclusă din calcul (doar tranzacțiile 100% cash primesc propunere).",
         "verify_list": ["Verifică toate valorile în documentul original (link) înainte de a le copia."]},
        {"accession": "0000000000-26-000020", "form": "DEFM14A/A", "filed_date": "2026-12-09", "origin": "tracked_deal",
         "url_index": "https://www.sec.gov/", "deal_id": "DMO2-DEMO", "is_amendment": True, "status": "de verificat",
         "target_name": fld("Exemplu Gamma Therapeutics (fictivă)"), "target_ticker": fld("DMO2"),
         "acquirer_name": fld("Pharma Sigma (fictiv)", "mediu"), "financing": fld(None, "mic"),
         "offer_price_cash": fld(43.0, "mare", "...increased to $43.00 per share in cash [DEMO]"),
         "consideration_type": fld("cash", "mare"), "consideration_label": "cash",
         "announced_date": fld("2026-08-03", "mediu"), "closing_period": fld("second quarter of 2027", "mare"),
         "proposed_close_date": fld("2027-06-30", "mare"), "milestones": [], "flags": [], "excluded_reason": None,
         "verify_list": ["Verifică toate valorile în documentul original (link) înainte de a le copia."],
         "proposal_block": None,
         "comparison": {"status": "mismatch", "differences": ["price"],
                        "price": {"manual": 42.5, "extracted": 43.0, "match": False}}},
    ]})
    dump("deal_filings_state.json", {"deals": {
        "DMO2-DEMO": {"ticker": "DMO2", "cik": 2, "checked_at": ts(0.5), "baseline_at": ts(400), "completion": None,
                      "latest_new": {"accession": "0000000000-26-000020", "form": "DEFM14A/A", "filed_date": "2026-12-09",
                                     "url_index": "https://www.sec.gov/", "is_new": True, "is_amendment": True},
                      "filings": [{"accession": "0000000000-26-000020", "form": "DEFM14A/A", "filed_date": "2026-12-09",
                                   "items": [], "url_index": "https://www.sec.gov/", "is_new": True, "is_amendment": True,
                                   "completion": False, "first_seen_at": ts(20)},
                                  {"accession": "0000000000-26-000019", "form": "DEFM14A", "filed_date": "2026-11-02",
                                   "items": [], "url_index": "https://www.sec.gov/", "is_new": False, "is_amendment": False,
                                   "completion": False, "first_seen_at": ts(400)}]}}})
    dump("downside_auto.json", {"deals": {
        "DMO1-DEMO": {"ticker": "DMO1", "status": "ok", "close": 71.2, "trading_day": "2026-05-29", "source": "demo",
                      "used": "announced_date", "label": "estimat automat din închiderea din 2026-05-29",
                      "manual_downside": 70.0,
                      "candidates": [{"reference": "announced_date", "reference_date": "2026-06-01", "trading_day": "2026-05-29",
                                      "close": 71.2, "source": "demo"}]},
        "DMO4-DEMO": {"ticker": "DMO4", "status": "ok", "close": 12.4, "trading_day": "2026-10-02", "source": "demo",
                      "used": "announced_date", "label": "estimat automat din închiderea din 2026-10-02", "manual_downside": None,
                      "candidates": [{"reference": "announced_date", "reference_date": "2026-10-05", "trading_day": "2026-10-02",
                                      "close": 12.4, "source": "demo"}]}}})
    def ms(ticker, deal, typ, label, days, source="filing", conf="mare"):
        d = (NOW + timedelta(days=days)).date().isoformat()
        return {"deal_id": deal, "ticker": ticker, "type": typ, "label": label, "date": d, "source": source,
                "confidence": conf if source == "filing" else "manual", "verify": source == "filing",
                "snippet": "[TEXT DEMO FICTIV]" if source == "filing" else None, "url": "https://www.sec.gov/"}
    dump("milestones.json", {"items": sorted([
        ms("DMO3", "DMO3-DEMO", "shareholder_meeting", "Adunarea acționarilor", 12),
        ms("DMO2", "DMO2-DEMO", "hsr_expiry", "Expirarea perioadei de așteptare HSR", -20),
        ms("DMO1", "DMO1-DEMO", "outside_date", "Data limită din contract (outside date)", 300),
        ms("DMO1", "DMO1-DEMO", "expected_close", "Închiderea estimată (din deals_manual.json)", 180, "manual"),
        ms("DMO4", "DMO4-DEMO", "tender_expiry", "Expirarea ofertei publice (tender offer)", 25, conf="mediu"),
    ], key=lambda i: i["date"])})
    inv = {"category": "investigation", "label": "Investigații / avocați", "severity": "low", "keyword": "investigation"}
    term = {"category": "antitrust", "label": "Antitrust / reglementare", "severity": "high", "keyword": "second request"}
    dump("deal_news.json", {"finnhub_last": {}, "deals": {
        "DMO2-DEMO": {"ticker": "DMO2", "target_name": "Exemplu Gamma Therapeutics (fictivă)", "aliases": ["exemplu gamma therapeutics"],
                      "items": [{"id": "demo3", "title": "[DEMO] Exemplu Gamma (NASDAQ: DMO2) primește un „second request” de la FTC",
                                 "source": "demo-feed", "published": ts(30), "url": "https://example.com/demo-3",
                                 "summary": "Știre fictivă pentru demonstrație.", "match_score": 5,
                                 "match_reasons": ["ticker de bursă"], "risk_tags": [term]},
                                {"id": "demo5", "title": "[DEMO] Firmă de avocați anunță o investigație privind DMO2",
                                 "source": "demo-feed", "published": ts(50), "url": "https://example.com/demo-5",
                                 "summary": "Știre fictivă.", "match_score": 3, "match_reasons": ["ticker în titlu"],
                                 "risk_tags": [inv]}],
                      "risk_summary": {"highest": "high", "categories": {
                          "antitrust": {"label": "Antitrust / reglementare", "severity": "high", "count": 1,
                                        "last_published": ts(30), "last_title": "[DEMO] second request", "last_url": "https://example.com/demo-3"},
                          "investigation": {"label": "Investigații / avocați", "severity": "low", "count": 1,
                                            "last_published": ts(50), "last_title": "[DEMO] investigație", "last_url": "https://example.com/demo-5"}}}}}})
    print(f"Date demo scrise în {OUT}")


if __name__ == "__main__":
    main()
