"""Ingestia știrilor: RSS gratuit (Business Wire, PR Newswire, GlobeNewswire) + opțional Finnhub.

Rezultat: data/news.json – deduplicat după URL, marcat cu cuvinte-cheie M&A, păstrat 30 de zile.
Se citesc doar feed-urile cu enabled: true din config/feeds.yaml (vezi scripts/check_feeds.py).
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import logging
import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import yaml

from src.common import risk
from src.common.config import CONFIG_DIR, data_dir, get_secret, load_settings
from src.common.http import HttpClient, HttpError
from src.common.jobs import JobRun, setup_logging
from src.common.storage import envelope, iso, parse_iso, read_items, write_json
from src.ingest.edgar import safe_xml

log = logging.getLogger(__name__)

APP_UA = "Mozilla/5.0 (compatible; merger-arb-site/0.1; RSS reader)"
ATOM = "{http://www.w3.org/2005/Atom}"
TICKER_IN_TEXT = re.compile(r"\((?:NYSE|NASDAQ|Nasdaq|NYSE American|NYSE MKT)\s*:\s*([A-Z][A-Z.\-]{0,6})\)")
TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "rss", "feedref"}


def normalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() not in TRACKING_PARAMS]
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), urlencode(query), ""))


def _clean(text: str | None) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def _date(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip()
    try:
        return iso(parsedate_to_datetime(value))
    except (TypeError, ValueError, IndexError):
        pass
    dt = parse_iso(value)
    return iso(dt) if dt else None


def parse_feed(xml_text: str, source: str) -> list[dict[str, Any]]:
    """Parsează RSS 2.0 sau Atom în elemente {title, url, published, summary, source}."""
    root = safe_xml(xml_text)
    items: list[dict[str, Any]] = []
    for it in root.iter("item"):
        link = (it.findtext("link") or it.findtext("guid") or "").strip()
        if link:
            items.append({"title": _clean(it.findtext("title")), "url": link,
                          "published": _date(it.findtext("pubDate")),
                          "summary": _clean(it.findtext("description"))[:600], "source": source})
    for entry in root.iter(f"{ATOM}entry"):
        link_el = entry.find(f"{ATOM}link[@rel='alternate']")
        if link_el is None:
            link_el = entry.find(f"{ATOM}link")
        link = link_el.get("href", "").strip() if link_el is not None else ""
        if link:
            items.append({"title": _clean(entry.findtext(f"{ATOM}title")), "url": link,
                          "published": _date(entry.findtext(f"{ATOM}published") or entry.findtext(f"{ATOM}updated")),
                          "summary": _clean(entry.findtext(f"{ATOM}summary") or entry.findtext(f"{ATOM}content"))[:600],
                          "source": source})
    return items


def parse_finnhub_news(payload: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for n in payload if isinstance(payload, list) else []:
        url = n.get("url")
        if not url:
            continue
        ts = n.get("datetime")
        out.append({"title": _clean(n.get("headline")), "url": url,
                    "published": iso(datetime.fromtimestamp(int(ts), UTC)) if ts else None,
                    "summary": _clean(n.get("summary"))[:600], "source": f"finnhub:{n.get('source', '')}".rstrip(":")})
    return out


def tag_item(item: dict[str, Any], keywords: list[str]) -> dict[str, Any]:
    text = f"{item.get('title', '')} {item.get('summary', '')}"
    low = text.lower()
    matched = [k for k in keywords if k.lower() in low]
    item["ma"] = bool(matched)
    item["ma_keywords"] = matched
    item["tickers"] = sorted(set(TICKER_IN_TEXT.findall(text)))
    item["id"] = hashlib.sha1(normalize_url(item["url"]).encode(), usedforsecurity=False).hexdigest()[:16]
    return item


def merge_news(existing: list[dict[str, Any]], new: list[dict[str, Any]], retention_days: int,
               max_items: int, now: datetime | None = None) -> tuple[list[dict[str, Any]], int]:
    now = now or datetime.now(UTC)
    by_url: dict[str, dict[str, Any]] = {normalize_url(i["url"]): i for i in existing}
    added = 0
    for item in new:
        key = normalize_url(item["url"])
        if key in by_url:
            continue
        item.setdefault("fetched_at", iso(now))
        by_url[key] = item
        added += 1
    cutoff = now - timedelta(days=retention_days)

    def when(i: dict[str, Any]) -> datetime:
        return parse_iso(i.get("published")) or parse_iso(i.get("fetched_at")) or now

    kept = [i for i in by_url.values() if when(i) >= cutoff]
    kept.sort(key=when, reverse=True)
    return kept[:max_items], added


def load_feeds(path: Path | None = None) -> list[dict[str, Any]]:
    data = yaml.safe_load((path or CONFIG_DIR / "feeds.yaml").read_text(encoding="utf-8")) or {}
    return [f for f in data.get("feeds", []) if f.get("enabled")]


def run_job(client: HttpClient | None = None, feeds: list[dict[str, Any]] | None = None) -> None:
    cfg = load_settings()["news"]
    path = data_dir() / "news.json"
    with JobRun("news") as job:
        own = client is None
        client = client or HttpClient(APP_UA, rate_per_second=2.0, max_attempts=3)
        try:
            collected: list[dict[str, Any]] = []
            feed_status: dict[str, str] = {}
            for feed in feeds if feeds is not None else load_feeds():
                try:
                    body = client.get_ok(feed["url"])
                    items = parse_feed(body.decode("utf-8", "replace"), feed["id"])
                    collected.extend(items)
                    feed_status[feed["id"]] = f"ok ({len(items)})"
                except (HttpError, ValueError, ET.ParseError) as exc:
                    feed_status[feed["id"]] = "eroare"
                    job.warn(f"Feed {feed['id']} indisponibil: {exc}")
            key = get_secret("FINNHUB_API_KEY")
            if key:
                try:
                    body = client.get_ok("https://finnhub.io/api/v1/news", params={"category": "merger"},
                                         headers={"X-Finnhub-Token": key})
                    fitems = parse_finnhub_news(json.loads(body))
                    collected.extend(fitems)
                    feed_status["finnhub"] = f"ok ({len(fitems)})"
                except (HttpError, ValueError) as exc:
                    feed_status["finnhub"] = "eroare"
                    job.warn(f"Finnhub news indisponibil: {exc}")
            tagged = [tag_item(i, cfg["ma_keywords"]) for i in collected if i.get("url", "").startswith("http")]
            merged, added = merge_news(read_items(path, "items"), tagged, int(cfg["retention_days"]),
                                       int(cfg["max_items"]))
            rules = risk.compile_rules()
            for item in merged:       # F7: etichete de risc (recalculate la fiecare rulare, după config)
                item["risk_tags"] = risk.tag_text(f"{item.get('title', '')} {item.get('summary', '')}", rules)
            write_json(path, envelope("items", merged, feeds=feed_status))
            job.stats.update({"fetched": len(tagged), "added": added, "total": len(merged),
                              "risk_tagged": sum(1 for i in merged if i.get("risk_tags")),
                              "ma_total": sum(1 for i in merged if i.get("ma")), "feeds": feed_status})
            if feed_status and all(v == "eroare" for v in feed_status.values()):
                job.error("Toate sursele de știri au eșuat")
            job.message = f"{added} știri noi ({len(merged)} în total)"
        finally:
            if own:
                client.close()


def main() -> None:
    argparse.ArgumentParser(description="Ingestie știri").parse_args()
    setup_logging()
    run_job()


if __name__ == "__main__":
    main()
