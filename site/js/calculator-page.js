/* Pagina Calculator: legătura dintre formular și site/js/calc.js. */
document.addEventListener("DOMContentLoaded", function () {
  "use strict";
  var MA = window.MA, C = window.MergerCalc;
  var form = document.getElementById("calc-form");
  var out = document.getElementById("calc-results");
  var errBox = document.getElementById("calc-errors");
  var warnBox = document.getElementById("calc-warnings");
  var f = function (n) { return form.elements[n]; };
  var defaultTax = (window.MA_CONFIG || {}).defaultTaxPct || 16;

  f("tax_pct").value = MA.storeGet("ma-tax", String(defaultTax));

  // Precompletare din URL (linkul „Calculează” din Oportunități) – valorile sunt doar numere/date
  var q = new URLSearchParams(location.search);
  var map = { price: "current_price", offer: "offer_price", div: "expected_dividends", date: "close_date", down: "downside_price" };
  Object.keys(map).forEach(function (k) { if (q.get(k)) f(map[k]).value = q.get(k); });
  if (q.get("t")) document.querySelector("h1").textContent = "Calculator de arbitraj – " + q.get("t").slice(0, 10);

  var WARN = {
    negative_spread: "Spread negativ: prețul curent depășește oferta (piața poate anticipa o ofertă mai mare).",
    implied_probability_out_of_range: "Probabilitatea implicită iese din intervalul 0–100%: prețul curent nu se află între D și U.",
    no_downside_loss: "Prețul la eșec (D) nu este sub prețul curent – nu există pierdere în scenariul de eșec."
  };

  function val(name) { var v = f(name).value; return v === "" ? null : v; }

  function card(label, value, cls, title) {
    return '<div class="result"' + (title ? ' title="' + MA.esc(title) + '"' : "") + '><div class="label">' + MA.esc(label) +
      '</div><div class="value ' + (cls || "") + '">' + value + "</div></div>";
  }

  function update() {
    var date = val("close_date");
    if (date) {
      var d = C.daysUntil(date);
      if (d !== null) f("days").value = d;
    }
    var prob = val("probability_pct");
    var input = {
      current_price: val("current_price"), offer_price: val("offer_price"), days: val("days"),
      expected_dividends: val("expected_dividends") || 0, downside_price: val("downside_price"),
      up_value: val("up_value"), probability: prob === null ? null : Number(prob) / 100,
      shares: val("shares") || 100, commission_total: val("commission_total") || 0,
      tax_pct: val("tax_pct") === null ? defaultTax : val("tax_pct")
    };
    errBox.textContent = ""; warnBox.textContent = "";
    if (input.current_price === null || input.offer_price === null || input.days === null) {
      out.innerHTML = '<p class="muted">Completează prețul curent, prețul ofertei și data sau zilele până la închidere.</p>';
      return;
    }
    var r;
    try { r = C.calculate(input); } catch (e) {
      errBox.textContent = e.message || String(e);
      out.innerHTML = "";
      return;
    }
    MA.storeSet("ma-tax", String(input.tax_pct));
    var html = card("Spread brut", MA.pct(r.gross_spread), MA.signClass(r.gross_spread)) +
      card("Anualizat simplu", MA.pct(r.annualized_simple), MA.signClass(r.annualized_simple)) +
      card("Anualizat compus", MA.pct(r.annualized_compound), MA.signClass(r.annualized_compound)) +
      card("Câștig pe acțiune (U − P)", MA.usd(r.gain_per_share), MA.signClass(r.gain_per_share));
    if (r.implied_probability !== null) {
      html += card("Pierdere pe acțiune (P − D)", MA.usd(r.loss_per_share)) +
        card("Probabilitate implicită", MA.pct(r.implied_probability, 1)) +
        card("Probabilitate folosită", MA.pct(r.probability_used, 1)) +
        card("Raport câștig / pierdere", r.win_loss_ratio === null ? "–" : MA.num(r.win_loss_ratio)) +
        card("Așteptare pe acțiune", MA.usd(r.expected_value_per_share), MA.signClass(r.expected_value_per_share),
          "Zero dacă folosești probabilitatea implicită") +
        card("Așteptare (% din preț)", MA.pct(r.expected_return), MA.signClass(r.expected_return));
    }
    html += card("Profit brut total", MA.usd(r.gross_profit_total), MA.signClass(r.gross_profit_total)) +
      card("Impozit estimat", MA.usd(r.tax_total)) +
      card("Profit net total", MA.usd(r.net_profit_total), MA.signClass(r.net_profit_total)) +
      card("Spread net", MA.pct(r.net_spread), MA.signClass(r.net_spread)) +
      card("Net anualizat simplu", MA.pct(r.net_annualized_simple), MA.signClass(r.net_annualized_simple)) +
      card("Net anualizat compus", MA.pct(r.net_annualized_compound), MA.signClass(r.net_annualized_compound));
    var be = C.breakEven({ current_price: input.current_price, offer_price: input.offer_price,
      downside_price: input.downside_price, expected_dividends: input.expected_dividends, tax_pct: input.tax_pct,
      tax_on_loss: !!(window.MA_CONFIG || {}).breakevenTaxOnLoss, my_probability: input.probability });
    if (be.status === "ok") {
      html += card("Probabilitate minimă (brut)", MA.pct(be.p_min_gross, 1), "", "pierdere / (pierdere + câștig)") +
        card("Probabilitate minimă (după impozit)", MA.pct(be.p_min_net, 1), "", "câștigul redus cu impozitul");
      if (be.expected_profit_net !== null) {
        html += card("Profit așteptat cu probabilitatea mea (brut, pe acțiune)", MA.usd(be.expected_profit_gross), MA.signClass(be.expected_profit_gross)) +
          card("Profit așteptat cu probabilitatea mea (după impozit, pe acțiune)", MA.usd(be.expected_profit_net), MA.signClass(be.expected_profit_net));
      }
    } else {
      html += card("Probabilitate minimă", "n/a", "muted", C.NA_REASONS[be.reason] || "");
    }
    out.innerHTML = html;
    if (be.status !== "ok") warnBox.textContent += " Probabilitate minimă n/a: " + (C.NA_REASONS[be.reason] || "");
    warnBox.textContent = r.warnings.map(function (w) { return WARN[w] || w; }).join(" ");
  }

  form.addEventListener("input", update);
  form.addEventListener("submit", function (e) { e.preventDefault(); update(); });
  update();
});
