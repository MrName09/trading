import csv
import json

import pytest

from src.common.http import HttpClient
from src.common.storage import write_json
from src.ingest import prices as P


def test_parse_alpaca():
    payload = {"AAPL": {"latestTrade": {"p": 201.5, "t": "2026-12-11T20:59:59Z"}, "dailyBar": {"c": 201.0}},
               "MSFT": {"latestTrade": None, "dailyBar": {"c": 450.25, "t": "2026-12-11T05:00:00Z"}},
               "BAD": {"latestTrade": {"p": 0}}}
    q = P.parse_alpaca(payload, "2026-12-11T21:00:00Z")
    assert q["AAPL"].price == 201.5 and q["MSFT"].price == 450.25 and "BAD" not in q


def test_parse_finnhub():
    assert P.parse_finnhub("KO", {"c": 70.12, "t": 1765486800}, "x").price == 70.12
    assert P.parse_finnhub("ZZZ", {"c": 0, "t": 0}, "x") is None


def test_parse_stooq_ok_nd_and_html():
    ok = "Symbol,Date,Time,Open,High,Low,Close,Volume\nAAPL.US,2026-12-11,22:00:09,200,202,199,201.5,123\n"
    assert P.parse_stooq("AAPL", ok, "x").price == 201.5
    nd = "Symbol,Date,Time,Open,High,Low,Close,Volume\nXXX.US,N/D,N/D,N/D,N/D,N/D,N/D,N/D\n"
    assert P.parse_stooq("XXX", nd, "x") is None
    with pytest.raises(P.ProviderError):
        P.parse_stooq("AAPL", "<html>Get your apikey: ...</html>", "x")


def test_symbol_mapping_and_ticker_validation():
    assert P.StooqProvider.symbol("BRK.B") == "brk-b.us"
    assert P.valid_ticker("AAPL") and P.valid_ticker("BRK.B")
    assert not P.valid_ticker("../etc") and not P.valid_ticker("aapl") and not P.valid_ticker("")


class FakeProvider(P.PriceProvider):
    def __init__(self, name, prices, fail=False):
        self.name, self.prices, self.fail, self.asked = name, prices, fail, []

    def available(self):
        return True

    def get_quotes(self, tickers):
        self.asked.append(list(tickers))
        if self.fail:
            raise P.ProviderError("indisponibil")
        return {t: P.Quote(ticker=t, price=self.prices[t], source=self.name, fetched_at="2026-12-11T21:00:00Z")
                for t in tickers if t in self.prices}


def test_fallback_between_providers():
    a = FakeProvider("alpaca", {}, fail=True)
    b = FakeProvider("finnhub", {"KO": 70.0})
    c = FakeProvider("stooq", {"KO": 70.1, "PEP": 150.0})
    svc = P.PriceService([a, b, c], cross_check=False)
    quotes, _ = svc.fetch(["KO", "PEP"])
    assert quotes["KO"].source == "finnhub" and quotes["PEP"].source == "stooq"
    assert c.asked == [["PEP"]]                     # rezerva primește doar ce lipsește
    assert any("alpaca" in w for w in svc.warnings)


def test_cross_check_warns_above_one_percent():
    a = FakeProvider("alpaca", {"KO": 70.0, "PEP": 150.0})
    b = FakeProvider("stooq", {"KO": 70.5, "PEP": 152.0})
    svc = P.PriceService([a, b], cross_check=True, threshold_pct=1.0)
    _, checks = svc.fetch(["KO", "PEP"])
    assert checks["KO"]["ok"] is True and checks["PEP"]["ok"] is False
    assert len([w for w in svc.warnings if "PEP" in w]) == 1


def test_save_prices_is_idempotent(ddir):
    q = {"KO": P.Quote(ticker="KO", price=70.0, source="stooq", quote_time="2026-12-11 22:00:09",
                       fetched_at="2026-12-11T21:00:00Z")}
    assert P.save_prices(ddir, q, {}) == 1
    assert P.save_prices(ddir, q, {}) == 0          # aceeași cotație ⇒ niciun rând nou
    rows = list(csv.DictReader((ddir / "prices" / "KO.csv").open()))
    assert len(rows) == 1 and rows[0]["source"] == "stooq"
    latest = json.loads((ddir / "prices_latest.json").read_text())
    assert latest["prices"]["KO"]["price"] == 70.0


def test_active_deal_tickers(ddir):
    write_json(ddir / "deals_manual.json", {"deals": [
        {"target_ticker": "abc", "status": "active"}, {"target_ticker": "DEF", "status": "closed"},
        {"target_ticker": "../x", "status": "active"}]})
    write_json(ddir / "deals.json", {"deals": [{"target_ticker": "GHI", "status": "pending"}]})
    assert P.active_deal_tickers(ddir) == ["ABC", "GHI"]


def test_run_job_with_finnhub_mock(ddir, router, monkeypatch):
    monkeypatch.setenv("FINNHUB_API_KEY", "test-key")
    monkeypatch.delenv("ALPACA_KEY_ID", raising=False)
    monkeypatch.delenv("STOOQ_API_KEY", raising=False)
    router.add("finnhub.io/api/v1/quote", lambda r: {
        "KO": b'{"c": 70.0, "t": 1765486800}', "PEP": b'{"c": 150.0, "t": 1765486800}'}[r.url.params["symbol"]])
    router.add("stooq.com", lambda r: ("Symbol,Date,Time,Open,High,Low,Close,Volume\nX.US,2026-12-11,22:00:00,1,1,1,"
                                       + ("70.2" if "ko" in r.url.params["s"] else "160") + ",1\n").encode())
    client = HttpClient("t", rate_per_second=1000, transport=router.transport(), sleep=lambda s: None)
    P.run_job(["KO", "PEP"], client=client)
    runs = json.loads((ddir / "job_runs.json").read_text())["runs"]
    assert runs[-1]["status"] == "warning"           # PEP diferă cu 6,7% între surse
    assert any("PEP" in w for w in runs[-1]["warnings"])
    assert all("test-key" not in u for u in router.calls)   # cheia merge în antet, nu în URL
