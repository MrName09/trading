"""F6 – știrile legate de fiecare tranzacție urmărită → data/deal_news.json.

Potrivirea folosește știrile deja ingerate (news.json) și, opțional, endpoint-ul gratuit Finnhub
`/company-news` (cel mult o cerere pe tranzacție la `finnhub_refresh_hours`). Criterii, cu scor:
  ticker de bursă din text „(NYSE: XYZ)” = 5 · „$XYZ” sau „(XYZ)” = 4 · numele țintei/alias în titlu = 4,
  în rezumat = 3 · știre Finnhub pe companie = 3 · ticker simplu în titlu = 3 (2 pentru tickere de 3 litere)
  · numele cumpărătorului = 1.
Se salvează doar titlu, sursă, dată, link și rezumatul scurt din feed (max. 300 de caractere).
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any

from src.common import risk
from src.common.config import data_dir, get_secret, load_settings
from src.common.deals import active_deals, deal_key
from src.common.http import HttpClient, HttpError
from src.common.jobs import JobRun
from src.common.storage import iso, parse_iso, read_items, read_json, write_json
from src.ingest.news import APP_UA, normalize_url, parse_finnhub_news

SUFFIXES = {"inc", "incorporated", "corp", "corporation", "co", "company", "ltd", "limited", "plc", "llc", "lp",
            "holdings", "holding", "group", "sa", "nv", "ag", "the"}


def normalize_name(name: str | None) -> str:
    s = re.sub(r"\([^)]*\)", " ", (name or "").lower()).replace("&", " and ")
    words = re.sub(r"[^\w\s]", " ", s).split()
    while words and words[-1] in SUFFIXES:
        words.pop()
    while words and words[0] == "the":
        words.pop(0)
    return " ".join(words)


def _norm_text(text: str) -> str:
    return " " + " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split()) + " "


def deal_aliases(deal: dict[str, Any]) -> list[str]:
    names = [normalize_name(deal.get("target_name"))] + [normalize_name(a) for a in deal.get("aliases") or []]
    return [n for n in dict.fromkeys(names) if n and (len(n.split()) >= 2 or len(n) >= 6)]


def score_item(item: dict[str, Any], deal: dict[str, Any], aliases: list[str], ignore: set[str]
               ) -> tuple[int, list[str]]:
    t = deal["target_ticker"].upper()
    title, summary = item.get("title") or "", item.get("summary") or ""
    score, why = 0, []
    if t in (item.get("tickers") or []):
        score, why = score + 5, why + ["ticker de bursă"]
    elif re.search(rf"(?:\${t}\b|\({t}\))", f"{title} {summary}"):
        score, why = score + 4, why + ["ticker în text"]
    elif t not in ignore and len(t) >= 3 and re.search(rf"(?<![\w$]){t}(?![\w])", title):
        score, why = score + (3 if len(t) >= 4 else 2), why + ["ticker în titlu"]
    nt, ns = _norm_text(title), _norm_text(summary)
    for a in aliases:
        if f" {a} " in nt:
            score, why = score + 4, why + [f"nume în titlu: {a}"]
            break
        if f" {a} " in ns:
            score, why = score + 3, why + [f"nume în rezumat: {a}"]
            break
    if item.get("company_feed") == t:
        score, why = score + 3, why + ["Finnhub (știri pe companie)"]
    acq = normalize_name(deal.get("acquirer_name"))
    if score and acq and len(acq.split()) >= 2 and f" {acq} " in nt + ns:
        score, why = score + 1, why + ["cumpărător"]
    return score, why


def slim(item: dict[str, Any], score: int, why: list[str]) -> dict[str, Any]:
    return {"id": item.get("id") or normalize_url(item["url"]), "title": item.get("title"),
            "source": item.get("source"), "published": item.get("published") or item.get("fetched_at"),
            "url": item.get("url"), "summary": (item.get("summary") or "")[:300],
            "match_score": score, "match_reasons": why, "risk_tags": item.get("risk_tags") or []}


def fetch_company_news(client: HttpClient, key: str, ticker: str, days_back: int, now: datetime
                       ) -> list[dict[str, Any]]:
    params = {"symbol": ticker, "from": (now - timedelta(days=days_back)).date().isoformat(),
              "to": now.date().isoformat()}
    body = client.get_ok("https://finnhub.io/api/v1/company-news", params=params, headers={"X-Finnhub-Token": key})
    items = parse_finnhub_news(json.loads(body))
    for it in items:
        it["company_feed"] = ticker
    return items


def run_job(client: HttpClient | None = None, now: datetime | None = None) -> None:
    settings = load_settings()
    cfg = settings["deal_news"]
    ddir = data_dir()
    path = ddir / "deal_news.json"
    with JobRun("deal_news") as job:
        now = now or datetime.now(UTC)
        prev = read_json(path, default={}) or {}
        finn_last: dict[str, str] = prev.get("finnhub_last", {})
        deals = active_deals(ddir)
        news = read_items(ddir / "news.json", "items")
        rules = risk.compile_rules()
        ignore = {w.upper() for w in cfg["ignore_ticker_words"]}
        key = get_secret("FINNHUB_API_KEY") if cfg.get("finnhub_company_news") else None
        own = client is None and bool(key)
        if own:
            client = HttpClient(APP_UA, rate_per_second=1.0, max_attempts=2)
        out: dict[str, Any] = {}
        cutoff = now - timedelta(days=int(cfg["retention_days"]))
        try:
            for deal in deals:
                k, t = deal_key(deal), deal["target_ticker"]
                pool = list(news)
                last = parse_iso(finn_last.get(t))
                if key and client and (not last or now - last >= timedelta(hours=float(cfg["finnhub_refresh_hours"]))):
                    try:
                        extra = fetch_company_news(client, key, t, int(cfg["finnhub_days_back"]), now)
                        for it in extra:
                            it["risk_tags"] = risk.tag_text(f"{it.get('title', '')} {it.get('summary', '')}", rules)
                        pool += extra
                        finn_last[t] = iso(now)
                    except (HttpError, ValueError) as exc:
                        job.warn(f"{t}: Finnhub company-news indisponibil: {exc}")
                aliases = deal_aliases(deal)
                old = {normalize_url(i["url"]): i for i in (prev.get("deals", {}).get(k) or {}).get("items", [])}
                for it in pool:
                    if not it.get("url"):
                        continue
                    sc, why = score_item(it, deal, aliases, ignore)
                    u = normalize_url(it["url"])
                    if sc >= int(cfg["min_score"]) and (u not in old or sc > old[u]["match_score"]):
                        old[u] = slim(it, sc, why)
                items = [i for i in old.values() if (parse_iso(i.get("published")) or now) >= cutoff]
                for i in items:   # etichetele urmează regulile curente din config
                    i["risk_tags"] = risk.tag_text(f"{i.get('title') or ''} {i.get('summary') or ''}", rules)
                items.sort(key=lambda i: i.get("published") or "", reverse=True)
                items = items[: int(cfg["max_items_per_deal"])]
                out[k] = {"ticker": t, "target_name": deal.get("target_name"), "aliases": aliases,
                          "items": items, "risk_summary": risk.summarize(items)}
        finally:
            if own and client:
                client.close()
        write_json(path, {"schema_version": 1, "generated_at": iso(now), "deals": out, "finnhub_last": finn_last})
        job.stats.update({"deals": len(out), "items": sum(len(v["items"]) for v in out.values()),
                          "requests": client.request_count if client else 0})
        job.message = f"Știri potrivite: {job.stats['items']} pentru {len(out)} tranzacții"
