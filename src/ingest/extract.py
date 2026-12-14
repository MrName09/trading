"""F1 + F3 – extragere pe bază de reguli (fără AI) din textul filing-urilor EDGAR.

Funcții pure, fără rețea: primesc textul (deja fără HTML) și întorc câmpuri structurate.
Fiecare câmp extras are forma:
    {"value": ..., "snippet": "fragmentul exact din document (≤ 200 caractere)",
     "confidence": "mare" | "mediu" | "mic", "verify": True, "url": "...", "note": "..."}
Regula de prudență: dacă regulile nu sunt sigure, `value` rămâne null și câmpul este marcat.
"""

from __future__ import annotations

import calendar
import re
from collections import defaultdict
from datetime import date
from typing import Any

EXTRACTOR_VERSION = 1
SNIPPET_MAX = 200

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
MONTHS["sept"] = 9
DATE_RE = (r"(?P<mon>Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|"
           r"Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?\s+(?P<day>\d{1,2}),?\s+(?P<year>20\d\d)")
DATE_C = re.compile(DATE_RE)
WEEKDAY = r"(?:(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),\s+)?"
# un caracter care nu încheie propoziția („Inc. (the” este permis; „. The” nu)
SC = r"(?:(?!\.\s+[A-Z])[^;])"

CONSIDERATION_LABELS = {"cash": "cash", "stock": "acțiuni", "mixed": "mixt", "unknown": "necunoscut"}
MILESTONE_LABELS = {
    "shareholder_meeting": "Adunarea acționarilor",
    "hsr_expiry": "Expirarea perioadei de așteptare HSR",
    "second_request": "„Second request” (cerere suplimentară antitrust)",
    "outside_date": "Data limită din contract (outside date)",
    "tender_expiry": "Expirarea ofertei publice (tender offer)",
    "expected_close": "Închiderea estimată",
    "regulatory": "Reper de reglementare",
    "other": "Alt reper",
}


# ---------------------------------------------------------------- utilitare

def parse_date(text: str) -> str | None:
    m = DATE_C.search(text or "")
    if not m:
        return None
    mon = MONTHS.get(m["mon"].lower().rstrip("."))
    try:
        return date(int(m["year"]), mon, int(m["day"])).isoformat() if mon else None
    except ValueError:
        return None


def snippet(text: str, start: int, end: int, limit: int = SNIPPET_MAX) -> str:
    """Fragment exact din text în jurul [start, end), de maximum `limit` caractere."""
    span = end - start
    if span >= limit:
        return text[start:start + limit].strip()
    pad = (limit - span) // 2
    a, b = max(0, start - pad), min(len(text), end + pad)
    if a > 0 and " " in text[a:start]:
        a = text.index(" ", a) + 1             # nu tăiem cuvinte la început
    if b < len(text) and " " in text[end:b]:
        b = text.rindex(" ", end, b)           # nici la sfârșit
    return text[a:b].strip()


def field(value: Any, text: str = "", start: int = 0, end: int = 0, confidence: str = "mic",
          url: str | None = None, note: str | None = None, snip: str | None = None) -> dict[str, Any]:
    return {"value": value,
            "snippet": snip if snip is not None else (snippet(text, start, end) if text and end > start else None),
            "confidence": confidence, "verify": True, "url": url, "note": note}


def empty(note: str, url: str | None = None) -> dict[str, Any]:
    return field(None, confidence="mic", url=url, note=note)


# sfârșit de propoziție: „. ” urmat de majusculă, dar nu după abrevieri uzuale (p.m., Inc., Mr. etc.)
_SENT_END = re.compile(r"(?<![ap]\.m)(?<!\bInc)(?<!\bMr)(?<!\bMs)(?<!\bNo)(?<!\bCorp)(?<!\bCo)(?<!\bLtd)"
                       r"(?<!L\.P)(?<!U\.S)(?<!\bSt)\.\s+(?=[A-Z“\"(\[])")


def _sentence_bounds(text: str, pos: int, max_len: int = 400) -> tuple[int, int]:
    lo, hi = max(0, pos - max_len), min(len(text), pos + max_len)
    a = lo
    for m in _SENT_END.finditer(text, lo, pos):
        a = m.end()
    m = _SENT_END.search(text, pos, hi)
    b = m.start() + 1 if m else hi
    return a, b


# ---------------------------------------------------------------- documente din depunerea .txt

_DOC_RE = re.compile(r"<DOCUMENT>(.*?)(?:</DOCUMENT>|\Z)", re.S)
_TYPE_RE = re.compile(r"<TYPE>\s*([^\s<]+(?: [^\s<]+)?)")


def split_documents(raw: str) -> list[tuple[str, str]]:
    """[(TYPE, conținut brut)] pentru fiecare <DOCUMENT> din fișierul de depunere complet."""
    out = []
    for m in _DOC_RE.finditer(raw):
        body = m.group(1)
        t = _TYPE_RE.search(body[:500])
        out.append(((t.group(1).strip().upper() if t else "?"), body))
    return out


def select_documents(docs: list[tuple[str, str]], form: str, exhibit_prefixes: list[str]) -> list[tuple[str, str]]:
    """Documentul principal + anexele de tip EX-99.* (pentru 8-K comunicatul de presă e în Exhibit 99.1)."""
    chosen = []
    for i, (typ, body) in enumerate(docs):
        if i == 0 or typ == form.upper() or any(typ.startswith(p.upper()) for p in exhibit_prefixes):
            chosen.append((typ, body))
    return chosen


# ---------------------------------------------------------------- prețul cash pe acțiune

_MONEY = re.compile(r"(?P<cur>(?:US|C|A|NZ|HK|S)?\$)\s?(?P<num>\d{1,4}(?:,\d{3})*(?:\.\d{1,4})?)(?!\d)")
_FOREIGN = re.compile(r"(?:€|EUR|£|GBP|CHF|¥|JPY|C\$|CAD|A\$|AUD)\s?\d{1,4}(?:[.,]\d{1,4})?\s+(?:per|for each)\s+"
                      r"(?:ordinary\s+)?share", re.I)
_AFTER_STRONG = re.compile(
    r"^\s*(?:per\s+(?:ordinary\s+)?share\s*,?\s*(?:net\s+to\s+the\s+(?:seller|holder)s?\s+)?(?:in\s+cash|cash)"
    r"|in\s+cash\s*,?\s*(?:without\s+interest\s*,?\s*)?(?:for\s+each|per)\s+(?:outstanding\s+)?(?:ordinary\s+)?share"
    r"|per\s+(?:ordinary\s+)?share\s*,?\s*(?:payable\s+)?in\s+cash)", re.I)
_AFTER_PER_SHARE = re.compile(r"^\s*(?:in\s+cash\s*,?\s*)?(?:per|for\s+each)\s+(?:outstanding\s+)?(?:ordinary\s+)?share",
                              re.I)
_BEFORE_GOOD = re.compile(r"(right\s+to\s+receive|merger\s+consideration|offer\s+price|per\s+share\s+price|"
                          r"acquire\s+all|purchase\s+all|consideration\s+of|will\s+receive|to\s+receive)", re.I)
_BEFORE_BAD = re.compile(r"(proposal|proposed|indication|non-binding|preliminary|initial|revised|counter-?proposal|"
                         r"closing\s+price|closed\s+at|trading\s+price|52-week|unaffected|volume[- ]weighted|vwap|"
                         r"premium|low\s+of|high\s+of|price\s+target|implied|range\s+of|between|dividend|"
                         r"exercise\s+price|strike|warrant|book\s+value|net\s+asset)", re.I)
_RANGE_AFTER = re.compile(r"^\s*(?:[-–—]|to|and)\s*\$\s?\d", re.I)
_RANGE_BEFORE = re.compile(r"\$\s?\d[\d,.]*\s*(?:[-–—]|to|and)\s*$", re.I)
_UP_TO = re.compile(r"up\s+to\s*$", re.I)
_LARGE_AMOUNT = re.compile(r"^\s*(?:million|billion|thousand)", re.I)


def find_price_candidates(text: str) -> list[dict[str, Any]]:
    cands = []
    for m in _MONEY.finditer(text):
        before = text[max(0, m.start() - 160):m.start()]
        cut = max(before.rfind(". "), before.rfind("; "))
        if cut != -1:
            before = before[cut + 2:]          # doar propoziția curentă
        after = text[m.end():m.end() + 120]
        if _LARGE_AMOUNT.match(after):
            continue
        num = float(m["num"].replace(",", ""))
        if num <= 0 or num >= 10000:
            continue
        score, flags = 0, set()
        if _AFTER_STRONG.match(after) or _AFTER_PER_SHARE.match(after) and _BEFORE_GOOD.search(before[-100:]):
            score += 3
        elif _AFTER_PER_SHARE.match(after):
            score += 1
        if re.search(r"right\s+to\s+receive", before[-70:], re.I):
            score += 2
        elif _BEFORE_GOOD.search(before[-90:]):
            score += 1
        if _BEFORE_BAD.search(before[-120:]):
            score -= 4
        if _RANGE_AFTER.match(after) or _RANGE_BEFORE.search(before[-25:]):
            flags.add("range")
        if _UP_TO.search(before[-12:]):
            flags.add("up_to")
        if m["cur"] not in ("$", "US$"):
            flags.add("foreign_currency")
        if score >= 3 or (flags and score >= 1):
            cands.append({"value": num, "score": score, "flags": sorted(flags), "start": m.start(), "end": m.end()})
    return cands


def extract_price(text: str, url: str | None = None) -> tuple[dict[str, Any], list[str]]:
    """Prețul cash pe acțiune + steaguri (range, up_to, foreign_currency)."""
    cands = find_price_candidates(text)
    flags: set[str] = set()
    clean = []
    for c in cands:
        if c["flags"]:
            if c["score"] >= 1:
                flags.update(c["flags"])
            continue
        clean.append(c)
    if _FOREIGN.search(text):
        flags.add("foreign_currency")
    if not clean:
        note = "Nu am găsit o formulare clară de tipul „$X per share in cash”."
        if flags:
            note += " Formulări speciale: " + ", ".join(sorted(flags)) + "."
        return empty(note, url), sorted(flags)
    totals: dict[float, int] = defaultdict(int)
    counts: dict[float, int] = defaultdict(int)
    for c in clean:
        totals[c["value"]] += c["score"]
        counts[c["value"]] += 1
    ranked = sorted(totals, key=lambda v: (totals[v], counts[v]), reverse=True)
    best = ranked[0]
    first = next(c for c in clean if c["value"] == best)
    others = [v for v in ranked[1:] if totals[v] >= totals[best] / 2]
    if counts[best] >= 2 and not others:
        conf = "mare"
    elif not others or totals[best] >= 2 * max(totals[v] for v in others):
        conf = "mediu"
    else:
        conf = "mic"
    note_parts = []
    if others:
        note_parts.append("Alte valori găsite: " + ", ".join(f"${v:g}" for v in others[:4]) + ".")
    if flags:
        note_parts.append("Atenție: " + ", ".join(sorted(flags)) + ".")
    if "foreign_currency" in flags or "up_to" in flags or "range" in flags:
        conf = "mic"
    value = best if conf in ("mare", "mediu") else None
    if value is None:
        note_parts.insert(0, f"Valoare nesigură (cel mai probabil ${best:g}) – lăsată goală.")
    return field(value, text, first["start"], first["end"], conf, url, " ".join(note_parts) or None), sorted(flags)


# ---------------------------------------------------------------- tipul contraprestației

_STOCK_SIGNALS = [
    r"exchange\s+ratio",
    r"\d+(?:\.\d+)?\s+(?:shares|of\s+a\s+share)\s+of\s+[^.]{0,80}?(?:common\s+stock|ordinary\s+shares|common\s+shares)"
    r"\s+(?:for\s+each|per)\b",
    r"\ball[- ]stock\b", r"\bstock[- ]for[- ]stock\b",
    r"per\s+share\s+in\s+(?:parent\s+|acquir\w+\s+)?(?:common\s+)?stock",
]
_ELECTION = [r"\belect(?:ion)?\s+to\s+receive\b", r"\bcash\s+election\b", r"\bstock\s+election\b",
             r"subject\s+to\s+(?:pro\s*-?\s*ration|proration)"]
_CVR = r"\bcontingent\s+value\s+rights?\b|\bCVRs?\b"
_CLASS = re.compile(r"\bClass\s+([A-Z])\s+(?:common\s+stock|ordinary\s+shares|common\s+shares|shares)", re.I)


def extract_consideration(text: str, price: dict[str, Any], url: str | None = None
                          ) -> tuple[dict[str, Any], list[str]]:
    flags: list[str] = []
    stock_m = next((m for p in _STOCK_SIGNALS for m in [re.search(p, text, re.I)] if m), None)
    election_m = next((m for p in _ELECTION for m in [re.search(p, text, re.I)] if m), None)
    cvr_m = re.search(_CVR, text)
    classes = sorted({c.upper() for c in _CLASS.findall(text)})
    has_cash = price["value"] is not None or bool(re.search(r"\ball[- ]cash\b", text, re.I))
    if election_m:
        flags.append("election")
    if cvr_m:
        flags.append("cvr")
    if len(classes) >= 2:
        flags.append("multiple_classes")
    if election_m:
        kind, m, conf = "mixed", election_m, "mediu"
    elif stock_m and has_cash:
        kind, m, conf = "mixed", stock_m, "mediu"
    elif stock_m:
        kind, m, conf = "stock", stock_m, "mediu"
    elif has_cash:
        kind, m, conf = "cash", None, ("mare" if price["confidence"] == "mare" else "mediu")
    else:
        kind, m, conf = "unknown", None, "mic"
    note = None
    if "cvr" in flags:
        note = "Include CVR (drept de plată condiționat) – valoarea suplimentară nu este inclusă în preț."
    if kind == "cash" and m is None and price.get("snippet"):
        return field(kind, confidence=conf, url=url, note=note, snip=price["snippet"]), flags
    if m is not None:
        return field(kind, text, m.start(), m.end(), conf, url, note), flags
    return field(kind, confidence=conf, url=url, note=note or "Nu s-a putut stabili tipul contraprestației."), flags


# ---------------------------------------------------------------- perioada de închidere

_CLOSE_TRIGGER = re.compile(
    r"(?:expect(?:s|ed)?|anticipate[sd]?|currently\s+expects?|is\s+expected|are\s+expected|targeted)\b[^.]{0,140}?"
    r"\b(?:to\s+(?:close|be\s+completed|complete|be\s+consummated|consummate|occur)|closing|completion)\b", re.I)
_CLOSE_TRIGGER_2 = re.compile(r"\b(?:closing|completion|consummation)\s+(?:of\s+the\s+(?:merger|transaction|offer|"
                              r"acquisition)\s+)?(?:is|are)\s+(?:currently\s+)?(?:expected|anticipated)", re.I)
_HALF = re.compile(r"\b(first|second|1st|2nd)\s+half\s+(?:of\s+)?(?:(calendar|fiscal)\s+)?(?:year\s+)?(20\d\d)", re.I)
_QUARTER = re.compile(r"\b(first|second|third|fourth|1st|2nd|3rd|4th)\s+(?:(calendar|fiscal)\s+)?quarter\s+(?:of\s+)?"
                      r"(?:(calendar|fiscal)\s+)?(?:year\s+)?(20\d\d)", re.I)
_QSHORT = re.compile(r"\b(?:Q([1-4])\s*(?:of\s+)?(20\d\d)|([1-4])Q\s*(20\d\d))\b")
_EARLY_LATE = re.compile(r"\b(early|mid|late|the\s+end\s+of|end\s+of)[\s-]+(?:(calendar|fiscal)\s+)?(?:year\s+)?(20\d\d)",
                         re.I)
_MONTH_YEAR = re.compile(r"\b(January|February|March|April|May|June|July|August|September|October|November|December)"
                         r"\s+(?:of\s+)?(20\d\d)\b")
_IN_YEAR = re.compile(r"\b(?:in|during|by|before)\s+(?:(calendar|fiscal)\s+)?(?:year\s+)?(20\d\d)\b", re.I)
_ORD = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4}


def _end_of_month(y: int, m: int) -> str:
    return date(y, m, calendar.monthrange(y, m)[1]).isoformat()


def period_to_date(sentence: str) -> tuple[str | None, str | None, str, str | None]:
    """(data propusă, textul perioadei, încredere, notă). Conservator: sfârșitul perioadei."""
    for rx, kind in ((_HALF, "half"), (_QUARTER, "quarter"), (_QSHORT, "qshort"), (_MONTH_YEAR, "month"),
                     (_EARLY_LATE, "earlylate"), (_IN_YEAR, "year")):
        m = rx.search(sentence)
        if not m:
            continue
        txt = m.group(0)
        fiscal = "fiscal" in txt.lower()
        note = "An fiscal – poate diferi de anul calendaristic." if fiscal else None
        if kind == "half":
            y = int(m.group(3))
            d = _end_of_month(y, 6 if _ORD[m.group(1).lower()] == 1 else 12)
            conf = "mic" if fiscal else "mare"
        elif kind == "quarter":
            y = int(m.group(4))
            d = _end_of_month(y, 3 * _ORD[m.group(1).lower()])
            conf = "mic" if fiscal else "mare"
        elif kind == "qshort":
            q, y = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
            d, conf = _end_of_month(int(y), 3 * int(q)), "mare"
        elif kind == "month":
            d, conf = _end_of_month(int(m.group(2)), MONTHS[m.group(1).lower()]), "mare"
        elif kind == "earlylate":
            y, w = int(m.group(3)), m.group(1).lower()
            d = _end_of_month(y, 6 if w == "early" else 9 if w == "mid" else 12)
            conf = "mediu"
            note = (note + " " if note else "") + "Perioadă vagă („early/mid/late”) – am ales sfârșitul ei."
        else:
            d, conf = _end_of_month(int(m.group(2)), 12), "mic"
            note = (note + " " if note else "") + "Doar anul este menționat – am ales 31 decembrie."
        if fiscal:
            conf = "mic"
        return d, txt, conf, note
    return None, None, "mic", None


def extract_closing(text: str, url: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """(perioada în textul original, data propusă)."""
    found = []
    triggers = sorted(list(_CLOSE_TRIGGER.finditer(text)) + list(_CLOSE_TRIGGER_2.finditer(text)),
                      key=lambda m: m.start())
    for m in triggers:
        a, b = _sentence_bounds(text, m.start())
        sent = text[a:b]
        d, period, conf, note = period_to_date(sent)
        if d:
            found.append((d, period, conf, note, a, b))
    if not found:
        msg = "Nu am găsit o perioadă estimată de închidere."
        return empty(msg, url), empty(msg, url)
    rank = {"mare": 0, "mediu": 1, "mic": 2}
    found.sort(key=lambda f: rank[f[2]])
    d, period, conf, note, a, b = found[0]
    distinct = sorted({f[0] for f in found if f[2] == conf})
    if len(distinct) > 1:
        conf = "mic"
        note = (note + " " if note else "") + "Documentul menționează mai multe perioade: " + ", ".join(distinct) + "."
    pos = text.find(period, a)
    period_field = field(period, text, pos, pos + len(period), conf, url, note)
    date_note = "Estimare prudentă: sfârșitul perioadei menționate." + (" " + note if note else "")
    return period_field, field(d, text, pos, pos + len(period), conf, url, date_note)


# ---------------------------------------------------------------- data anunțului

_PR_ON = re.compile(r"On\s+" + DATE_RE + r",\s+[^.]{0,200}?\b(?:issued|announced|released)\b[^.]{0,60}?press\s+release",
                    re.I)
_DATELINE = re.compile(r"[A-Z][A-Za-z .']{2,40},?\s+(?:[A-Z][A-Za-z.]{1,15},?\s+)?" + DATE_RE +
                       r"\s*(?:/\s*PRNewswire\s*/|/\s*(?:PR\s+)?Newswire\s*/|\(?\s*BUSINESS\s+WIRE\s*\)?|"
                       r"/\s*GLOBE\s+NEWSWIRE\s*/|--|—|–)", re.I)
_SIGNED = re.compile(r"On\s+" + DATE_RE + r",\s+[^.]{0,160}?entered\s+into\s+(?:an|the)\s+(?:Agreement\s+and\s+Plan\s+"
                     r"of\s+Merger|Merger\s+Agreement|merger\s+agreement|definitive\s+agreement)", re.I)


def extract_announced(text: str, form: str, filed_date: str | None, items: list[str] | None,
                      url: str | None = None) -> dict[str, Any]:
    for rx, conf, note in ((_PR_ON, "mare", "Data comunicatului de presă care anunță tranzacția."),
                           (_DATELINE, "mare", "Data din antetul comunicatului de presă."),
                           (_SIGNED, "mediu", "Data semnării acordului; anunțul public poate fi în ziua "
                                              "lucrătoare următoare.")):
        m = rx.search(text)
        if m:
            d = parse_date(m.group(0))
            if d:
                return field(d, text, m.start(), m.end(), conf, url, note)
    if form.upper().startswith("8-K") and "1.01" in (items or []) and filed_date:
        return field(filed_date, confidence="mic", url=url,
                     note="Estimată din data depunerii 8-K (Item 1.01).", snip=None)
    return empty("Nu am găsit data anunțului.", url)


# ---------------------------------------------------------------- cumpărătorul și finanțarea

_NAME = (r"([A-Z][\w.&'’\-]*(?:\s+(?:[A-Z][\w.&'’\-]*|of|and|&|de|la|L\.P\.|LP|LLC|Inc\.|Corp\.)){0,8}"
         r"(?:,\s+(?:L\.P\.|LP|LLC|Inc\.|Ltd\.|Corp\.|N\.V\.|S\.A\.|plc))?)")
_GROUP = re.compile(r"\b(?i:an?\s+|the\s+)?((?i:(?:investor\s+)?(?:group|consortium)\s+(?:of\s+investors\s+)?led\s+by\s+)"
                    + _NAME + r")")
_PARENT_DEF = re.compile(_NAME + r",?\s*\(\s*(?:the\s+)?[“\"](?:Parent|Purchaser|Buyer|Acquiror|Acquirer)[”\"]\s*\)")
_ACQ_BY = re.compile(r"\b(?i:to\s+be\s+acquired|will\s+be\s+acquired|agreed\s+to\s+be\s+acquired|be\s+acquired)"
                     r"\s+(?i:by)\s+" + _NAME)
_AFFILIATE = re.compile(r"\b(?i:an?\s+)?(?i:affiliates?|entities?)\s+(?i:of|controlled\s+by|formed\s+by)\s+" + _NAME)
_FINANCING = [
    re.compile(r"[“\"](?:Equity\s+Financing\s+Source|Equity\s+Investors?|Sponsors?|Guarantors?)[”\"]\s*"
               r"(?:or\s+[“\"][^”\"]{1,40}[”\"]\s*)?(?:means|shall\s+mean),?\s*(?:collectively,\s*)?" + _NAME),
    re.compile(r"\b(?i:financed|financing|equity\s+commitment)\b[^.]{0,80}?\b(?i:by|from)\s+(?i:affiliates\s+of\s+|"
               r"funds\s+(?:managed|advised)\s+by\s+)?" + _NAME),
]
_STOP_NAMES = {"Parent", "Merger Sub", "The Company", "Company", "Purchaser", "Buyer", "The", "Delaware"}


def _clean_name(name: str) -> str:
    name = re.sub(r"\s+", " ", name).strip(" ,;:")
    name = re.sub(r"\s+(?:and|or|the|its|which|that)$", "", name).strip(" ,")
    if name.endswith(".") and not re.search(r"(?:L\.P|Inc|Ltd|Corp|N\.V|S\.A|Co)\.$", name):
        name = name[:-1]
    return name


def extract_acquirer(text: str, url: str | None = None, filer_name: str | None = None
                     ) -> tuple[dict[str, Any], dict[str, Any]]:
    acq = None
    for rx, conf in ((_GROUP, "mediu"), (_ACQ_BY, "mediu"), (_PARENT_DEF, "mic"), (_AFFILIATE, "mic")):
        for m in rx.finditer(text):
            name = _clean_name(m.group(1))
            if len(name) < 4 or name in _STOP_NAMES:
                continue
            acq = field(name, text, m.start(), m.end(), conf, url,
                        "Nume extras automat – verifică identitatea cumpărătorului.")
            break
        if acq:
            break
    if acq is None:
        acq = (field(filer_name, confidence="mic", url=url, note="Din antetul SEC (depunătorul); poate să nu fie "
                     "cumpărătorul real.", snip=None) if filer_name else empty("Nu am găsit cumpărătorul.", url))
    fin = None
    for rx in _FINANCING:
        m = rx.search(text)
        if m:
            name = _clean_name(m.group(1))
            if len(name) >= 4 and name not in _STOP_NAMES:
                fin = field(name, text, m.start(), m.end(), "mediu", url, "Sursă de finanțare menționată în document.")
                break
    return acq, fin or empty("Nu am găsit sursa finanțării.", url)


# ---------------------------------------------------------------- F3: repere (milestones)

_MEETING = re.compile(r"(?:special|annual)\s+meeting\b" + SC + r"{0,220}?\b(?:to\s+be\s+held|will\s+be\s+held|is\s+scheduled\s+"
                      r"to\s+be\s+held|scheduled\s+for)\s+(?:on\s+)?(?:at\s+[^.]{0,40}?\s+on\s+)?" + WEEKDAY + DATE_RE,
                      re.I)
_HSR_SENT = re.compile(r"(?:HSR\s+Act|Hart-Scott-Rodino)", re.I)
_HSR_DONE = re.compile(r"\b(expired|terminated|early\s+termination|will\s+expire|is\s+scheduled\s+to\s+expire)\b", re.I)
_SECOND_REQ = re.compile(r"[“\"]?second\s+request[”\"]?", re.I)
_OUTSIDE_DEF = re.compile(r"[“\"](?:Outside\s+Date|End\s+Date|Termination\s+Date)[”\"]\s+(?:means|shall\s+mean)\s+"
                          + WEEKDAY + DATE_RE, re.I)
_OUTSIDE_LOOSE = re.compile(r"(?:Outside\s+Date|End\s+Date)[”\"]?\)?\s*(?:,|of|is|which\s+is)\s+" + WEEKDAY + DATE_RE)
_NOT_CONSUMMATED = re.compile(r"(?:has|have)\s+not\s+been\s+(?:consummated|completed)\s+(?:on\s+or\s+before|by|prior\s+to)"
                              r"\s+(?:\d{1,2}:\d{2}\s*[ap]\.m\.(?:,?\s*[A-Za-z ]{0,30}time)?,?\s+(?:on\s+)?)?" + WEEKDAY + DATE_RE, re.I)
_EXTENDED = re.compile(r"(?:extended|extension)\b[^.]{0,80}?\b(?:to|until)\s+" + WEEKDAY + DATE_RE, re.I)
_TENDER = re.compile(r"(?:Offer|offer)\b" + SC + r"{0,120}?\b(?:will|is\s+scheduled\s+to|shall)\s+expire\b" + SC +
                     r"{0,100}?\bon\s+"
                     + WEEKDAY + DATE_RE)


def _ms(kind: str, d: str | None, text: str, a: int, b: int, conf: str, url: str | None, note: str | None = None,
        label: str | None = None) -> dict[str, Any]:
    f = field(d, text, a, b, conf, url, note)
    f.update({"type": kind, "label": label or MILESTONE_LABELS[kind], "date": d})
    f.pop("value")
    return f


def extract_milestones(text: str, url: str | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    m = _MEETING.search(text)
    if m:
        out.append(_ms("shareholder_meeting", parse_date(m.group(0)), text, m.start(), m.end(), "mare", url))
    for hm in _HSR_SENT.finditer(text):
        a, b = _sentence_bounds(text, hm.start())
        sent = text[a:b]
        st = _HSR_DONE.search(sent)
        dm = DATE_C.search(sent)
        if st and dm:
            future = "will" in st.group(1).lower() or "scheduled" in st.group(1).lower()
            note = "Încheiere anticipată (early termination)." if "early" in st.group(1).lower() else None
            out.append(_ms("hsr_expiry", parse_date(dm.group(0)), text, a + st.start(), a + dm.end(),
                           "mediu" if future else "mare", url, note))
            break
    sm = _SECOND_REQ.search(text)
    if sm:
        a, b = _sentence_bounds(text, sm.start())
        dm = DATE_C.search(text[a:b])
        out.append(_ms("second_request", parse_date(dm.group(0)) if dm else None, text, sm.start(), sm.end(),
                       "mediu" if dm else "mic", url,
                       None if dm else "Menționat fără dată – poate fi doar un risc descris, nu un fapt."))
    for rx, conf in ((_OUTSIDE_DEF, "mare"), (_OUTSIDE_LOOSE, "mediu"), (_NOT_CONSUMMATED, "mediu")):
        om = rx.search(text)
        if om:
            out.append(_ms("outside_date", parse_date(om.group(0)), text, om.start(), om.end(), conf, url))
            em = _EXTENDED.search(text, om.end(), min(len(text), om.end() + 600))
            if em:
                out.append(_ms("outside_date", parse_date(em.group(0)), text, em.start(), em.end(), "mic", url,
                               "Posibilă prelungire a datei limită (condiționată).",
                               label="Data limită prelungită (dacă se aplică)"))
            break
    tm = _TENDER.search(text)
    if tm:
        out.append(_ms("tender_expiry", parse_date(tm.group(0)), text, tm.start(), tm.end(), "mare", url))
    return out


# ---------------------------------------------------------------- draftul complet

FLAG_TEXT = {
    "range": "Documentul conține un interval de preț (ex. „$6.00 – $6.15”) – de obicei o propunere, nu oferta finală.",
    "up_to": "Formulare „up to $X” – prețul final poate fi mai mic.",
    "foreign_currency": "Apare o valoare în altă monedă decât USD.",
    "cvr": "Include CVR – plată suplimentară condiționată, neinclusă în preț.",
    "election": "Acționarii pot alege între cash și acțiuni (posibil cu proporționare).",
    "multiple_classes": "Există mai multe clase de acțiuni – verifică prețul pentru clasa listată.",
}


def build_draft(text: str, meta: dict[str, Any]) -> dict[str, Any]:
    """meta: accession, form, filed_date, items, company_name, ticker, cik, filer_name, url_index, url_txt."""
    url = meta.get("url_index")
    price, pflags = extract_price(text, url)
    kind, kflags = extract_consideration(text, price, url)
    period, proposed = extract_closing(text, url)
    announced = extract_announced(text, meta.get("form", ""), meta.get("filed_date"), meta.get("items"), url)
    acquirer, financing = extract_acquirer(text, url, meta.get("filer_name"))
    flags = sorted(set(pflags) | set(kflags))
    ticker = meta.get("ticker")
    target_name = field(meta.get("company_name"), confidence="mare" if meta.get("company_name") else "mic", url=url,
                        note="Din antetul SEC (SUBJECT COMPANY sau depunătorul).", snip=None)
    target_ticker = field(ticker, confidence="mare" if ticker else "mic", url=url,
                          note="Din fișierul oficial SEC CIK→ticker." if ticker else "Tickerul nu a fost găsit.",
                          snip=None)
    verify = ["Verifică toate valorile în documentul original (link) înainte de a le copia."]
    verify += [FLAG_TEXT[f] for f in flags if f in FLAG_TEXT]
    for label, f in (("Prețul ofertei", price), ("Tipul contraprestației", kind), ("Data anunțului", announced),
                     ("Data de închidere propusă", proposed), ("Cumpărătorul", acquirer)):
        if f["value"] is None:
            verify.append(f"{label}: negăsit – completează manual.")
        elif f["confidence"] != "mare":
            verify.append(f"{label}: încredere {f['confidence']} – verifică.")
    if not ticker:
        verify.append("Lipsește tickerul – completează manual.")
    eligible = kind["value"] == "cash"
    block = None
    excluded = None
    if eligible:
        acq = acquirer["value"]
        if acq and financing["value"]:
            acq = f"{acq} (finanțare: {financing['value']})"
        tick = ticker or None
        ann = announced["value"]
        block = {
            "id": f"{tick or 'TICKER'}-{(ann or meta.get('filed_date') or '')[:7]}",
            "target_ticker": tick,
            "target_name": meta.get("company_name"),
            "acquirer_name": acq,
            "offer_price_cash": price["value"] if price["confidence"] in ("mare", "mediu") else None,
            "expected_dividends": 0,
            "downside_price": None,
            "announced_date": ann,
            "expected_close_date": proposed["value"],
            "status": "pending",
            "filing_url": url,
            "notes": f"Draft automat din {meta.get('form')} {meta.get('accession')} – DE VERIFICAT: "
                     + "; ".join(v for v in verify[1:]) if len(verify) > 1 else
                     f"Draft automat din {meta.get('form')} {meta.get('accession')} – DE VERIFICAT.",
        }
    else:
        excluded = ("Contraprestație " + CONSIDERATION_LABELS[kind["value"]] +
                    " – exclusă din calcul (doar tranzacțiile 100% cash primesc propunere).")
    return {
        "extractor_version": EXTRACTOR_VERSION,
        "target_name": target_name, "target_ticker": target_ticker,
        "acquirer_name": acquirer, "financing": financing,
        "offer_price_cash": price, "consideration_type": kind,
        "consideration_label": CONSIDERATION_LABELS[kind["value"]],
        "announced_date": announced, "closing_period": period, "proposed_close_date": proposed,
        "milestones": extract_milestones(text, url),
        "flags": flags, "verify_list": verify, "status": "de verificat",
        "proposal_block": block, "excluded_reason": excluded,
    }
