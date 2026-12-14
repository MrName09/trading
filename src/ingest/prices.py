"""Ingestia prețurilor: data/prices_latest.json + istoric în data/prices/<TICKER>.csv.

Furnizori (interfață comună PriceProvider), cu rezervă automată în ordinea din config:
  * Alpaca  – dacă există ALPACA_KEY_ID și ALPACA_SECRET (plan gratuit, feed IEX)
  * Finnhub – dacă există FINNHUB_API_KEY (plan gratuit)
  * Stooq   – CSV fără cont; din 2026 Stooq cere o cheie gratuită (STOOQ_API_KEY), vezi README
Verificare încrucișată: dacă două surse diferă cu peste 1%, se scrie un avertisment în job_runs.json.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import logging
import re
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from src.common.config import data_dir, get_secret, load_settings
from src.common.http import HttpClient, HttpError
from src.common.jobs import JobRun, setup_logging
from src.common.storage import append_csv_unique, iso, read_items, read_json, write_json

log = logging.getLogger(__name__)

TICKER_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")
APP_UA = "merger-arb-site/0.1 (+https://github.com)"
CSV_HEADER = ["fetched_at", "quote_time", "price", "source"]
ACTIVE_STATUSES = {"active", "pending"}


class ProviderError(RuntimeError):
    pass


class Quote(BaseModel):
    ticker: str
    price: float = Field(gt=0)
    source: str
    quote_time: str | None = None     # ora cotației raportată de sursă (UTC, ISO) dacă e cunoscută
    fetched_at: str


def valid_ticker(t: str) -> bool:
    return bool(TICKER_RE.match(t or ""))


class PriceProvider(ABC):
    name = "base"

    def __init__(self, client: HttpClient):
        self.client = client

    @abstractmethod
    def available(self) -> bool: ...

    @abstractmethod
    def get_quotes(self, tickers: list[str]) -> dict[str, Quote]:
        """Întoarce cotațiile găsite (tickerele lipsă sunt pur și simplu absente)."""


class AlpacaProvider(PriceProvider):
    name = "alpaca"
    URL = "https://data.alpaca.markets/v2/stocks/snapshots"

    def __init__(self, client: HttpClient, key_id: str | None, secret: str | None):
        super().__init__(client)
        self.key_id, self.secret = key_id, secret

    def available(self) -> bool:
        return bool(self.key_id and self.secret)

    def get_quotes(self, tickers: list[str]) -> dict[str, Quote]:
        out: dict[str, Quote] = {}
        headers = {"APCA-API-KEY-ID": self.key_id or "", "APCA-API-SECRET-KEY": self.secret or ""}
        for i in range(0, len(tickers), 100):
            batch = tickers[i:i + 100]
            status, body, _ = self.client.get(self.URL, params={"symbols": ",".join(batch), "feed": "iex"},
                                              headers=headers)
            if status != 200:
                raise ProviderError(f"Alpaca HTTP {status}: {body[:200]!r}")
            out.update(parse_alpaca(json.loads(body), iso()))
        return out


def parse_alpaca(payload: dict[str, Any], fetched_at: str) -> dict[str, Quote]:
    out: dict[str, Quote] = {}
    snaps = payload.get("snapshots", payload) if isinstance(payload, dict) else {}
    for sym, snap in (snaps or {}).items():
        if not isinstance(snap, dict):
            continue
        trade = snap.get("latestTrade") or {}
        bar = snap.get("dailyBar") or {}
        price, qt = trade.get("p"), trade.get("t")
        if not price:
            price, qt = bar.get("c"), bar.get("t")
        if price and price > 0:
            out[sym.upper()] = Quote(ticker=sym.upper(), price=float(price), source="alpaca",
                                     quote_time=qt, fetched_at=fetched_at)
    return out


class FinnhubProvider(PriceProvider):
    name = "finnhub"
    URL = "https://finnhub.io/api/v1/quote"

    def __init__(self, client: HttpClient, api_key: str | None):
        super().__init__(client)
        self.api_key = api_key

    def available(self) -> bool:
        return bool(self.api_key)

    def get_quotes(self, tickers: list[str]) -> dict[str, Quote]:
        out: dict[str, Quote] = {}
        for t in tickers:
            status, body, _ = self.client.get(self.URL, headers={"X-Finnhub-Token": self.api_key or ""},
                                              params={"symbol": t})
            if status in (401, 403):
                raise ProviderError(f"Finnhub a refuzat cheia (HTTP {status})")
            if status != 200:
                log.warning("Finnhub HTTP %s pentru %s", status, t)
                continue
            q = parse_finnhub(t, json.loads(body), iso())
            if q:
                out[t] = q
        return out


def parse_finnhub(ticker: str, payload: dict[str, Any], fetched_at: str) -> Quote | None:
    price = payload.get("c") if isinstance(payload, dict) else None
    if not price or price <= 0:
        return None
    ts = payload.get("t")
    qt = iso(datetime.fromtimestamp(int(ts), UTC)) if ts else None
    return Quote(ticker=ticker, price=float(price), source="finnhub", quote_time=qt, fetched_at=fetched_at)


class StooqProvider(PriceProvider):
    name = "stooq"
    URL = "https://stooq.com/q/l/"

    def __init__(self, client: HttpClient, api_key: str | None = None):
        super().__init__(client)
        self.api_key = api_key

    def available(self) -> bool:
        return True   # se încearcă oricum; fără cheie, Stooq poate refuza (detectăm răspunsul)

    @staticmethod
    def symbol(ticker: str) -> str:
        return ticker.lower().replace(".", "-") + ".us"

    def get_quotes(self, tickers: list[str]) -> dict[str, Quote]:
        out: dict[str, Quote] = {}
        for t in tickers:
            params = {"s": self.symbol(t), "f": "sd2t2ohlcv", "h": "", "e": "csv"}
            if self.api_key:
                params["apikey"] = self.api_key
            status, body, _ = self.client.get(self.URL, params=params)
            if status != 200:
                log.warning("Stooq HTTP %s pentru %s", status, t)
                continue
            q = parse_stooq(t, body.decode("utf-8", "replace"), iso())
            if q:
                out[t] = q
        return out


def parse_stooq(ticker: str, text: str, fetched_at: str) -> Quote | None:
    stripped = text.lstrip()
    if stripped.startswith("<") or "apikey" in stripped.lower()[:500] or "daily hits limit" in stripped.lower():
        raise ProviderError("Stooq a răspuns fără date CSV (cheie API lipsă/invalidă sau limită zilnică)")
    rows = list(csv.DictReader(io.StringIO(stripped)))
    if not rows:
        return None
    row = rows[0]
    close = (row.get("Close") or "").strip()
    try:
        price = float(close)
    except ValueError:
        return None   # „N/D” = fără date
    if price <= 0:
        return None
    qt = f"{row.get('Date', '').strip()} {row.get('Time', '').strip()} (ora locală Stooq)".strip()
    return Quote(ticker=ticker, price=price, source="stooq", quote_time=qt, fetched_at=fetched_at)


def build_providers(client: HttpClient, order: list[str]) -> list[PriceProvider]:
    registry: dict[str, PriceProvider] = {
        "alpaca": AlpacaProvider(client, get_secret("ALPACA_KEY_ID"), get_secret("ALPACA_SECRET")),
        "finnhub": FinnhubProvider(client, get_secret("FINNHUB_API_KEY")),
        "stooq": StooqProvider(client, get_secret("STOOQ_API_KEY")),
    }
    return [registry[n] for n in order if n in registry and registry[n].available()]


class PriceService:
    def __init__(self, providers: list[PriceProvider], cross_check: bool = True, threshold_pct: float = 1.0):
        self.providers = providers
        self.cross_check = cross_check
        self.threshold_pct = threshold_pct
        self.warnings: list[str] = []
        self.provider_errors: dict[str, str] = {}

    def _safe(self, provider: PriceProvider, tickers: list[str]) -> dict[str, Quote]:
        if not tickers:
            return {}
        try:
            return provider.get_quotes(tickers)
        except (ProviderError, HttpError, ValueError) as exc:
            self.provider_errors[provider.name] = str(exc)
            self.warnings.append(f"Furnizorul {provider.name} a eșuat: {exc}")
            return {}

    def fetch(self, tickers: list[str]) -> tuple[dict[str, Quote], dict[str, dict[str, Any]]]:
        quotes: dict[str, Quote] = {}
        primary_of: dict[str, int] = {}
        remaining = list(tickers)
        for idx, prov in enumerate(self.providers):
            got = self._safe(prov, remaining)
            for t, q in got.items():
                quotes[t] = q
                primary_of[t] = idx
            remaining = [t for t in remaining if t not in quotes]
            if not remaining:
                break
        checks: dict[str, dict[str, Any]] = {}
        if self.cross_check and len(self.providers) > 1:
            by_second: dict[int, list[str]] = {}
            for t, idx in primary_of.items():
                for j in range(len(self.providers)):
                    if j != idx and self.providers[j].name not in self.provider_errors:
                        by_second.setdefault(j, []).append(t)
                        break
            for j, ts in by_second.items():
                second = self._safe(self.providers[j], ts)
                for t in ts:
                    if t not in second:
                        continue
                    a, b = quotes[t].price, second[t].price
                    diff = abs(a - b) / a * 100
                    ok = diff <= self.threshold_pct
                    checks[t] = {"source": second[t].source, "price": b, "diff_pct": round(diff, 3), "ok": ok}
                    if not ok:
                        self.warnings.append(
                            f"{t}: {quotes[t].source}={a:.4f} vs {second[t].source}={b:.4f} "
                            f"(diferență {diff:.2f}% > {self.threshold_pct}%)")
        for t in remaining:
            self.warnings.append(f"{t}: niciun furnizor nu a întors preț")
        return quotes, checks


def active_deal_tickers(ddir: Path) -> list[str]:
    tickers: set[str] = set()
    for name in ("deals.json", "deals_manual.json"):
        for d in read_items(ddir / name, "deals"):
            t = str(d.get("target_ticker", "")).upper().strip()
            if valid_ticker(t) and d.get("status", "active") in ACTIVE_STATUSES:
                tickers.add(t)
    return sorted(tickers)


def save_prices(ddir: Path, quotes: dict[str, Quote], checks: dict[str, dict[str, Any]]) -> int:
    latest_path = ddir / "prices_latest.json"
    previous = (read_json(latest_path, default={}) or {}).get("prices", {})
    prices = dict(previous)
    added = 0
    for t, q in quotes.items():
        entry = q.model_dump()
        entry["cross_check"] = checks.get(t)
        prices[t] = entry
        row = {"fetched_at": q.fetched_at, "quote_time": q.quote_time or q.fetched_at,
               "price": q.price, "source": q.source}
        added += append_csv_unique(ddir / "prices" / f"{t}.csv", CSV_HEADER, [row], ["quote_time", "source"])
    write_json(latest_path, {"schema_version": 1, "generated_at": iso(), "prices": dict(sorted(prices.items()))})
    return added


def run_job(tickers: list[str] | None = None, client: HttpClient | None = None) -> None:
    settings = load_settings()["prices"]
    ddir = data_dir()
    with JobRun("prices") as job:
        tickers = [t for t in (tickers or active_deal_tickers(ddir)) if valid_ticker(t)]
        job.stats["tickers"] = len(tickers)
        if not tickers:
            job.message = "Nicio tranzacție activă – nimic de actualizat"
            return
        own = client is None
        client = client or HttpClient(APP_UA, rate_per_second=2.0, max_attempts=3)
        try:
            providers = build_providers(client, settings["provider_order"])
            job.stats["providers"] = [p.name for p in providers]
            svc = PriceService(providers, settings["cross_check"], float(settings["cross_check_threshold_pct"]))
            quotes, checks = svc.fetch(tickers)
            job.stats["quotes"] = len(quotes)
            job.stats["by_source"] = {s: sum(1 for q in quotes.values() if q.source == s)
                                      for s in {q.source for q in quotes.values()}}
            job.stats["rows_added"] = save_prices(ddir, quotes, checks)
            for w in svc.warnings:
                job.warn(w)
            if not quotes:
                job.error("Niciun preț obținut. Verifică cheile ALPACA/FINNHUB sau STOOQ_API_KEY.")
            job.message = f"{len(quotes)}/{len(tickers)} prețuri"
        finally:
            if own:
                client.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingestie prețuri")
    parser.add_argument("--tickers", help="listă separată prin virgulă (implicit: tranzacțiile active)")
    parser.add_argument("--test-tickers", action="store_true", help="folosește cele 10 tickere de test din config")
    args = parser.parse_args()
    setup_logging()
    tickers = None
    if args.test_tickers:
        tickers = load_settings()["prices"]["test_tickers"]
    elif args.tickers:
        tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()]
    run_job(tickers)


if __name__ == "__main__":
    main()
