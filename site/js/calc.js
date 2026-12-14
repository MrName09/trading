/*
 * Calculatorul de merger arbitrage – aceleași formule ca src/finance/calculator.py.
 * Funcționează în browser (window.MergerCalc) și în Node (require) pentru teste.
 */
(function (root) {
  "use strict";

  function CalcError(code, message) {
    this.name = "CalcError";
    this.code = code;
    this.message = message;
  }
  CalcError.prototype = Object.create(Error.prototype);

  var FIELDS = ["current_price", "offer_price", "days", "expected_dividends", "downside_price",
    "up_value", "probability", "commission_total", "shares", "tax_pct"];

  function num(label, value, optional) {
    if (value === null || value === undefined || value === "") {
      if (optional) return null;
      throw new CalcError("invalid_number", "Câmpul „" + label + "” este obligatoriu.");
    }
    var n = typeof value === "number" ? value : Number(String(value).replace(",", "."));
    if (typeof value === "boolean" || !isFinite(n)) {
      throw new CalcError("invalid_number", "Câmpul „" + label + "” nu este un număr valid.");
    }
    return n;
  }

  function validate(raw) {
    Object.keys(raw).forEach(function (k) {
      if (FIELDS.indexOf(k) === -1) throw new CalcError("unknown_field", "Câmp necunoscut: " + k);
    });
    var d = {
      expected_dividends: 0, commission_total: 0, shares: 100, tax_pct: 16
    };
    var r = Object.assign({}, d, raw);
    var v = {
      P: num("preț curent", r.current_price),
      O: num("preț ofertă", r.offer_price),
      N: num("zile", r.days),
      Dv: num("dividende", r.expected_dividends),
      D: num("preț la eșec", r.downside_price, true),
      U: num("valoare la închidere", r.up_value, true),
      prob: num("probabilitate", r.probability, true),
      comm: num("comision", r.commission_total),
      shares: num("număr acțiuni", r.shares),
      tax: num("impozit", r.tax_pct)
    };
    if (v.N <= 0) throw new CalcError("days_not_positive", "Numărul de zile până la închidere trebuie să fie mai mare ca 0.");
    if (v.P <= 0) throw new CalcError("price_not_positive", "Prețul curent trebuie să fie mai mare ca 0.");
    if (v.O <= 0) throw new CalcError("offer_not_positive", "Prețul ofertei trebuie să fie mai mare ca 0.");
    if (v.Dv < 0) throw new CalcError("dividends_negative", "Dividendele așteptate nu pot fi negative.");
    if (v.D !== null && v.D <= 0) throw new CalcError("downside_not_positive", "Prețul la eșec (D) trebuie să fie mai mare ca 0.");
    if (v.U !== null && v.U <= 0) throw new CalcError("up_not_positive", "Valoarea la închidere (U) trebuie să fie mai mare ca 0.");
    if (v.D !== null && (v.U !== null ? v.U : v.O + v.Dv) <= v.D) {
      throw new CalcError("up_not_greater_than_down", "Valoarea la închidere (U) trebuie să fie mai mare decât D.");
    }
    if (v.prob !== null && !(v.prob >= 0 && v.prob <= 1)) {
      throw new CalcError("probability_out_of_range", "Probabilitatea trebuie să fie între 0 și 1 (0%–100%).");
    }
    if (v.comm < 0) throw new CalcError("commission_negative", "Comisionul nu poate fi negativ.");
    if (v.shares <= 0) throw new CalcError("shares_not_positive", "Numărul de acțiuni trebuie să fie mai mare ca 0.");
    if (!(v.tax >= 0 && v.tax < 100)) throw new CalcError("tax_out_of_range", "Impozitul trebuie să fie între 0% și 100% (exclusiv).");
    return v;
  }

  function annualizeSimple(spread, days) { return spread * 365 / days; }
  function annualizeCompound(spread, days) {
    if (spread <= -1) return null;
    return Math.pow(1 + spread, 365 / days) - 1;
  }

  function calculate(raw) {
    var v = validate(raw || {});
    var U = v.U !== null ? v.U : v.O + v.Dv;
    var warnings = [];
    var spread = (v.O + v.Dv - v.P) / v.P;
    var gain = U - v.P;
    if (spread < 0) warnings.push("negative_spread");

    var loss = null, implied = null, used = null, ev = null, evRet = null, ratio = null;
    if (v.D !== null) {
      loss = v.P - v.D;
      implied = (v.P - v.D) / (U - v.D);
      if (!(implied >= 0 && implied <= 1)) warnings.push("implied_probability_out_of_range");
      used = v.prob !== null ? v.prob : implied;
      ev = used * gain - (1 - used) * loss;
      evRet = ev / v.P;
      ratio = loss > 0 ? gain / loss : null;
      if (loss <= 0) warnings.push("no_downside_loss");
    }

    var grossTotal = (v.O + v.Dv - v.P) * v.shares;
    var preTax = grossTotal - v.comm;
    var taxTotal = preTax > 0 ? preTax * v.tax / 100 : 0;
    var netTotal = preTax - taxTotal;
    var netSpread = netTotal / (v.P * v.shares);

    return {
      gross_spread: spread,
      annualized_simple: annualizeSimple(spread, v.N),
      annualized_compound: annualizeCompound(spread, v.N),
      gain_per_share: gain,
      up_value: U,
      loss_per_share: loss,
      implied_probability: implied,
      probability_used: used,
      expected_value_per_share: ev,
      expected_return: evRet,
      win_loss_ratio: ratio,
      gross_profit_total: grossTotal,
      tax_total: taxTotal,
      net_profit_total: netTotal,
      net_spread: netSpread,
      net_annualized_simple: annualizeSimple(netSpread, v.N),
      net_annualized_compound: annualizeCompound(netSpread, v.N),
      warnings: warnings
    };
  }

  /* Zile calendaristice între azi (UTC) și o dată YYYY-MM-DD; null dacă data lipsește. */
  function daysUntil(dateStr, now) {
    if (!dateStr) return null;
    var t = Date.parse(dateStr + "T00:00:00Z");
    if (isNaN(t)) return null;
    var base = now ? new Date(now) : new Date();
    var today = Date.UTC(base.getUTCFullYear(), base.getUTCMonth(), base.getUTCDate());
    return Math.round((t - today) / 86400000);
  }

  /* F5: probabilitatea minimă (break-even). Nu aruncă erori: întoarce status "na" cu motiv. */
  function optNum(v) {
    if (v === null || v === undefined || v === "" || typeof v === "boolean") return null;
    var n = typeof v === "number" ? v : Number(String(v).trim().replace(",", "."));
    return isFinite(n) ? n : null;
  }
  var NA_REASONS = {
    missing_data: "Lipsesc date (preț curent, ofertă sau downside).",
    invalid_data: "Date invalide (prețuri ≤ 0 sau negative).",
    no_gain: "Câștigul este ≤ 0: prețul curent este peste sau egal cu oferta (+ dividende).",
    no_loss: "Downside-ul este ≥ prețul curent: nu există pierdere în scenariul de eșec."
  };
  function breakEven(a) {
    a = a || {};
    var P = optNum(a.current_price), O = optNum(a.offer_price), D = optNum(a.downside_price);
    var Dv = optNum(a.expected_dividends); if (Dv === null) Dv = 0;
    var tax = optNum(a.tax_pct); if (tax === null) tax = 16;
    var q = optNum(a.my_probability);
    var out = { status: "na", reason: null, gain: null, loss: null, gain_net: null, loss_net: null,
      p_min_gross: null, p_min_net: null, expected_profit_gross: null, expected_profit_net: null };
    if (P === null || O === null || D === null) { out.reason = "missing_data"; return out; }
    if (P <= 0 || O <= 0 || D <= 0 || Dv < 0 || !(tax >= 0 && tax < 100) || (q !== null && !(q >= 0 && q <= 1))) {
      out.reason = "invalid_data"; return out;
    }
    var gain = O + Dv - P, loss = P - D;
    out.gain = gain; out.loss = loss;
    if (gain <= 0) { out.reason = "no_gain"; return out; }
    if (loss <= 0) { out.reason = "no_loss"; return out; }
    var rate = tax / 100;
    var gainNet = gain * (1 - rate);
    var lossNet = a.tax_on_loss ? loss * (1 - rate) : loss;
    out.status = "ok"; out.gain_net = gainNet; out.loss_net = lossNet;
    out.p_min_gross = loss / (loss + gain);
    out.p_min_net = lossNet / (lossNet + gainNet);
    if (q !== null) {
      out.expected_profit_gross = q * gain - (1 - q) * loss;
      out.expected_profit_net = q * gainNet - (1 - q) * lossNet;
    }
    return out;
  }

  var api = { calculate: calculate, validate: validate, CalcError: CalcError,
    annualizeSimple: annualizeSimple, annualizeCompound: annualizeCompound, daysUntil: daysUntil,
    breakEven: breakEven, NA_REASONS: NA_REASONS };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.MergerCalc = api;
})(this);
