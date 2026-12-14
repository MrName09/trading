import json
from datetime import UTC, datetime

import pytest

from src.common.http import HttpClient
from src.ingest import news as N

RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>
<item><title>Alpha Corp (NYSE: ALP) to Be Acquired by Beta for $30.00 Per Share in Cash</title>
<link>https://www.prnewswire.com/news/alpha-123.html?utm_source=rss</link>
<pubDate>Thu, 10 Dec 2026 13:30:00 GMT</pubDate><description><![CDATA[<p>Alpha announced a definitive agreement...</p>]]></description></item>
<item><title>Gamma reports quarterly results</title><link>https://www.prnewswire.com/news/gamma.html</link>
<pubDate>Thu, 10 Dec 2026 12:00:00 GMT</pubDate><description>Revenue up</description></item>
</channel></rss>"""

ATOM = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>t</title>
<entry><title>Delta (NASDAQ: DLT) enters into merger agreement</title>
<link rel="alternate" href="https://www.globenewswire.com/news/delta"/><updated>2026-12-09T10:00:00Z</updated>
<summary>Delta and Epsilon announce merger</summary></entry></feed>"""


def test_parse_rss_and_atom():
    r = N.parse_feed(RSS, "prn")
    assert len(r) == 2 and r[0]["published"] == "2026-12-10T13:30:00Z" and "<p>" not in r[0]["summary"]
    a = N.parse_feed(ATOM, "gnw")
    assert a[0]["url"] == "https://www.globenewswire.com/news/delta" and a[0]["published"] == "2026-12-09T10:00:00Z"


def test_rejects_entity_expansion():
    with pytest.raises(ValueError):
        N.parse_feed('<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x "y">]><rss/>', "x")


def test_tagging_and_tickers():
    items = [N.tag_item(i, ["acquired", "merger", "definitive agreement"]) for i in N.parse_feed(RSS + "", "prn")]
    assert items[0]["ma"] and items[0]["tickers"] == ["ALP"]
    assert not items[1]["ma"] and items[1]["tickers"] == []


def test_dedupe_by_normalized_url_and_retention():
    now = datetime(2026, 12, 11, tzinfo=UTC)
    old = {"title": "veche", "url": "https://x.com/old", "published": "2026-10-01T00:00:00Z"}
    a = {"title": "a", "url": "https://X.com/a/?utm_source=rss", "published": "2026-12-10T00:00:00Z"}
    a_dup = {"title": "a2", "url": "https://x.com/a", "published": "2026-12-10T00:00:00Z"}
    merged, added = N.merge_news([old], [a, a_dup], retention_days=30, max_items=100, now=now)
    assert added == 1 and [m["title"] for m in merged] == ["a"]


def test_run_job_with_mock_feeds(ddir, router, monkeypatch):
    monkeypatch.delenv("FINNHUB_API_KEY", raising=False)
    router.add("prn.example", RSS.encode())
    router.add("gnw.example", ATOM.encode())
    router.add("broken.example", b"<html>not a feed")
    client = HttpClient("t", rate_per_second=1000, transport=router.transport(), sleep=lambda s: None, max_attempts=1)
    feeds = [{"id": "prn", "url": "https://prn.example/rss"}, {"id": "gnw", "url": "https://gnw.example/atom"},
             {"id": "bad", "url": "https://broken.example/rss"}]
    N.run_job(client=client, feeds=feeds)
    N.run_job(client=client, feeds=feeds)   # a doua oară: nimic dublat
    data = json.loads((ddir / "news.json").read_text())
    assert len(data["items"]) == 3 and data["feeds"]["bad"] == "eroare"
    run = json.loads((ddir / "job_runs.json").read_text())["runs"][-1]
    assert run["status"] == "warning" and run["stats"]["added"] == 0
