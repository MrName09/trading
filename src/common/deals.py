"""Îmbinarea deals.json (automat) cu deals_manual.json (proprietar) + calculul indicatorilor.

Regula de îmbinare (aceeași ca în site/js/common.js): intrările manuale au prioritate la același
`id` sau, dacă id-ul lipsește, la același `target_ticker`.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator

from src.finance.calculator import CalcError, calculate_dict

from .storage import read_items, read_json

STATUSES = {"active", "pending", "closed", "terminated"}
MILESTONE_TYPES = {"shareholder_meeting", "hsr_expiry", "second_request", "outside_date", "tender_expiry",
                   "expected_close", "regulatory", "other"}


class ManualMilestone(BaseModel):
    """Reper introdus manual în deals_manual.json (câmpul opțional `milestones`)."""

    date: date
    type: str = "other"
    label: str | None = None
    notes: str | None = None
    url: str | None = None

    @field_validator("type")
    @classmethod
    def known_type(cls, v: str) -> str:
        if v not in MILESTONE_TYPES:
            raise ValueError(f"tip de reper necunoscut: {v} (permis: {sorted(MILESTONE_TYPES)})")
        return v


class Deal(BaseModel):
    """Schema unei tranzacții (vezi data/README.md)."""

    id: str | None = None
    target_ticker: str = Field(min_length=1, max_length=10)
    target_name: str | None = None
    acquirer_name: str | None = None
    acquirer_ticker: str | None = None
    offer_price_cash: float = Field(gt=0)
    expected_dividends: float = Field(default=0, ge=0)
    downside_price: float | None = Field(default=None, gt=0)
    announced_date: date | None = None
    expected_close_date: date | None = None
    status: str = "active"
    filing_url: str | None = None
    notes: str | None = None
    # Câmpuri opționale noi (retrocompatibile; lipsa lor nu schimbă nimic)
    unaffected_date: date | None = None              # F4: ultima zi „neafectată” de tranzacționare
    milestones: list[ManualMilestone] | None = None  # F3: repere manuale
    aliases: list[str] | None = None                 # F6: alte nume pentru potrivirea știrilor

    @field_validator("target_ticker")
    @classmethod
    def upper(cls, v: str) -> str:
        return v.strip().upper()

    @field_validator("status")
    @classmethod
    def known_status(cls, v: str) -> str:
        if v not in STATUSES:
            raise ValueError(f"status necunoscut: {v} (permis: {sorted(STATUSES)})")
        return v


def active_deals(ddir: Path) -> list[dict[str, Any]]:
    """Tranzacțiile valide cu status active/pending (cele urmărite de funcțiile F2–F7)."""
    deals, _ = load_deals(ddir)
    return [d for d in deals if d.get("status") in ("active", "pending")]


def deal_key(d: dict[str, Any]) -> str:
    return str(d.get("id") or d.get("target_ticker", "")).upper()


def load_deals(ddir: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Întoarce (tranzacții îmbinate, erori de validare)."""
    errors: list[str] = []
    merged: dict[str, dict[str, Any]] = {}
    for name, source in (("deals.json", "auto"), ("deals_manual.json", "manual")):
        for i, raw in enumerate(read_items(ddir / name, "deals")):
            try:
                deal = Deal(**raw).model_dump(mode="json")
            except ValidationError as exc:
                errors.append(f"{name} #{i + 1}: {exc.errors()[0].get('msg')} ({exc.errors()[0].get('loc')})")
                continue
            deal["source"] = source
            merged[deal_key(deal)] = deal
    return list(merged.values()), errors


def deal_metrics(deal: dict[str, Any], price: float | None, tax_pct: float, today: date | None = None
                 ) -> dict[str, Any] | None:
    if price is None or not deal.get("expected_close_date"):
        return None
    today = today or datetime.now(UTC).date()
    days = (date.fromisoformat(deal["expected_close_date"]) - today).days
    if days <= 0:
        return {"days": days, "error": "data de închidere a trecut"}
    try:
        res = calculate_dict({
            "current_price": price, "offer_price": deal["offer_price_cash"], "days": days,
            "expected_dividends": deal.get("expected_dividends") or 0,
            "downside_price": deal.get("downside_price"), "tax_pct": tax_pct,
        })
    except CalcError as exc:
        return {"days": days, "error": exc.message}
    res["days"] = days
    return res


def latest_prices(ddir: Path) -> dict[str, dict[str, Any]]:
    return (read_json(ddir / "prices_latest.json", default={}) or {}).get("prices", {})
