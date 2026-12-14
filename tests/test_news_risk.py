"""F6 (știri pe tranzacție) și F7 (etichete de risc), fără rețea."""

import json
from datetime import UTC, datetime

import pytest

from src.common import alerts as A
from src.common import risk
from src.common.config import load_settings
from src.common.http import HttpClient
from src.common.storage import envelope, write_json
from src.ingest import deal_news as F6

NOW = datetime(2026, 12, 14, 12, tzinfo=UTC)
PRTH = {"id": "PRTH-2026-09", "target_ticker": "PRTH", "target_name": "Priority Technology Holdings, Inc.",
        "acquirer_name": "Investor group led by Thomas Priore (Searchlight Capital)", "offer_price_cash": 8.05,
        "expected_close_date": "2027-06-30", "status": "active"}


@pytest.mark.parametrize("text,expected", [
    ("Law firm announces investigation on behalf of shareholders of Priority", {("investigation", "low")}),
    ("Shareholder class action filed against Alpha", {("investigation", "medium")}),
    ("FTC issues second request in Alpha-Beta merger", {("antitrust", "high")}),
    ("DOJ sues to block the acquisition", {("antitrust", "high")}),
    ("UK CMA opens probe", {("antitrust", "medium")}),
    ("Board receives superior proposal from rival bidder", {("competing", "medium")}),
    ("Company says buyer may terminate the merger agreement", {("termination", "high")}),
    ("Buyer warns of financing risk after rate hike", {("financing", "high")}),
    ("Stockholders approved the merger at special meeting", {("positive", "positive")}),
    ("Early termination of the waiting period under HSR granted", {("positive", "positive")}),
])
def test_risk_tags(text, expected):
    assert {(t["category"], t["severity"]) for t in risk.tag_text(text)} == expected


@pytest.mark.parametrize("text", [
    "Clinical investigation of the new drug starts in January",   # context medical
    "CMA CGM orders twenty container ships",                       # compania de transport, nu autoritatea UK
    "Competing products launched at the trade show",               # „competing” fără „bid/offer/proposal”
    "Company completed a public offering of notes",                # „completed” fără „merger/acquisition”
    "Dojo platform launches new features",                         # „DOJ” în interiorul unui cuvânt
    "The firm is investigational in nature",                       # „investigation” doar ca parte de cuvânt
])
def test_risk_false_positives(text):
    assert risk.tag_text(text) == []


def test_normalize_name_and_aliases():
    assert F6.normalize_name("Priority Technology Holdings, Inc.") == "priority technology"
    assert F6.normalize_name("The Kroger Co.") == "kroger"
    assert F6.deal_aliases({**PRTH, "aliases": ["Priority Tech", "PRTH"]}) == ["priority technology", "priority tech"]


def _news(ddir, items):
    write_json(ddir / "news.json", envelope("items", items))
    write_json(ddir / "deals_manual.json", {"schema_version": 1, "deals": [PRTH]})


def test_matching_scores_and_dedup(ddir, monkeypatch):
    monkeypatch.delenv("FINNHUB_API_KEY", raising=False)
    _news(ddir, [
        {"id": "1", "title": "Priority Technology (NASDAQ: PRTH) files definitive proxy", "url": "https://a/1",
         "published": "2026-12-10T12:00:00Z", "summary": "x" * 900, "tickers": ["PRTH"], "source": "gnw"},
        {"id": "2", "title": "Halper Sadeh investigates PRTH sale on behalf of shareholders", "url": "https://a/2?utm_source=rss",
         "published": "2026-12-11T12:00:00Z", "summary": "", "tickers": [], "source": "prn"},
        {"id": "3", "title": "Priority Technology Holdings stockholders to vote in January", "url": "https://a/3",
         "published": "2026-12-12T12:00:00Z", "summary": "", "tickers": [], "source": "bw"},
        {"id": "4", "title": "Priority Pass launches new lounges", "url": "https://a/4",            # alt „Priority”
         "published": "2026-12-12T12:00:00Z", "summary": "", "tickers": [], "source": "bw"},
        {"id": "5", "title": "Old story about PRTH", "url": "https://a/5", "tickers": ["PRTH"],
         "published": "2026-08-01T12:00:00Z", "summary": "", "source": "bw"},                      # prea veche
    ])
    F6.run_job(now=NOW)
    F6.run_job(now=NOW)
    d = json.loads((ddir / "deal_news.json").read_text())["deals"]["PRTH-2026-09"]
    by = {i["url"]: i for i in d["items"]}
    assert set(by) == {"https://a/1", "https://a/2?utm_source=rss", "https://a/3"}
    assert by["https://a/1"]["match_score"] >= 5 and len(by["https://a/1"]["summary"]) == 300
    assert set(by["https://a/1"]) == {"id", "title", "source", "published", "url", "summary", "match_score",
                                      "match_reasons", "risk_tags"}                         # fără text integral
    assert by["https://a/2?utm_source=rss"]["risk_tags"][0]["category"] == "investigation"
    assert d["risk_summary"]["highest"] == "low"


def test_finnhub_company_news_and_high_risk_alert(ddir, router, monkeypatch):
    monkeypatch.setenv("FINNHUB_API_KEY", "k")
    _news(ddir, [])
    router.add("finnhub.io/api/v1/company-news", json.dumps([
        {"headline": "Buyer group says it may terminate the merger agreement", "url": "https://f/1",
         "datetime": 1765900000 + 31_000_000, "summary": "Financing concerns.", "source": "Reuters"}]).encode())
    client = HttpClient("t", rate_per_second=1000, transport=router.transport(), sleep=lambda s: None)
    F6.run_job(client=client, now=NOW)
    F6.run_job(client=client, now=NOW)                    # sub 6 ore: nicio cerere nouă
    assert len([u for u in router.calls if "company-news" in u]) == 1
    assert all("k" not in u.split("?")[-1].split("&") for u in router.calls)   # cheia e în antet
    d = json.loads((ddir / "deal_news.json").read_text())["deals"]["PRTH-2026-09"]
    assert d["items"][0]["match_reasons"] == ["Finnhub (știri pe companie)"]
    assert d["risk_summary"]["highest"] == "high"
    al = [a for a in A.build_alerts(ddir, load_settings(), {}, NOW) if a["type"] == "risk_high"]
    assert len(al) == 1 and al[0]["key"] == "risk_high:PRTH-2026-09:termination"
    merged, added = A.merge_alerts([], al, 30, 500, NOW)
    _, added2 = A.merge_alerts(merged, A.build_alerts(ddir, load_settings(), {}, NOW), 30, 500, NOW)
    assert not [a for a in added2 if a["type"] == "risk_high"]                 # deduplicată


def test_news_job_adds_risk_tags(ddir, router, monkeypatch):
    from src.ingest import news as N
    monkeypatch.delenv("FINNHUB_API_KEY", raising=False)
    rss = ('<?xml version="1.0"?><rss><channel><item><title>FTC issues second request for Alpha (NYSE: ALP)'
           '</title><link>https://n/1</link><pubDate>Thu, 10 Dec 2026 13:30:00 GMT</pubDate></item></channel></rss>')
    router.add("feed.example", rss.encode())
    client = HttpClient("t", rate_per_second=1000, transport=router.transport(), sleep=lambda s: None)
    N.run_job(client=client, feeds=[{"id": "f", "url": "https://feed.example/rss"}])
    item = json.loads((ddir / "news.json").read_text())["items"][0]
    assert item["risk_tags"] == [{"category": "antitrust", "label": "Antitrust / reglementare", "severity": "high",
                                  "keyword": "second request"}]
