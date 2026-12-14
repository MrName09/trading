"""Configurare: căi, setări YAML și secrete din variabile de mediu."""

from __future__ import annotations

import copy
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config"

DEFAULTS: dict[str, Any] = {
    "edgar": {
        "max_requests_per_second": 5,
        "backfill_days_default": 3,
        "current_feed_count": 100,
        "snippet_chars": 2000,
        "scan_bytes": 300_000,
        "seen_retention_days": 45,
        "candidates_retention_days": 120,
        "forms": ["8-K", "425", "SC TO-T", "SC TO-C", "SC 14D9", "PREM14A", "DEFM14A", "S-4"],
        "eight_k_items": ["1.01", "8.01"],
        "candidate_threshold": 4,
        "keywords": {"merger agreement": 3, "tender offer": 3, "per share in cash": 4},
        "negative_keywords": {},
    },
    "prices": {
        "provider_order": ["alpaca", "finnhub", "stooq"],
        "cross_check": True,
        "cross_check_threshold_pct": 1.0,
        "test_tickers": ["AAPL", "MSFT", "JNJ", "KO", "PEP", "XOM", "PFE", "DIS", "INTC", "CSCO"],
    },
    "news": {"retention_days": 30, "max_items": 3000, "ma_keywords": ["merger", "acquisition"]},
    "alerts": {
        "retention_days": 30,
        "max_items": 500,
        "spread_negative_alert": True,
        "spread_change_alert_pct_points": 3.0,
        "closing_soon_days": 14,
        "stale_prices_hours": 30,
        "repeated_error_threshold": 3,
        "issue_min_candidate_score": 4,
    },
    "tax": {"default_capital_gains_tax_pct": 16},
}

# Valori care NU sunt acceptate ca User-Agent pentru SEC (implicite / exemple).
FORBIDDEN_USER_AGENTS = {
    "",
    "changeme",
    "your name your@email.com",
    "sample company name admincontact@<sample company domain>.com",
    "ion popescu ion.popescu@exemplu.ro",
    "python-httpx",
}


def data_dir() -> Path:
    """Folderul de date. Poate fi suprascris cu MA_DATA_DIR (folosit în teste)."""
    override = os.environ.get("MA_DATA_DIR")
    return Path(override) if override else ROOT / "data"


def _deep_merge(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


@lru_cache(maxsize=1)
def load_settings() -> dict[str, Any]:
    path = Path(os.environ.get("MA_SETTINGS", CONFIG_DIR / "settings.yaml"))
    loaded: dict[str, Any] = {}
    if path.exists():
        loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return _deep_merge(DEFAULTS, loaded)


def get_secret(name: str) -> str | None:
    """Întoarce valoarea secretului sau None dacă lipsește ori e goală."""
    value = os.environ.get(name, "").strip()
    return value or None


def sec_user_agent() -> str:
    """User-Agent obligatoriu pentru SEC. Ridică ConfigError dacă lipsește sau e implicit."""
    value = (os.environ.get("SEC_USER_AGENT") or "").strip()
    if value.lower() in FORBIDDEN_USER_AGENTS or "@" not in value or len(value) < 8:
        raise ConfigError(
            "SEC_USER_AGENT lipsește sau are o valoare implicită. Setează un nume și un e-mail real, "
            "de exemplu 'Prenume Nume adresa@domeniu.ro', în GitHub Secrets."
        )
    return value


class ConfigError(RuntimeError):
    """Configurare lipsă sau invalidă (de exemplu un secret obligatoriu)."""
