"""Ingestia EDGAR: filing-uri recente legate de achiziții → data/candidates.json.

Surse oficiale SEC folosite:
  * indexul zilnic pe tip de formular: /Archives/edgar/daily-index/AAAA/QTRn/form.AAAALLZZ.idx
  * feed-ul Atom „current events”: /cgi-bin/browse-edgar?action=getcurrent&type=...&output=atom
  * fișierul oficial CIK → ticker: /files/company_tickers.json
  * documentul de depunere complet (.txt), citit DOAR parțial (antet SGML + începutul textului)

Reguli respectate: User-Agent declarat (SEC_USER_AGENT), max. 5 cereri/s, reîncercări cu pauze
crescătoare, idempotență (filing-urile deja procesate sunt ținute minte în data/edgar_state.json).
Fără interpretare AI: doar un filtru euristic pe cuvinte-cheie.
"""

from __future__ import annotations

import argparse
import html
import json
import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from src.common.config import data_dir, load_settings, sec_user_agent
from src.common.http import HttpClient, HttpError
from src.common.jobs import JobRun, setup_logging
from src.common.storage import envelope, iso, parse_iso, read_items, read_json, write_json

log = logging.getLogger(__name__)

SEC = "https://www.sec.gov"
TICKERS_URL = f"{SEC}/files/company_tickers.json"
ATOM_NS = "{http://www.w3.org/2005/Atom}"
ACCESSION_RE = re.compile(r"\b(\d{10}-\d{2}-\d{6})\b")

# Descrierile din antetul SEC („ITEM INFORMATION:”) → numărul Item-ului 8-K
ITEM_DESCRIPTIONS = {
    "entry into a material definitive agreement": "1.01",
    "termination of a material definitive agreement": "1.02",
    "completion of acquisition or disposition of assets": "2.01",
    "changes in control of registrant": "5.01",
    "other events": "8.01",
    "regulation fd disclosure": "7.01",
    "financial statements and exhibits": "9.01",
    "results of operations and financial condition": "2.02",
    "material modification to rights of security holders": "3.03",
    "notice of delisting or failure to satisfy a continued listing rule or standard; transfer of listing": "3.01",
}


# ---------------------------------------------------------------- parsare (funcții pure, testate)

@dataclass
class FilingRef:
    accession: str
    form: str
    company: str
    cik: int
    date_filed: str              # AAAA-LL-ZZ
    filename: str                # edgar/data/<cik>/<accession>.txt
    source: str = "daily-index"
    items: list[str] = field(default_factory=list)

    @property
    def txt_url(self) -> str:
        return f"{SEC}/Archives/{self.filename}"

    @property
    def index_url(self) -> str:
        return filing_index_url(self.cik, self.accession)


def filing_index_url(cik: int, accession: str) -> str:
    return f"{SEC}/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/{accession}-index.htm"


def daily_index_url(day: date) -> str:
    quarter = (day.month - 1) // 3 + 1
    return f"{SEC}/Archives/edgar/daily-index/{day.year}/QTR{quarter}/form.{day:%Y%m%d}.idx"


_IDX_LINE = re.compile(
    r"^(?P<form>\S.*?)\s{2,}(?P<company>.+?)\s{2,}(?P<cik>\d{1,10})\s+(?P<date>\d{8})\s+(?P<file>edgar/data/\S+)\s*$"
)


def parse_daily_index(text: str, forms: set[str]) -> list[FilingRef]:
    """Parsează un fișier form.AAAALLZZ.idx; păstrează doar formularele cerute."""
    out: list[FilingRef] = []
    started = False
    for line in text.splitlines():
        if not started:
            if line.startswith("-----"):
                started = True
            continue
        m = _IDX_LINE.match(line.rstrip())
        if not m:
            continue
        form = m["form"].strip()
        if form not in forms:
            continue
        acc = ACCESSION_RE.search(m["file"])
        if not acc:
            continue
        d = m["date"]
        out.append(FilingRef(
            accession=acc.group(1), form=form, company=m["company"].strip(), cik=int(m["cik"]),
            date_filed=f"{d[:4]}-{d[4:6]}-{d[6:]}", filename=m["file"],
        ))
    return out


def current_feed_url(form: str, count: int) -> str:
    from urllib.parse import urlencode
    query = urlencode({"action": "getcurrent", "type": form, "company": "", "dateb": "",
                       "owner": "include", "start": 0, "count": count, "output": "atom"})
    return f"{SEC}/cgi-bin/browse-edgar?{query}"


_TITLE_RE = re.compile(r"^(?P<form>.+?) - (?P<company>.+) \((?P<cik>\d{10})\) \((?P<role>[^)]+)\)\s*$")
_ITEMS_RE = re.compile(r"Item\s+(\d\.\d\d)", re.I)


def safe_xml(text: str) -> ET.Element:
    """Parsează XML refuzând DOCTYPE/ENTITY (protecție împotriva expansiunilor de entități)."""
    head = text[:4096].upper()
    if "<!DOCTYPE" in head or "<!ENTITY" in head:
        raise ValueError("XML cu DOCTYPE/ENTITY refuzat")
    return ET.fromstring(text)  # noqa: S314 – conținutul a fost verificat mai sus


def parse_current_feed(xml_text: str, forms: set[str]) -> list[FilingRef]:
    root = safe_xml(xml_text)
    out: dict[str, FilingRef] = {}
    for entry in root.iter(f"{ATOM_NS}entry"):
        title = (entry.findtext(f"{ATOM_NS}title") or "").strip()
        summary = html.unescape(entry.findtext(f"{ATOM_NS}summary") or "")
        link = entry.find(f"{ATOM_NS}link")
        href = link.get("href", "") if link is not None else ""
        m = _TITLE_RE.match(title)
        acc = ACCESSION_RE.search(summary) or ACCESSION_RE.search(href)
        if not m or not acc:
            continue
        form = m["form"].strip()
        if form not in forms:
            continue
        filed = re.search(r"Filed:\s*</?b?>?\s*(\d{4}-\d{2}-\d{2})", summary) or re.search(
            r"(\d{4}-\d{2}-\d{2})", entry.findtext(f"{ATOM_NS}updated") or "")
        cik = int(m["cik"])
        accession = acc.group(1)
        ref = out.get(accession)
        if ref is None or m["role"].lower() == "subject":
            out[accession] = FilingRef(
                accession=accession, form=form, company=m["company"].strip(), cik=cik,
                date_filed=filed.group(1) if filed else "",
                filename=f"edgar/data/{cik}/{accession}.txt", source="current-feed",
                items=sorted(set(_ITEMS_RE.findall(summary))),
            )
    return list(out.values())


def _header_block(header: str, label: str) -> dict[str, Any] | None:
    m = re.search(rf"^{label}:\s*$(.*?)(?=^\S[^\n]*:\s*$|\Z)", header, re.M | re.S)
    if not m:
        return None
    block = m.group(1)
    name = re.search(r"COMPANY CONFORMED NAME:\s*(.+)", block)
    cik = re.search(r"CENTRAL INDEX KEY:\s*(\d+)", block)
    if not name or not cik:
        return None
    return {"name": name.group(1).strip(), "cik": int(cik.group(1))}


def parse_sec_header(raw: str) -> dict[str, Any]:
    """Extrage din antetul SGML: tipul, data, Item-urile 8-K, compania țintă (SUBJECT) și depunătorul."""
    end = raw.find("</SEC-HEADER>")
    header = raw[: end if end != -1 else 20000]
    form = re.search(r"CONFORMED SUBMISSION TYPE:\s*(.+)", header)
    filed = re.search(r"FILED AS OF DATE:\s*(\d{8})", header)
    items = []
    for desc in re.findall(r"ITEM INFORMATION:\s*(.+)", header):
        code = ITEM_DESCRIPTIONS.get(desc.strip().lower())
        if code:
            items.append(code)
    subject = _header_block(header, "SUBJECT COMPANY")
    filer = _header_block(header, "FILER") or _header_block(header, "FILED BY")
    return {
        "form": form.group(1).strip() if form else None,
        "filed": f"{filed.group(1)[:4]}-{filed.group(1)[4:6]}-{filed.group(1)[6:]}" if filed else None,
        "items": sorted(set(items)),
        "subject": subject,
        "filer": filer,
    }


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def extract_document_text(raw: str) -> str:
    """Textul primului document din depunere, fără HTML, cu spațiile comprimate."""
    start = raw.find("<TEXT>")
    body = raw[start + 6:] if start != -1 else raw
    end = body.find("</TEXT>")
    if end != -1:
        body = body[:end]
    body = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", body)
    body = re.sub(r"(?is)<ix:header>.*?</ix:header>", " ", body)
    text = html.unescape(_TAG_RE.sub(" ", body)).replace("\xa0", " ")
    return _WS_RE.sub(" ", text).strip()


def score_text(text: str, keywords: dict[str, int], negative: dict[str, int]) -> tuple[int, list[str]]:
    low = text.lower()
    score, matched = 0, []
    for kw, weight in {**keywords, **negative}.items():
        if kw.lower() in low:
            score += int(weight)
            matched.append(kw)
    return score, matched


def keyword_context(text: str, matched: list[str], keywords: dict[str, int], width: int = 300) -> str:
    """Un fragment scurt în jurul celui mai „greu” cuvânt-cheie găsit."""
    positive = [k for k in matched if keywords.get(k, 0) > 0]
    if not positive:
        return ""
    best = max(positive, key=lambda k: keywords[k])
    pos = text.lower().find(best.lower())
    start = max(0, pos - width // 2)
    return ("…" if start else "") + text[start:start + width].strip() + "…"


# ---------------------------------------------------------------- CIK → ticker

class TickerMap:
    def __init__(self, mapping: dict[int, list[str]] | None = None):
        self.mapping = mapping or {}

    @classmethod
    def from_json(cls, payload: dict[str, Any]) -> TickerMap:
        mapping: dict[int, list[str]] = {}
        rows = payload.values() if isinstance(payload, dict) else payload
        for row in rows:
            try:
                mapping.setdefault(int(row["cik_str"]), []).append(str(row["ticker"]).upper())
            except (KeyError, TypeError, ValueError):
                continue
        return cls(mapping)

    def primary(self, cik: int | None) -> str | None:
        tickers = self.mapping.get(int(cik)) if cik is not None else None
        return tickers[0] if tickers else None

    def all(self, cik: int | None) -> list[str]:
        return list(self.mapping.get(int(cik), [])) if cik is not None else []


def load_ticker_map(client: HttpClient, cache_dir: Path, max_age_hours: int = 24) -> TickerMap:
    cache = cache_dir / "company_tickers.json"
    if cache.exists():
        age = datetime.now(UTC).timestamp() - cache.stat().st_mtime
        if age < max_age_hours * 3600:
            return TickerMap.from_json(json.loads(cache.read_text(encoding="utf-8")))
    body = client.get_ok(TICKERS_URL)
    payload = json.loads(body)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(payload), encoding="utf-8")
    return TickerMap.from_json(payload)


# ---------------------------------------------------------------- orchestrare

def recent_weekdays(today: date, n: int) -> list[date]:
    """Ultimele n zile lucrătoare (luni–vineri), inclusiv azi dacă e zi lucrătoare, cele noi primele."""
    days: list[date] = []
    d = today
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d -= timedelta(days=1)
    return days


class EdgarIngestor:
    def __init__(self, client: HttpClient, settings: dict[str, Any] | None = None,
                 ddir: Path | None = None, ticker_map: TickerMap | None = None):
        self.client = client
        self.cfg = (settings or load_settings())["edgar"]
        self.ddir = ddir or data_dir()
        self.forms = set(self.cfg["forms"])
        self.ticker_map = ticker_map
        self.state_path = self.ddir / "edgar_state.json"
        self.cand_path = self.ddir / "candidates.json"
        self.state = read_json(self.state_path, default=None) or {"seen": {}, "indexes_done": []}
        self.candidates = {c["accession"]: c for c in read_items(self.cand_path, "candidates")}
        self.stats = {"listed": 0, "new": 0, "fetched": 0, "skipped_items": 0, "candidates_new": 0,
                      "fetch_errors": 0, "index_missing": 0}
        self.warnings: list[str] = []

    # --- listare
    def list_daily(self, days: list[date]) -> list[FilingRef]:
        refs: list[FilingRef] = []
        done = set(self.state.get("indexes_done", []))
        for day in days:
            key = day.isoformat()
            if key in done:
                continue
            status, body, _ = self.client.get(daily_index_url(day))
            self.stats.setdefault("index_status", {})[key] = status   # diagnostic: codul HTTP pe zi
            if status != 200:
                self.stats["index_missing"] += 1
                log.info("Index zilnic indisponibil pentru %s (HTTP %s) – normal în weekend/sărbători "
                         "sau înainte de ~22:00 ET", key, status)
                continue
            refs.extend(parse_daily_index(body.decode("latin-1"), self.forms))
            if day < datetime.now(UTC).date():   # indexul zilei curente poate fi încă incomplet
                done.add(key)
        self.state["indexes_done"] = sorted(done)[-60:]
        return refs

    def list_current(self) -> list[FilingRef]:
        refs: list[FilingRef] = []
        for form in sorted(self.forms):
            try:
                body = self.client.get_ok(current_feed_url(form, int(self.cfg["current_feed_count"])))
                refs.extend(parse_current_feed(body.decode("utf-8", "replace"), self.forms))
            except (HttpError, ValueError, ET.ParseError) as exc:
                self.warnings.append(f"Feed curent {form} indisponibil: {exc}")
        return refs

    # --- procesare
    def process(self, ref: FilingRef) -> dict[str, Any] | None:
        wanted_items = set(self.cfg["eight_k_items"])
        if ref.form == "8-K" and ref.items and not wanted_items & set(ref.items):
            self.stats["skipped_items"] += 1
            return None
        body = self.client.get_ok(ref.txt_url, max_bytes=int(self.cfg["scan_bytes"]))
        self.stats["fetched"] += 1
        raw = body.decode("utf-8", "replace")
        header = parse_sec_header(raw)
        items = sorted(set(ref.items) | set(header["items"]))
        if ref.form == "8-K" and not wanted_items & set(items):
            self.stats["skipped_items"] += 1
            return None
        text = extract_document_text(raw)
        score, matched = score_text(text, self.cfg["keywords"], self.cfg.get("negative_keywords", {}))
        if score < int(self.cfg["candidate_threshold"]):
            return None
        target = header["subject"] or header["filer"] or {"name": ref.company, "cik": ref.cik}
        filer = header["filer"] or {"name": ref.company, "cik": ref.cik}
        tm = self.ticker_map or TickerMap()
        return {
            "accession": ref.accession,
            "form": ref.form,
            "filed_date": header["filed"] or ref.date_filed,
            "company_name": target["name"],
            "cik": target["cik"],
            "ticker": tm.primary(target["cik"]),
            "all_tickers": tm.all(target["cik"]),
            "filer_name": filer["name"],
            "filer_cik": filer["cik"],
            "filer_ticker": tm.primary(filer["cik"]),
            "items": items,
            "score": score,
            "matched_keywords": matched,
            "snippet": text[: int(self.cfg["snippet_chars"])],
            "context": keyword_context(text, matched, self.cfg["keywords"]),
            "url_index": ref.index_url,
            "url_txt": ref.txt_url,
            "source": ref.source,
            "found_at": iso(),
            "status": "new",
        }

    def run(self, backfill_days: int, include_current: bool = True, today: date | None = None) -> dict:
        today = today or datetime.now(UTC).date()
        refs = self.list_daily(recent_weekdays(today, backfill_days))
        if include_current:
            refs = self.list_current() + refs   # feed-ul curent primul: are Item-urile 8-K
        seen: dict[str, str] = self.state.setdefault("seen", {})
        pending: dict[str, dict] = self.state.setdefault("pending", {})
        refs += [FilingRef(**{k: v for k, v in p.items() if k != "attempts"}) for p in pending.values()]
        unique: dict[str, FilingRef] = {}
        for ref in refs:
            unique.setdefault(ref.accession, ref)
        self.stats["listed"] = len(unique)
        for acc, ref in unique.items():
            if acc in seen or acc in self.candidates:
                continue
            self.stats["new"] += 1
            try:
                cand = self.process(ref)
            except HttpError as exc:
                self.stats["fetch_errors"] += 1
                attempts = int(pending.get(acc, {}).get("attempts", 0)) + 1
                if attempts >= 5:
                    self.warnings.append(f"Renunț la {acc} după {attempts} încercări: {exc}")
                    pending.pop(acc, None)
                    seen[acc] = today.isoformat()
                else:
                    self.warnings.append(f"Nu am putut citi {acc} (încercarea {attempts}): {exc}")
                    pending[acc] = {**asdict(ref), "attempts": attempts}   # se reîncearcă data viitoare
                continue
            pending.pop(acc, None)
            seen[acc] = today.isoformat()
            if cand:
                self.candidates[acc] = cand
                self.stats["candidates_new"] += 1
        self._prune(today)
        self._save()
        return self.stats

    def _prune(self, today: date) -> None:
        keep_seen = today - timedelta(days=int(self.cfg["seen_retention_days"]))
        self.state["seen"] = {a: d for a, d in self.state["seen"].items() if d >= keep_seen.isoformat()}
        cutoff = datetime.now(UTC) - timedelta(days=int(self.cfg["candidates_retention_days"]))
        self.candidates = {a: c for a, c in self.candidates.items()
                           if (parse_iso(c.get("found_at")) or cutoff) >= cutoff}

    def _save(self) -> None:
        self.state["updated_at"] = iso()
        write_json(self.state_path, self.state)
        items = sorted(self.candidates.values(), key=lambda c: (c.get("filed_date") or "", c["accession"]),
                       reverse=True)
        write_json(self.cand_path, envelope("candidates", items))


def run_job(backfill_days: int | None = None, include_current: bool = True,
            client: HttpClient | None = None) -> None:
    settings = load_settings()
    with JobRun("edgar") as job:
        ua = sec_user_agent()   # ridică ConfigError → rularea este refuzată și înregistrată ca eroare
        own = client is None
        client = client or HttpClient(ua, rate_per_second=float(settings["edgar"]["max_requests_per_second"]))
        try:
            try:
                ticker_map = load_ticker_map(client, data_dir() / "cache")
            except (HttpError, ValueError) as exc:
                job.warn(f"Fișierul CIK→ticker indisponibil ({exc}); continui fără tickere")
                ticker_map = TickerMap()
            ing = EdgarIngestor(client, settings, ticker_map=ticker_map)
            days = backfill_days or int(settings["edgar"]["backfill_days_default"])
            stats = ing.run(days, include_current=include_current)
            stats["requests"] = client.request_count
            job.stats.update(stats)
            for w in ing.warnings[:20]:
                job.warn(w)
            job.message = f"{stats['candidates_new']} candidați noi din {stats['new']} filing-uri noi"
        finally:
            if own:
                client.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingestie EDGAR")
    parser.add_argument("--backfill-days", type=int, default=None,
                        help="câte zile lucrătoare din indexul zilnic să fie (re)verificate")
    parser.add_argument("--no-current", action="store_true", help="nu citi feed-ul curent")
    args = parser.parse_args()
    setup_logging()
    run_job(args.backfill_days, include_current=not args.no_current)


if __name__ == "__main__":
    main()
