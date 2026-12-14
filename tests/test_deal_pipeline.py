"""F1 (draft-uri), F2 (filing-uri noi), F3 (calendar) – cap-coadă, cu răspunsuri SEC simulate."""

import json
from datetime import UTC, date, datetime, timedelta

import httpx

from src.common import alerts as A
from src.common.config import load_settings
from src.common.http import HttpClient
from src.common.storage import envelope, iso, write_json
from src.ingest import deal_filings as F2
from src.ingest import drafts as F1
from src.ingest import milestones as F3
from tests.conftest import FIX, text

PRTH = {"id": "PRTH-2026-09", "target_ticker": "PRTH", "target_name": "Priority Technology Holdings, Inc.",
        "acquirer_name": "Investor group led by Thomas Priore (Searchlight Capital)", "offer_price_cash": 8.05,
        "expected_dividends": 0, "downside_price": 5.83, "announced_date": "2026-09-21",
        "expected_close_date": "2027-06-30", "status": "active", "filing_url": None, "notes": ""}
TICKERS = {"0": {"cik_str": 1653558, "ticker": "PRTH", "title": "Priority Technology Holdings, Inc."}}


def setup(ddir, router, monkeypatch, deal=None, submissions=None):
    monkeypatch.setenv("SEC_USER_AGENT", "Test Owner owner@example.com")
    write_json(ddir / "deals_manual.json", {"schema_version": 1, "deals": [deal or PRTH]})
    sub = submissions or json.loads((FIX / "prth_submissions.json").read_text())
    router.add("company_tickers.json", json.dumps(TICKERS).encode())
    router.add("data.sec.gov/submissions/CIK0001653558.json", lambda r: json.dumps(sub).encode())
    router.add("0001213900-26-128438.txt", text("prth_defm14a.txt"))
    return HttpClient("Test Owner owner@example.com", rate_per_second=1000, transport=router.transport(),
                      sleep=lambda s: None)


def test_baseline_then_new_amendment_triggers_reextraction(ddir, router, monkeypatch):
    sub = json.loads((FIX / "prth_submissions.json").read_text())
    client = setup(ddir, router, monkeypatch, submissions=sub)
    t0 = datetime(2026, 12, 14, 10, tzinfo=UTC)
    F2.run_job(client=client, now=t0)
    st = json.loads((ddir / "deal_filings_state.json").read_text())
    d = st["deals"]["PRTH-2026-09"]
    assert d["cik"] == 1653558 and d["baseline_at"]
    assert all(not f["is_new"] for f in d["filings"])                        # fără „nou” la prima verificare
    assert "10-Q" not in {f["form"] for f in d["filings"]}                    # doar formulare relevante
    assert [q["accession"] for q in st["extract_queue"]] == ["0001213900-26-128438"]

    F1.run_job(client=client)                                                  # F1 procesează coada
    drafts = json.loads((ddir / "deal_drafts.json").read_text())
    dr = drafts["drafts"][0]
    assert dr["deal_id"] == "PRTH-2026-09" and dr["offer_price_cash"]["value"] == 8.05
    assert dr["comparison"]["status"] == "ok"                                  # 8,05 și 2027-06-30 coincid
    assert drafts["processed"]["0001213900-26-128438"]["status"] == "ok"
    assert json.loads((ddir / "deal_filings_state.json").read_text())["extract_queue"] == []

    # Apare un amendament cu preț nou → marcat, re-extras, alertă de prioritate mare
    sub["filings"]["recent"]["accessionNumber"].insert(0, "0001213900-26-130000")
    sub["filings"]["recent"]["filingDate"].insert(0, "2026-12-15")
    sub["filings"]["recent"]["form"].insert(0, "DEFM14A/A")
    sub["filings"]["recent"]["items"].insert(0, "")
    amended = text("prth_defm14a.txt").decode().replace("$8.05", "$8.40")
    router.add("0001213900-26-130000.txt", amended.encode())
    F2.run_job(client=client, now=t0 + timedelta(days=1))
    d = json.loads((ddir / "deal_filings_state.json").read_text())["deals"]["PRTH-2026-09"]
    new = d["latest_new"]
    assert new["accession"] == "0001213900-26-130000" and new["is_amendment"] and new["is_new"]
    F1.run_job(client=client)
    dr = next(x for x in json.loads((ddir / "deal_drafts.json").read_text())["drafts"]
              if x["accession"] == "0001213900-26-130000")
    assert dr["is_amendment"] and dr["comparison"]["status"] == "mismatch"
    assert dr["comparison"]["price"] == {"manual": 8.05, "extracted": 8.4, "match": False}
    al = A.build_alerts(ddir, load_settings(), {}, t0 + timedelta(days=1))
    kinds = {a["type"]: a for a in al}
    assert kinds["deal_mismatch"]["severity"] == "error" and "verifică" in kinds["deal_mismatch"]["title"]
    assert "AMENDAMENT" in kinds["new_filing"]["title"]
    # deals_manual.json rămâne neatins
    assert json.loads((ddir / "deals_manual.json").read_text())["deals"][0]["offer_price_cash"] == 8.05


def test_documents_are_downloaded_once(ddir, router, monkeypatch):
    client = setup(ddir, router, monkeypatch)
    write_json(ddir / "candidates.json", envelope("candidates", [
        {"accession": "0001213900-26-128438", "form": "DEFM14A", "filed_date": "2026-12-10", "score": 12,
         "company_name": "Priority Technology Holdings, Inc.", "ticker": "PRTH", "cik": 1653558,
         "url_index": "https://www.sec.gov/x-index.htm",
         "url_txt": "https://www.sec.gov/Archives/edgar/data/1653558/0001213900-26-128438.txt"},
        {"accession": "0000000000-26-000009", "form": "425", "filed_date": "2026-12-10", "score": 12,
         "url_txt": "https://www.sec.gov/Archives/x/0000000000-26-000009.txt"},           # 425 nu e în listă
        {"accession": "0000000000-26-000010", "form": "8-K", "filed_date": "2026-12-10", "score": 3,
         "url_txt": "https://www.sec.gov/Archives/x/0000000000-26-000010.txt"}]))          # sub prag
    F1.run_job(client=client)
    F1.run_job(client=client)
    downloads = [u for u in router.calls if u.endswith(".txt")]
    assert downloads == ["https://www.sec.gov/Archives/edgar/data/1653558/0001213900-26-128438.txt"]
    dr = json.loads((ddir / "deal_drafts.json").read_text())["drafts"][0]
    assert dr["origin"] == "candidate" and dr["deal_id"] == "PRTH-2026-09"     # legat după ticker
    assert dr["proposal_block"]["offer_price_cash"] == 8.05


def test_download_error_is_retried_then_abandoned(ddir, router, monkeypatch):
    client = setup(ddir, router, monkeypatch)
    router.routes.insert(0, (lambda r: "128438.txt" in str(r.url), lambda r: httpx.Response(500)))
    write_json(ddir / "candidates.json", envelope("candidates", [
        {"accession": "0001213900-26-128438", "form": "DEFM14A", "filed_date": "2026-12-10", "score": 12,
         "url_txt": "https://www.sec.gov/Archives/edgar/data/1653558/0001213900-26-128438.txt"}]))
    client.max_attempts = 1
    for _ in range(4):
        F1.run_job(client=client)
    processed = json.loads((ddir / "deal_drafts.json").read_text())["processed"]
    assert processed["0001213900-26-128438"]["attempts"] == 3
    assert len([u for u in router.calls if u.endswith(".txt")]) == 3


def test_calendar_and_overdue_alert(ddir, router, monkeypatch):
    client = setup(ddir, router, monkeypatch, deal={**PRTH, "milestones": [
        {"date": "2027-01-10", "type": "regulatory", "label": "Aprobare licențe (manual)"}]})
    t0 = datetime(2026, 12, 14, 10, tzinfo=UTC)
    F2.run_job(client=client, now=t0)
    F1.run_job(client=client)
    F3.run_job(today=date(2026, 12, 14))
    items = json.loads((ddir / "milestones.json").read_text())["items"]
    got = {(i["type"], i["source"]): i for i in items}
    assert got[("shareholder_meeting", "filing")]["date"] == "2027-01-13"
    assert got[("outside_date", "filing")]["date"] == "2027-12-18"
    assert got[("expected_close", "manual")]["date"] == "2027-06-30"
    assert got[("regulatory", "manual")]["label"] == "Aprobare licențe (manual)"
    assert [i["date"] for i in items] == sorted(i["date"] for i in items)       # ordine cronologică
    fil = got[("shareholder_meeting", "filing")]
    assert fil["snippet"] and fil["confidence"] == "mare" and fil["verify"] and fil["url"]

    # Data estimată a trecut fără filing de finalizare → alertă de severitate mare
    old = {**PRTH, "expected_close_date": "2026-12-01"}
    write_json(ddir / "deals_manual.json", {"schema_version": 1, "deals": [old]})
    write_json(ddir / "prices_latest.json", {"prices": {"PRTH": {"price": 7.93, "fetched_at": iso(t0)}}})
    al = {a["type"]: a for a in A.build_alerts(ddir, load_settings(), {}, t0)}
    assert al["overdue"]["severity"] == "error" and "fără filing de finalizare" in al["overdue"]["title"]


def test_invalid_manual_milestone_is_reported(ddir):
    write_json(ddir / "deals_manual.json", {"schema_version": 1, "deals": [
        {**PRTH, "milestones": [{"date": "nu-e-data", "type": "other"}]}]})
    from src.common.deals import load_deals
    deals, errors = load_deals(ddir)
    assert deals == [] and errors
