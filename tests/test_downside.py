"""F4 – downside automat (răspunsuri Alpaca simulate)."""

import json
from datetime import date

import httpx

from src.common.http import HttpClient
from src.common.storage import write_json
from src.ingest import downside as DS

# Bare zilnice PRTH simulate (valorile de închidere 5,83 și 4,87 sunt cele citate în DEFM14A)
BARS = {
    "2026-09-18": 5.83, "2026-09-17": 5.71, "2026-09-21": 7.70,
    "2025-11-07": 4.87, "2025-11-06": 4.80, "2025-11-10": 5.90,
}


def bars_handler(feed_ok=("sip",)):
    def handler(req: httpx.Request):
        feed, start, end = req.url.params["feed"], req.url.params["start"], req.url.params["end"]
        if feed not in feed_ok:
            return httpx.Response(403, json={"message": "subscription does not permit querying recent SIP data"})
        bars = [{"t": f"{d}T04:00:00Z", "o": c, "h": c, "l": c, "c": c, "v": 1000}
                for d, c in sorted(BARS.items()) if start <= d <= end]
        return httpx.Response(200, json={"bars": {"PRTH": bars}, "next_page_token": None})
    return handler


def client_for(router):
    return HttpClient("t", rate_per_second=1000, transport=router.transport(), sleep=lambda s: None)


def test_pick_close_inclusive_vs_exclusive():
    bars = [{"t": "2026-09-17T04:00:00Z", "c": 5.71}, {"t": "2026-09-18T04:00:00Z", "c": 5.83},
            {"t": "2026-09-21T04:00:00Z", "c": 7.7}]
    assert DS.pick_close(bars, "2026-09-21", inclusive=False)["trading_day"] == "2026-09-18"
    assert DS.pick_close(bars, "2026-09-18", inclusive=True)["close"] == 5.83
    assert DS.pick_close(bars, "2026-09-19", inclusive=True)["trading_day"] == "2026-09-18"   # sâmbătă
    assert DS.pick_close([], "2026-09-18", True) is None


def _deal(**kw):
    base = {"id": "PRTH-2026-09", "target_ticker": "PRTH", "offer_price_cash": 8.05, "status": "active",
            "announced_date": "2026-09-21", "expected_close_date": "2027-06-30"}
    return {**base, **kw}


def test_prth_announcement_and_unaffected_date(ddir, router, monkeypatch):
    monkeypatch.setenv("ALPACA_KEY_ID", "k")
    monkeypatch.setenv("ALPACA_SECRET", "s")
    router.add("data.alpaca.markets/v2/stocks/bars", bars_handler())
    write_json(ddir / "deals_manual.json", {"schema_version": 1, "deals": [_deal(unaffected_date="2025-11-07")]})
    DS.run_job(client=client_for(router), today=date(2026, 12, 14))
    e = json.loads((ddir / "downside_auto.json").read_text())["deals"]["PRTH-2026-09"]
    assert e["status"] == "ok" and e["used"] == "unaffected_date" and e["close"] == 4.87
    assert e["label"] == "estimat automat din închiderea din 2025-11-07"
    by_ref = {c["reference"]: c for c in e["candidates"]}
    assert by_ref["announced_date"]["close"] == 5.83 and by_ref["announced_date"]["trading_day"] == "2026-09-18"
    assert e["source"] == "alpaca-sip"

    # A doua rulare: cache → zero cereri noi
    n = len(router.calls)
    DS.run_job(client=client_for(router), today=date(2026, 12, 14))
    assert len(router.calls) == n


def test_without_unaffected_uses_announcement(ddir, router, monkeypatch):
    monkeypatch.setenv("ALPACA_KEY_ID", "k")
    monkeypatch.setenv("ALPACA_SECRET", "s")
    router.add("data.alpaca.markets", bars_handler(feed_ok=("iex",)))     # SIP refuzat → IEX
    write_json(ddir / "deals_manual.json", {"schema_version": 1, "deals": [_deal()]})
    DS.run_job(client=client_for(router), today=date(2026, 12, 14))
    e = json.loads((ddir / "downside_auto.json").read_text())["deals"]["PRTH-2026-09"]
    assert e["close"] == 5.83 and e["source"] == "alpaca-iex" and "IEX" in e["candidates"][0]["note"]


def test_missing_keys_or_dates_gives_null_and_warning(ddir, router, monkeypatch):
    monkeypatch.delenv("ALPACA_KEY_ID", raising=False)
    write_json(ddir / "deals_manual.json", {"schema_version": 1, "deals": [
        _deal(), _deal(id="X", target_ticker="XYZ", announced_date=None)]})
    DS.run_job(client=client_for(router), today=date(2026, 12, 14))
    deals = json.loads((ddir / "downside_auto.json").read_text())["deals"]
    assert deals["PRTH-2026-09"]["close"] is None and "Alpaca" in deals["PRTH-2026-09"]["warning"]
    assert deals["X"]["close"] is None and "announced_date" in deals["X"]["warning"]
    run = json.loads((ddir / "job_runs.json").read_text())["runs"][-1]
    assert run["job"] == "downside" and run["status"] == "warning" and router.calls == []


def test_manual_downside_has_priority():
    auto = {"status": "ok", "close": 5.83}
    assert DS.effective_downside({"downside_price": 6.0}, auto) == (6.0, "manual")
    assert DS.effective_downside({"downside_price": None}, auto) == (5.83, "auto")
    assert DS.effective_downside({}, {"status": "missing"}) == (None, "none")
