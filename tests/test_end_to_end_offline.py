"""Rulare completă a pipeline-ului cu răspunsuri SIMULATE (fără internet).

Verifică faptul că pașii EDGAR → prețuri → știri → alerte produc fișiere compatibile cu site-ul.
Nu dovedește că sursele reale (SEC, Stooq, RSS) răspund la fel – vezi RAPORT.md.
"""

import json
from datetime import UTC, datetime, timedelta

from src.common import alerts
from src.common.http import HttpClient
from src.common.storage import write_json
from src.ingest import edgar, news, prices
from tests.conftest import text
from tests.test_edgar import _edgar_router
from tests.test_news import RSS


def test_pipeline_offline(ddir, router, monkeypatch):
    monkeypatch.setenv("SEC_USER_AGENT", "Test Owner test.owner@example.com")
    monkeypatch.setenv("FINNHUB_API_KEY", "k")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    _edgar_router(router)
    router.add("finnhub.io/api/v1/quote", b'{"c": 26.10, "t": 1765486800}')
    router.add("finnhub.io/api/v1/news", b"[]")
    router.add("stooq.com", b"Symbol,Date,Time,Open,High,Low,Close,Volume\nTGCO.US,2026-12-11,22:00:00,1,1,1,26.12,1\n")
    router.add("rss.example", RSS.encode())
    client = HttpClient("Test Owner test.owner@example.com", rate_per_second=1000,
                        transport=router.transport(), sleep=lambda s: None, max_attempts=2)

    edgar.run_job(backfill_days=3, client=client)
    cand = json.loads((ddir / "candidates.json").read_text())["candidates"]
    assert {c["ticker"] for c in cand} >= {"TGCO", "TTC"}

    close = (datetime.now(UTC).date() + timedelta(days=90)).isoformat()
    write_json(ddir / "deals_manual.json", {"schema_version": 1, "deals": [
        {"id": "TGCO-2026-12", "target_ticker": "TGCO", "target_name": "TargetCo Inc", "acquirer_name": "Buyer",
         "offer_price_cash": 27.0, "expected_close_date": close, "status": "active",
         "filing_url": cand[0]["url_index"]}]})
    prices.run_job(client=client)
    news.run_job(client=client, feeds=[{"id": "prn", "url": "https://rss.example/feed"}])
    alerts.run_job(notify=True)

    latest = json.loads((ddir / "prices_latest.json").read_text())["prices"]
    assert latest["TGCO"]["price"] == 26.10 and latest["TGCO"]["cross_check"]["ok"] is True
    runs = json.loads((ddir / "job_runs.json").read_text())["runs"]
    assert [r["job"] for r in runs] == ["edgar", "prices", "news", "alerts"]
    assert all(r["status"] in ("ok", "warning") for r in runs)
    al = json.loads((ddir / "alerts.json").read_text())["alerts"]
    assert any(a["type"] == "candidate" for a in al)
    assert (ddir / "prices" / "TGCO.csv").exists()
    assert text("filing_8k.txt")   # fixturile au fost folosite
