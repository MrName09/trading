"""F4 – downside estimat automat: închiderea din ultima zi „neafectată” de tranzacționare.

Reguli:
  * dacă tranzacția are `unaffected_date` → închiderea din acea zi (sau ultima zi de tranzacționare
    de dinaintea ei, dacă piața a fost închisă);
  * altfel, dacă are `announced_date` → închiderea din ultima zi de tranzacționare STRICT înainte de anunț;
  * valoarea manuală `downside_price` are mereu prioritate (aici doar se calculează varianta automată).

Sursa: barele zilnice Alpaca (`/v2/stocks/bars`). Planul gratuit permite date SIP (toate bursele)
mai vechi de 15 minute; dacă SIP e refuzat, se încearcă feed-ul IEX (o singură bursă, marcat ca atare).
Finnhub „candles” nu este folosit (nu e inclus în planul gratuit). Fără date → null + avertisment.
Rezultatele se păstrează în data/downside_auto.json și nu se recalculează cât timp data de referință
nu se schimbă (zero cereri în rulările obișnuite).
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from src.common.config import data_dir, get_secret
from src.common.deals import active_deals, deal_key
from src.common.http import HttpClient, HttpError
from src.common.jobs import JobRun
from src.common.storage import iso, read_json, write_json
from src.ingest.prices import APP_UA, valid_ticker

log = logging.getLogger(__name__)
BARS_URL = "https://data.alpaca.markets/v2/stocks/bars"
RULE_VERSION = 1


def reference_points(deal: dict[str, Any]) -> list[dict[str, Any]]:
    """Punctele de referință posibile, în ordinea priorității (primul este cel folosit)."""
    refs = []
    if deal.get("unaffected_date"):
        refs.append({"reference": "unaffected_date", "reference_date": deal["unaffected_date"], "inclusive": True})
    if deal.get("announced_date"):
        refs.append({"reference": "announced_date", "reference_date": deal["announced_date"], "inclusive": False})
    return refs


def pick_close(bars: list[dict[str, Any]], ref_date: str, inclusive: bool) -> dict[str, Any] | None:
    """Alege bara zilnică potrivită: ultima zi ≤ ref (inclusiv) sau < ref (exclusiv)."""
    best = None
    for bar in bars:
        day = str(bar.get("t", ""))[:10]
        close = bar.get("c")
        if not day or not isinstance(close, int | float) or close <= 0:
            continue
        eligible = (day <= ref_date) if inclusive else (day < ref_date)
        if eligible and (best is None or day > best["trading_day"]):
            best = {"trading_day": day, "close": float(close)}
    return best


class AlpacaBars:
    def __init__(self, client: HttpClient, key_id: str | None, secret: str | None):
        self.client, self.key_id, self.secret = client, key_id, secret

    def available(self) -> bool:
        return bool(self.key_id and self.secret)

    def daily_bars(self, ticker: str, start: date, end: date) -> tuple[list[dict[str, Any]], str]:
        """Întoarce (bare, feed). Încearcă SIP, apoi IEX. Ridică HttpError la eșec total."""
        headers = {"APCA-API-KEY-ID": self.key_id or "", "APCA-API-SECRET-KEY": self.secret or ""}
        last = ""
        for feed in ("sip", "iex"):
            params = {"symbols": ticker, "timeframe": "1Day", "start": start.isoformat(),
                      "end": end.isoformat(), "feed": feed, "adjustment": "raw", "limit": 50}
            status, body, _ = self.client.get(BARS_URL, params=params, headers=headers)
            if status == 200:
                payload = json.loads(body)
                bars = (payload.get("bars") or {}).get(ticker) or []
                if bars:
                    return bars, feed
                last = f"fără bare pentru {ticker} ({feed})"
            else:
                last = f"HTTP {status} ({feed}): {body[:120]!r}"
        raise HttpError(f"Alpaca: {last}")


def compute_for_deal(deal: dict[str, Any], bars_api: AlpacaBars | None, cached: dict[str, Any] | None,
                     today: date) -> tuple[dict[str, Any], list[str]]:
    warnings: list[str] = []
    ticker = deal["target_ticker"]
    refs = reference_points(deal)
    entry: dict[str, Any] = {"ticker": ticker, "rule_version": RULE_VERSION, "candidates": [], "used": None,
                             "status": "missing", "close": None, "label": None,
                             "manual_downside": deal.get("downside_price")}
    if not refs:
        entry["warning"] = "Lipsesc announced_date și unaffected_date – nu se poate estima downside-ul."
        return entry, [f"{ticker}: {entry['warning']}"]
    old = {c["reference"]: c for c in (cached or {}).get("candidates", [])}
    for ref in refs:
        prev = old.get(ref["reference"])
        if prev and prev.get("reference_date") == ref["reference_date"] and prev.get("close") is not None:
            entry["candidates"].append(prev)            # cache valid: fără cereri noi
            continue
        if prev and prev.get("reference_date") == ref["reference_date"] and prev.get("checked_on") == today.isoformat():
            entry["candidates"].append(prev)            # a eșuat azi deja: reîncercăm mâine
            continue
        cand = {**{k: ref[k] for k in ("reference", "reference_date")}, "close": None, "trading_day": None,
                "source": None, "checked_on": today.isoformat()}
        if bars_api is None or not bars_api.available():
            cand["warning"] = "Lipsesc cheile Alpaca (ALPACA_KEY_ID/ALPACA_SECRET) – fără istoric."
        elif not valid_ticker(ticker):
            cand["warning"] = "Ticker invalid."
        else:
            try:
                ref_day = date.fromisoformat(ref["reference_date"])
                bars, feed = bars_api.daily_bars(ticker, ref_day - timedelta(days=12), ref_day)
                pick = pick_close(bars, ref["reference_date"], ref["inclusive"])
                if pick:
                    cand.update(pick)
                    cand["source"] = f"alpaca-{feed}"
                    if feed == "iex":
                        cand["note"] = "Doar bursa IEX – poate diferi de închiderea oficială consolidată."
                else:
                    cand["warning"] = "Nicio zi de tranzacționare găsită înainte de data de referință."
            except (HttpError, ValueError) as exc:
                cand["warning"] = f"Istoric indisponibil: {exc}"
        if cand.get("warning"):
            warnings.append(f"{ticker} ({ref['reference']}): {cand['warning']}")
        entry["candidates"].append(cand)
    used = entry["candidates"][0]
    entry["used"] = used["reference"]
    if used.get("close") is not None:
        entry.update({"status": "ok", "close": used["close"], "trading_day": used["trading_day"],
                      "source": used["source"],
                      "label": f"estimat automat din închiderea din {used['trading_day']}"})
    else:
        entry.update({"close": None, "label": None, "warning": used.get("warning")})
    return entry, warnings


def run_job(client: HttpClient | None = None, today: date | None = None) -> None:
    ddir = data_dir()
    path = ddir / "downside_auto.json"
    with JobRun("downside") as job:
        today = today or datetime.now(UTC).date()
        prev = (read_json(path, default={}) or {}).get("deals", {})
        deals = active_deals(ddir)
        job.stats["deals"] = len(deals)
        own = client is None
        client = client or HttpClient(APP_UA, rate_per_second=3.0, max_attempts=3)
        try:
            api = AlpacaBars(client, get_secret("ALPACA_KEY_ID"), get_secret("ALPACA_SECRET"))
            out: dict[str, Any] = {}
            for d in deals:
                old = prev.get(deal_key(d)) or {}
                entry, warns = compute_for_deal(d, api, old, today)
                same = {k: v for k, v in old.items() if k != "updated_at"} == entry
                entry["updated_at"] = old.get("updated_at") if same else iso()
                out[deal_key(d)] = entry
                for w in warns:
                    job.warn(w)
            job.stats["ok"] = sum(1 for e in out.values() if e["status"] == "ok")
            job.stats["requests"] = client.request_count
            write_json(path, {"schema_version": 1, "generated_at": iso(), "deals": out})
            job.message = f"Downside automat: {job.stats['ok']}/{len(deals)}"
        finally:
            if own:
                client.close()


def load(ddir: Path | None = None) -> dict[str, Any]:
    return ((read_json((ddir or data_dir()) / "downside_auto.json", default={}) or {}).get("deals", {}))


def effective_downside(deal: dict[str, Any], auto: dict[str, Any] | None) -> tuple[float | None, str]:
    """Valoarea folosită în calcule: manuală dacă există, altfel cea automată."""
    if deal.get("downside_price"):
        return float(deal["downside_price"]), "manual"
    if auto and auto.get("status") == "ok":
        return float(auto["close"]), "auto"
    return None, "none"

