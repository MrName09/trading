"""F7 – etichete de risc pentru știri, pe bază de cuvinte-cheie din config/settings.yaml (fără AI).

Potrivire pe expresii întregi (nu în interiorul altor cuvinte), fără diferență majuscule/minuscule;
contextele din „exclude” anulează o potrivire care se suprapune cu ele (ex. „clinical investigation”).
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from .config import load_settings

SEVERITY_RANK = {"positive": 0, "low": 1, "medium": 2, "high": 3}
SEVERITY_LABELS = {"positive": "pozitiv", "low": "mic", "medium": "mediu", "high": "mare"}


def _phrase_regex(phrase: str) -> re.Pattern[str]:
    body = r"\s+".join(re.escape(p) for p in phrase.split())
    return re.compile(r"(?<![\w-])" + body + r"(?![\w-])", re.I)


@lru_cache(maxsize=4)
def compile_rules(rules_key: str | None = None) -> list[dict[str, Any]]:
    """Regulile din settings.yaml, compilate (rules_key există doar pentru invalidarea cache-ului în teste)."""
    return compile_from(load_settings().get("risk_tags", {}))


def compile_from(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for cat, spec in (cfg or {}).items():
        base = spec.get("severity", "low")
        kws = []
        for kw in spec.get("keywords", []):
            text, sev = (kw.get("text"), kw.get("severity", base)) if isinstance(kw, dict) else (kw, base)
            if text and sev in SEVERITY_RANK:
                kws.append((text, sev, _phrase_regex(text)))
        out.append({"category": cat, "label": spec.get("label", cat), "keywords": kws,
                    "exclude": [_phrase_regex(e) for e in spec.get("exclude", [])]})
    return out


def tag_text(text: str, rules: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Întoarce câte o etichetă pe categorie (cea mai mare severitate găsită)."""
    rules = compile_rules() if rules is None else rules
    tags = []
    for r in rules:
        blocked = [(m.start(), m.end()) for ex in r["exclude"] for m in ex.finditer(text)]
        best = None
        for kw, sev, rx in r["keywords"]:
            for m in rx.finditer(text):
                if any(a < m.end() and m.start() < b for a, b in blocked):
                    continue
                if best is None or SEVERITY_RANK[sev] > SEVERITY_RANK[best[1]]:
                    best = (kw, sev)
                break
        if best:
            tags.append({"category": r["category"], "label": r["label"], "severity": best[1], "keyword": best[0]})
    return tags


def summarize(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Rezumat pe tranzacție: categorii, număr de știri, cea mai mare severitate (fără „positive”)."""
    cats: dict[str, dict[str, Any]] = {}
    for it in items:
        for t in it.get("risk_tags") or []:
            c = cats.setdefault(t["category"], {"label": t["label"], "severity": t["severity"], "count": 0,
                                                "last_published": None, "last_title": None, "last_url": None})
            c["count"] += 1
            if SEVERITY_RANK[t["severity"]] > SEVERITY_RANK[c["severity"]]:
                c["severity"] = t["severity"]
            if (it.get("published") or "") >= (c["last_published"] or ""):
                c.update({"last_published": it.get("published"), "last_title": it.get("title"),
                          "last_url": it.get("url")})
    neg = [c["severity"] for k, c in cats.items() if c["severity"] != "positive"]
    highest = max(neg, key=lambda s: SEVERITY_RANK[s]) if neg else None
    return {"categories": cats, "highest": highest}
