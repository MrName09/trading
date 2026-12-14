"""Generează tests/cases.json cu valori așteptate calculate INDEPENDENT de src/finance.

Folosește fracții exacte (fractions.Fraction) pentru tot ce e rațional, ca rezultatele de
referință să nu depindă de implementarea testată. Rulează: python scripts/gen_cases.py
"""

from __future__ import annotations

import json
from fractions import Fraction as F
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "tests" / "cases.json"


def ref(c: dict) -> dict:
    P, O, N = F(str(c["current_price"])), F(str(c["offer_price"])), F(str(c["days"]))
    Dv = F(str(c.get("expected_dividends", 0)))
    U = F(str(c["up_value"])) if c.get("up_value") is not None else O + Dv
    D = F(str(c["downside_price"])) if c.get("downside_price") is not None else None
    shares = F(str(c.get("shares", 100)))
    comm = F(str(c.get("commission_total", 0)))
    tax = F(str(c.get("tax_pct", 16)))
    spread = (O + Dv - P) / P
    out = {
        "gross_spread": float(spread),
        "annualized_simple": float(spread * 365 / N),
        "annualized_compound": float(1 + spread) ** (365 / float(N)) - 1,
        "gain_per_share": float(U - P),
        "up_value": float(U),
    }
    if D is not None:
        implied = (P - D) / (U - D)
        prob = F(str(c["probability"])) if c.get("probability") is not None else implied
        gain, loss = U - P, P - D
        ev = prob * gain - (1 - prob) * loss
        out.update({
            "loss_per_share": float(loss),
            "implied_probability": float(implied),
            "probability_used": float(prob),
            "expected_value_per_share": float(ev),
            "expected_return": float(ev / P),
            "win_loss_ratio": float(gain / loss) if loss > 0 else None,
        })
    else:
        out.update({k: None for k in ("loss_per_share", "implied_probability", "probability_used",
                                      "expected_value_per_share", "expected_return", "win_loss_ratio")})
    gross = (O + Dv - P) * shares
    pre = gross - comm
    tax_total = pre * tax / 100 if pre > 0 else F(0)
    net = pre - tax_total
    net_spread = net / (P * shares)
    out.update({
        "gross_profit_total": float(gross),
        "tax_total": float(tax_total),
        "net_profit_total": float(net),
        "net_spread": float(net_spread),
        "net_annualized_simple": float(net_spread * 365 / N),
        "net_annualized_compound": (float(1 + net_spread) ** (365 / float(N)) - 1) if net_spread > -1 else None,
    })
    return out


OK_CASES = [
    ("Exemplul de bază: 95$ → 100$ (spread 5,26%)",
     {"current_price": 95, "offer_price": 100, "days": 180}),
    ("Cu dividende așteptate",
     {"current_price": 48.5, "offer_price": 50, "days": 120, "expected_dividends": 0.5}),
    ("Cu preț la eșec (probabilitate implicită)",
     {"current_price": 95, "offer_price": 100, "days": 180, "downside_price": 70}),
    ("Probabilitate proprie 90%",
     {"current_price": 95, "offer_price": 100, "days": 180, "downside_price": 70, "probability": 0.9}),
    ("Spread negativ (piața așteaptă ofertă mai mare)",
     {"current_price": 102, "offer_price": 100, "days": 60}),
    ("Termen scurt: 30 de zile",
     {"current_price": 24.6, "offer_price": 25, "days": 30}),
    ("Termen lung: 400 de zile",
     {"current_price": 80, "offer_price": 92, "days": 400, "downside_price": 55}),
    ("Comision 10$ și 200 de acțiuni",
     {"current_price": 95, "offer_price": 100, "days": 180, "commission_total": 10, "shares": 200}),
    ("Fără impozit (0%)",
     {"current_price": 95, "offer_price": 100, "days": 180, "tax_pct": 0}),
    ("Impozit 10%",
     {"current_price": 95, "offer_price": 100, "days": 180, "tax_pct": 10}),
    ("Comision mai mare decât profitul (fără impozit pe pierdere)",
     {"current_price": 99.9, "offer_price": 100, "days": 90, "commission_total": 50, "shares": 100}),
    ("Valoare U explicită (ex. CVR estimat)",
     {"current_price": 40, "offer_price": 42, "days": 150, "up_value": 43.5, "downside_price": 30}),
    ("Preț sub D: probabilitate implicită negativă (avertisment)",
     {"current_price": 28, "offer_price": 42, "days": 150, "downside_price": 30}),
    ("Spread zero",
     {"current_price": 100, "offer_price": 100, "days": 45, "downside_price": 80}),
    ("Prețuri fracționare (penny)",
     {"current_price": 3.17, "offer_price": 3.35, "days": 75, "downside_price": 1.9, "probability": 0.8}),
    ("Zile fracționare",
     {"current_price": 61.2, "offer_price": 63, "days": 45.5, "expected_dividends": 0.23}),
    ("Probabilitate 100%",
     {"current_price": 95, "offer_price": 100, "days": 180, "downside_price": 70, "probability": 1}),
]

ERROR_CASES = [
    ("Zile = 0", {"current_price": 95, "offer_price": 100, "days": 0}, "days_not_positive"),
    ("Zile negative", {"current_price": 95, "offer_price": 100, "days": -5}, "days_not_positive"),
    ("Preț curent 0", {"current_price": 0, "offer_price": 100, "days": 10}, "price_not_positive"),
    ("Preț ofertă negativ", {"current_price": 10, "offer_price": -1, "days": 10}, "offer_not_positive"),
    ("U mai mic decât D", {"current_price": 95, "offer_price": 100, "days": 30, "downside_price": 120},
     "up_not_greater_than_down"),
    ("U egal cu D", {"current_price": 95, "offer_price": 100, "days": 30, "downside_price": 100},
     "up_not_greater_than_down"),
    ("D zero", {"current_price": 95, "offer_price": 100, "days": 30, "downside_price": 0}, "downside_not_positive"),
    ("Probabilitate peste 1", {"current_price": 95, "offer_price": 100, "days": 30, "downside_price": 70,
                               "probability": 1.5}, "probability_out_of_range"),
    ("Impozit 100%", {"current_price": 95, "offer_price": 100, "days": 30, "tax_pct": 100}, "tax_out_of_range"),
    ("Comision negativ", {"current_price": 95, "offer_price": 100, "days": 30, "commission_total": -1},
     "commission_negative"),
    ("Dividende negative", {"current_price": 95, "offer_price": 100, "days": 30, "expected_dividends": -0.1},
     "dividends_negative"),
    ("Text în loc de număr", {"current_price": "abc", "offer_price": 100, "days": 30}, "invalid_number"),
    ("Preț lipsă", {"offer_price": 100, "days": 30}, "invalid_number"),
]


def ref_breakeven(c: dict) -> dict:
    """Referință independentă pentru F5 (fracții exacte)."""
    def f(k, default=None):
        v = c.get(k, default)
        return None if v is None else F(str(v))
    P, O, D = f("current_price"), f("offer_price"), f("downside_price")
    Dv, tax, q = f("expected_dividends", 0), f("tax_pct", 16), f("my_probability")
    na = {"status": "na", "gain": None, "loss": None, "gain_net": None, "loss_net": None, "p_min_gross": None,
          "p_min_net": None, "expected_profit_gross": None, "expected_profit_net": None}
    if P is None or O is None or D is None:
        return {**na, "reason": "missing_data"}
    if P <= 0 or O <= 0 or D <= 0 or Dv < 0 or not 0 <= tax < 100 or (q is not None and not 0 <= q <= 1):
        return {**na, "reason": "invalid_data"}
    gain, loss = O + Dv - P, P - D
    if gain <= 0:
        return {**na, "reason": "no_gain", "gain": float(gain), "loss": float(loss)}
    if loss <= 0:
        return {**na, "reason": "no_loss", "gain": float(gain), "loss": float(loss)}
    gn = gain * (1 - tax / 100)
    ln = loss * (1 - tax / 100) if c.get("tax_on_loss") else loss
    out = {"status": "ok", "reason": None, "gain": float(gain), "loss": float(loss), "gain_net": float(gn),
           "loss_net": float(ln), "p_min_gross": float(loss / (loss + gain)), "p_min_net": float(ln / (ln + gn)),
           "expected_profit_gross": None, "expected_profit_net": None}
    if q is not None:
        out["expected_profit_gross"] = float(q * gain - (1 - q) * loss)
        out["expected_profit_net"] = float(q * gn - (1 - q) * ln)
    return out


BREAKEVEN_CASES = [
    ("PRTH: ofertă 8,05, preț 7,93, downside 5,83 → ≈94,6%",
     {"current_price": 7.93, "offer_price": 8.05, "downside_price": 5.83}),
    ("PRTH cu probabilitatea mea 97%",
     {"current_price": 7.93, "offer_price": 8.05, "downside_price": 5.83, "my_probability": 0.97}),
    ("95 → 100, downside 70, impozit 16%",
     {"current_price": 95, "offer_price": 100, "downside_price": 70, "tax_pct": 16}),
    ("Fără impozit: brut = net",
     {"current_price": 95, "offer_price": 100, "downside_price": 70, "tax_pct": 0}),
    ("Impozitul se aplică și pierderii (opțiune)",
     {"current_price": 95, "offer_price": 100, "downside_price": 70, "tax_on_loss": True}),
    ("Cu dividende",
     {"current_price": 48.5, "offer_price": 50, "downside_price": 40, "expected_dividends": 0.5}),
    ("Câștig zero → n/a",
     {"current_price": 100, "offer_price": 100, "downside_price": 80}),
    ("Spread negativ → n/a",
     {"current_price": 31.4, "offer_price": 31, "downside_price": 22}),
    ("Downside peste preț → n/a",
     {"current_price": 40, "offer_price": 42, "downside_price": 41}),
    ("Downside egal cu prețul → n/a",
     {"current_price": 40, "offer_price": 42, "downside_price": 40}),
    ("Downside lipsă → n/a", {"current_price": 40, "offer_price": 42, "downside_price": None}),
    ("Preț lipsă → n/a", {"current_price": None, "offer_price": 42, "downside_price": 30}),
    ("Preț negativ → n/a", {"current_price": -1, "offer_price": 42, "downside_price": 30}),
    ("Probabilitate peste 1 → n/a",
     {"current_price": 40, "offer_price": 42, "downside_price": 30, "my_probability": 1.2}),
    ("Text cu virgulă zecimală",
     {"current_price": "7,93", "offer_price": "8,05", "downside_price": "5,83"}),
]


def main() -> None:
    cases = []
    for i, (name, inp) in enumerate(OK_CASES, 1):
        cases.append({"id": f"ok-{i:02d}", "name": name, "input": inp, "expected": ref(inp)})
    for i, (name, inp, code) in enumerate(ERROR_CASES, 1):
        cases.append({"id": f"err-{i:02d}", "name": name, "input": inp, "expected_error": code})
    payload = {
        "description": "Cazuri comune pentru calculatorul Python (src/finance) și JavaScript (site/js/calc.js). "
                       "Valorile așteptate sunt generate cu fracții exacte de scripts/gen_cases.py.",
        "tolerance": 1e-9,
        "cases": cases,
        "breakeven_cases": [
            {"id": f"be-{i:02d}", "name": name, "input": inp,
             "expected": ref_breakeven({k: (str(v).replace(",", ".") if isinstance(v, str) else v)
                                        for k, v in inp.items()})}
            for i, (name, inp) in enumerate(BREAKEVEN_CASES, 1)
        ],
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Scris {len(cases)} cazuri în {OUT}")


if __name__ == "__main__":
    main()
