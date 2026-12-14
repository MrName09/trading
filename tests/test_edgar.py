import json
from datetime import date

import httpx
import pytest

from src.common.config import load_settings
from src.common.http import HttpClient
from src.common.jobs import load_runs
from src.ingest import edgar as E
from tests.conftest import FIX, text

FORMS = set(load_settings()["edgar"]["forms"])


def test_parse_daily_index_filters_forms():
    refs = E.parse_daily_index((FIX / "form.20261210.idx").read_text(), FORMS)
    forms = sorted(r.form for r in refs)
    assert forms == ["425", "8-K", "8-K", "DEFM14A", "SC 14D9", "SC TO-T"]
    t = next(r for r in refs if r.company == "TENDERED TARGET CORP" and r.form == "SC TO-T")
    assert t.cik == 5555555 and t.accession == "0005555555-26-000050" and t.date_filed == "2026-12-10"
    assert t.txt_url.endswith("edgar/data/5555555/0005555555-26-000050.txt")
    assert t.index_url.endswith("/000555555526000050/0005555555-26-000050-index.htm")


def test_daily_index_url_quarter():
    assert E.daily_index_url(date(2026, 12, 10)).endswith("/2026/QTR4/form.20261210.idx")
    assert E.daily_index_url(date(2026, 2, 3)).endswith("/2026/QTR1/form.20260203.idx")


def test_parse_current_feed_items():
    refs = {r.accession: r for r in E.parse_current_feed(text("current_8k.atom").decode("latin-1"), FORMS)}
    assert refs["0003333333-26-000030"].items == ["1.01", "9.01"]
    assert refs["0004444444-26-000040"].items == ["2.02", "9.01"]
    assert refs["0003333333-26-000030"].date_filed == "2026-12-10"


def test_safe_xml_rejects_entities():
    with pytest.raises(ValueError):
        E.safe_xml('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>')


def test_parse_header_8k_and_tender():
    h = E.parse_sec_header(text("filing_8k.txt").decode())
    assert h["form"] == "8-K" and h["items"] == ["1.01", "9.01"] and h["filed"] == "2026-12-10"
    assert h["filer"] == {"name": "TARGETCO INC", "cik": 3333333} and h["subject"] is None
    t = E.parse_sec_header(text("filing_sctot.txt").decode())
    assert t["subject"] == {"name": "TENDERED TARGET CORP", "cik": 5555555}
    assert t["filer"] == {"name": "BIG ACQUIRER CO", "cik": 8888888}


def test_extract_text_and_score():
    txt = E.extract_document_text(text("filing_8k.txt").decode())
    assert "color:red" not in txt and "<p>" not in txt and "Item 1.01" in txt
    cfg = load_settings()["edgar"]
    score, matched = E.score_text(txt, cfg["keywords"], cfg["negative_keywords"])
    assert score >= cfg["candidate_threshold"]
    assert "per share in cash" in matched and "agreement and plan of merger" in matched
    ctx = E.keyword_context(txt, matched, cfg["keywords"])
    assert "per share in cash" in ctx or "Agreement and Plan of Merger" in ctx


def test_ticker_map_multiple_tickers():
    tm = E.TickerMap.from_json(json.loads(text("company_tickers.json")))
    assert tm.primary(5555555) == "TTC" and tm.all(5555555) == ["TTC", "TTC.W"]
    assert tm.primary(1) is None


def test_recent_weekdays_skips_weekend():
    assert E.recent_weekdays(date(2026, 12, 14), 3) == [date(2026, 12, 14), date(2026, 12, 11), date(2026, 12, 10)]


def _edgar_router(router):
    empty_feed = b'<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"></feed>'
    router.add("form.20261210.idx", text("form.20261210.idx"))
    router.add("company_tickers.json", text("company_tickers.json"))
    router.add(lambda r: "getcurrent" in str(r.url) and r.url.params.get("type") == "8-K", text("current_8k.atom"))
    router.add("getcurrent", empty_feed)
    router.add("0003333333-26-000030.txt", text("filing_8k.txt"))
    router.add("0005555555-26-000050.txt", text("filing_sctot.txt"))
    router.add("0002222222-26-000020.txt", b"<SEC-HEADER>CONFORMED SUBMISSION TYPE: 425\n</SEC-HEADER><TEXT>nothing</TEXT>")
    router.add("0005555555-26-000051.txt", b"<SEC-HEADER>CONFORMED SUBMISSION TYPE: SC 14D9\n</SEC-HEADER><TEXT>x</TEXT>")
    router.add("0006666666-26-000060.txt", httpx.Response(500))   # eroare persistentă → pending
    return router


def _client(router):
    return HttpClient("Test test@example.com", rate_per_second=1000, transport=router.transport(),
                      sleep=lambda s: None, max_attempts=2)


def test_full_ingest_is_idempotent(ddir, router):
    _edgar_router(router)
    client = _client(router)
    tm = E.load_ticker_map(client, ddir / "cache")
    ing = E.EdgarIngestor(client, ticker_map=tm)
    stats = ing.run(3, today=date(2026, 12, 10))
    assert stats["candidates_new"] == 2 and stats["fetch_errors"] == 1
    # 8-K-ul cu Item 2.02 (din feed) este sărit FĂRĂ să fie descărcat
    assert not any("0004444444-26-000040.txt" in u for u in router.calls)
    cands = {c["accession"]: c for c in json.loads((ddir / "candidates.json").read_text())["candidates"]}
    tgt = cands["0003333333-26-000030"]
    assert tgt["ticker"] == "TGCO" and tgt["items"] == ["1.01", "9.01"] and len(tgt["snippet"]) <= 2000
    tender = cands["0005555555-26-000050"]
    assert tender["company_name"] == "TENDERED TARGET CORP" and tender["ticker"] == "TTC"
    assert tender["filer_ticker"] == "BIGA"
    state = json.loads((ddir / "edgar_state.json").read_text())
    assert "0006666666-26-000060" in state["pending"]

    # A doua rulare: nimic dublat, filing-urile deja văzute nu se mai descarcă
    calls_before = len(router.calls)
    ing2 = E.EdgarIngestor(client, ticker_map=tm)
    stats2 = ing2.run(3, today=date(2026, 12, 10))
    new_calls = router.calls[calls_before:]
    assert stats2["candidates_new"] == 0
    assert len(json.loads((ddir / "candidates.json").read_text())["candidates"]) == 2
    assert not any("0003333333-26-000030.txt" in u for u in new_calls)
    assert any("0006666666-26-000060.txt" in u for u in new_calls)       # se reîncearcă cel eșuat
    assert not any("form.2026121" in u for u in new_calls)                # indexul procesat nu se recitește
    assert json.loads((ddir / "edgar_state.json").read_text())["pending"]["0006666666-26-000060"]["attempts"] == 2


@pytest.mark.parametrize("ua", ["", "changeme", "fara-email", "Ion Popescu ion.popescu@exemplu.ro"])
def test_refuses_to_start_without_user_agent(ddir, monkeypatch, router, ua):
    monkeypatch.setenv("SEC_USER_AGENT", ua)
    E.run_job(client=_client(router))
    run = load_runs()[-1]
    assert run["job"] == "edgar" and run["status"] == "error" and "SEC_USER_AGENT" in run["message"]
    assert router.calls == []   # nicio cerere trimisă către SEC
