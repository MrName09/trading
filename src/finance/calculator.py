"""Calculatorul de merger arbitrage.

Aceleași formule sunt implementate în site/js/calc.js; ambele sunt validate pe tests/cases.json.

Notații:
    P  = prețul curent al acțiunii țintă
    O  = prețul ofertei cash pe acțiune
    Dv = dividende așteptate până la închidere (pe acțiune)
    U  = valoarea dacă tranzacția se închide (implicit O + Dv)
    D  = prețul estimat dacă tranzacția eșuează (downside)
    N  = zile până la închidere

Formule:
    spread_brut              = (O + Dv − P) / P
    randament simplu anual   = spread × 365 / N
    randament compus anual   = (1 + spread)^(365/N) − 1
    probabilitate implicită  = (P − D) / (U − D)
    câștig = U − P; pierdere = P − D; raport = câștig / pierdere
    așteptare (pe acțiune)   = p × câștig − (1 − p) × pierdere
    net = (profit brut − comision) × (1 − impozit), impozitul aplicându-se doar pe profit pozitiv
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any


class CalcError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class CalcInput:
    current_price: float
    offer_price: float
    days: float
    expected_dividends: float = 0.0
    downside_price: float | None = None
    up_value: float | None = None
    probability: float | None = None      # estimarea proprie (0..1); implicit = probabilitatea implicită
    commission_total: float = 0.0         # comision total dus-întors, în $
    shares: float = 100.0
    tax_pct: float = 16.0


@dataclass
class CalcResult:
    gross_spread: float
    annualized_simple: float
    annualized_compound: float
    gain_per_share: float
    up_value: float
    loss_per_share: float | None = None
    implied_probability: float | None = None
    probability_used: float | None = None
    expected_value_per_share: float | None = None
    expected_return: float | None = None
    win_loss_ratio: float | None = None
    gross_profit_total: float = 0.0
    tax_total: float = 0.0
    net_profit_total: float = 0.0
    net_spread: float = 0.0
    net_annualized_simple: float = 0.0
    net_annualized_compound: float | None = None
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _num(name: str, value: Any, optional: bool = False) -> float | None:
    if value is None or value == "":
        if optional:
            return None
        raise CalcError("invalid_number", f"Câmpul „{name}” este obligatoriu.")
    if isinstance(value, bool):
        raise CalcError("invalid_number", f"Câmpul „{name}” nu este un număr valid.")
    if isinstance(value, str):
        value = value.strip().replace(",", ".")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise CalcError("invalid_number", f"Câmpul „{name}” nu este un număr valid.") from exc
    if not math.isfinite(number):
        raise CalcError("invalid_number", f"Câmpul „{name}” nu este un număr finit.")
    return number


def validate(inp: CalcInput) -> CalcInput:
    p = _num("preț curent", inp.current_price)
    o = _num("preț ofertă", inp.offer_price)
    n = _num("zile", inp.days)
    dv = _num("dividende", inp.expected_dividends)
    d = _num("preț la eșec", inp.downside_price, optional=True)
    u = _num("valoare la închidere", inp.up_value, optional=True)
    prob = _num("probabilitate", inp.probability, optional=True)
    comm = _num("comision", inp.commission_total)
    shares = _num("număr acțiuni", inp.shares)
    tax = _num("impozit", inp.tax_pct)

    if n <= 0:
        raise CalcError("days_not_positive", "Numărul de zile până la închidere trebuie să fie mai mare ca 0.")
    if p <= 0:
        raise CalcError("price_not_positive", "Prețul curent trebuie să fie mai mare ca 0.")
    if o <= 0:
        raise CalcError("offer_not_positive", "Prețul ofertei trebuie să fie mai mare ca 0.")
    if dv < 0:
        raise CalcError("dividends_negative", "Dividendele așteptate nu pot fi negative.")
    if d is not None and d <= 0:
        raise CalcError("downside_not_positive", "Prețul la eșec (D) trebuie să fie mai mare ca 0.")
    if u is not None and u <= 0:
        raise CalcError("up_not_positive", "Valoarea la închidere (U) trebuie să fie mai mare ca 0.")
    if d is not None and (u if u is not None else o + dv) <= d:
        raise CalcError("up_not_greater_than_down", "Valoarea la închidere (U) trebuie să fie mai mare decât D.")
    if prob is not None and not 0 <= prob <= 1:
        raise CalcError("probability_out_of_range", "Probabilitatea trebuie să fie între 0 și 1 (0%–100%).")
    if comm < 0:
        raise CalcError("commission_negative", "Comisionul nu poate fi negativ.")
    if shares <= 0:
        raise CalcError("shares_not_positive", "Numărul de acțiuni trebuie să fie mai mare ca 0.")
    if not 0 <= tax < 100:
        raise CalcError("tax_out_of_range", "Impozitul trebuie să fie între 0% și 100% (exclusiv).")
    return CalcInput(p, o, n, dv, d, u, prob, comm, shares, tax)


def annualize_simple(spread: float, days: float) -> float:
    return spread * 365.0 / days


def annualize_compound(spread: float, days: float) -> float | None:
    if spread <= -1:
        return None
    return (1.0 + spread) ** (365.0 / days) - 1.0


def calculate(raw: CalcInput) -> CalcResult:
    inp = validate(raw)
    P, O, N, Dv = inp.current_price, inp.offer_price, inp.days, inp.expected_dividends
    U = inp.up_value if inp.up_value is not None else O + Dv
    D = inp.downside_price
    warnings: list[str] = []

    spread = (O + Dv - P) / P
    compound = annualize_compound(spread, N)
    assert compound is not None  # O > 0 ⇒ spread > −1
    gain = U - P
    if spread < 0:
        warnings.append("negative_spread")

    loss = implied = used = ev = ev_ret = ratio = None
    if D is not None:
        loss = P - D
        implied = (P - D) / (U - D)
        if not 0 <= implied <= 1:
            warnings.append("implied_probability_out_of_range")
        used = inp.probability if inp.probability is not None else implied
        ev = used * gain - (1 - used) * loss
        ev_ret = ev / P
        ratio = gain / loss if loss > 0 else None
        if loss <= 0:
            warnings.append("no_downside_loss")

    gross_total = (O + Dv - P) * inp.shares
    pre_tax = gross_total - inp.commission_total
    tax_total = pre_tax * inp.tax_pct / 100.0 if pre_tax > 0 else 0.0
    net_total = pre_tax - tax_total
    net_spread = net_total / (P * inp.shares)

    return CalcResult(
        gross_spread=spread,
        annualized_simple=annualize_simple(spread, N),
        annualized_compound=compound,
        gain_per_share=gain,
        up_value=U,
        loss_per_share=loss,
        implied_probability=implied,
        probability_used=used,
        expected_value_per_share=ev,
        expected_return=ev_ret,
        win_loss_ratio=ratio,
        gross_profit_total=gross_total,
        tax_total=tax_total,
        net_profit_total=net_total,
        net_spread=net_spread,
        net_annualized_simple=annualize_simple(net_spread, N),
        net_annualized_compound=annualize_compound(net_spread, N),
        warnings=warnings,
    )


def calculate_dict(params: dict[str, Any]) -> dict[str, Any]:
    """Interfață pe dicționare (aceleași chei ca în tests/cases.json și în calc.js)."""
    allowed = set(CalcInput.__dataclass_fields__)
    unknown = set(params) - allowed
    if unknown:
        raise CalcError("unknown_field", f"Câmpuri necunoscute: {sorted(unknown)}")
    defaults = {"current_price": None, "offer_price": None, "days": None,
                "expected_dividends": 0.0, "commission_total": 0.0, "shares": 100.0, "tax_pct": 16.0}
    merged = {**defaults, **params}
    return calculate(CalcInput(**merged)).to_dict()


# ---------------------------------------------------------------- F5: probabilitatea minimă (break-even)

NA_REASONS = {
    "missing_data": "Lipsesc date (preț curent, ofertă sau downside).",
    "invalid_data": "Date invalide (prețuri ≤ 0 sau negative).",
    "no_gain": "Câștigul este ≤ 0: prețul curent este peste sau egal cu oferta (+ dividende).",
    "no_loss": "Downside-ul este ≥ prețul curent: nu există pierdere în scenariul de eșec.",
}


def _opt_num(value: Any) -> float | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.strip().replace(",", ".")
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def breakeven(current_price: Any, offer_price: Any, downside_price: Any, expected_dividends: Any = 0,
              tax_pct: Any = 16.0, tax_on_loss: bool = False, my_probability: Any = None) -> dict[str, Any]:
    """Probabilitatea minimă de reușită la care tranzacția are așteptare zero.

    câștig = O + Dv − P;  pierdere = P − D;  p_min = pierdere / (pierdere + câștig)
    Varianta după impozit: câștigul se reduce cu impozitul (tax_pct). Implicit pierderea NU este
    redusă de impozit (presupunere prudentă, configurabilă prin tax_on_loss).
    Nu ridică excepții: pentru date lipsă sau cazuri-limită întoarce status „na” și motivul.
    """
    P, O, D = _opt_num(current_price), _opt_num(offer_price), _opt_num(downside_price)
    Dv = _opt_num(expected_dividends) or 0.0
    tax = _opt_num(tax_pct)
    tax = 16.0 if tax is None else tax
    q = _opt_num(my_probability)
    out: dict[str, Any] = {"status": "na", "reason": None, "gain": None, "loss": None, "gain_net": None,
                           "loss_net": None, "p_min_gross": None, "p_min_net": None,
                           "expected_profit_gross": None, "expected_profit_net": None}
    if P is None or O is None or D is None:
        out["reason"] = "missing_data"
        return out
    if P <= 0 or O <= 0 or D <= 0 or Dv < 0 or not 0 <= tax < 100 or (q is not None and not 0 <= q <= 1):
        out["reason"] = "invalid_data"
        return out
    gain, loss = O + Dv - P, P - D
    out["gain"], out["loss"] = gain, loss
    if gain <= 0:
        out["reason"] = "no_gain"
        return out
    if loss <= 0:
        out["reason"] = "no_loss"
        return out
    rate = tax / 100.0
    gain_net = gain * (1 - rate)
    loss_net = loss * (1 - rate) if tax_on_loss else loss
    out.update({
        "status": "ok", "gain_net": gain_net, "loss_net": loss_net,
        "p_min_gross": loss / (loss + gain), "p_min_net": loss_net / (loss_net + gain_net),
    })
    if q is not None:
        out["expected_profit_gross"] = q * gain - (1 - q) * loss
        out["expected_profit_net"] = q * gain_net - (1 - q) * loss_net
    return out
