/* Pagina Oportunități: îmbină tranzacțiile cu prețurile și calculează spread-ul. */
document.addEventListener("DOMContentLoaded", function () {
  "use strict";
  var MA = window.MA, C = window.MergerCalc;
  var main = document.getElementById("main");
  var tbody = document.querySelector("#deals-table tbody");
  var taxInput = document.getElementById("f-tax");
  var defaultTax = (window.MA_CONFIG || {}).defaultTaxPct || 16;
  taxInput.value = MA.storeGet("ma-tax", String(defaultTax));
  var rows = [];

  function compute(deals, prices, tax) {
    return deals.map(function (d) {
      var p = prices[String(d.target_ticker).toUpperCase()] || null;
      var days = C.daysUntil(d.expected_close_date);
      var r = { deal: d, ticker: d.target_ticker, name: d.target_name || "", offer: Number(d.offer_price_cash),
        price: p ? Number(p.price) : null, priceInfo: p, days: days, status: d.status || "active",
        spread: null, annual: null, compound: null, net: null, error: null };
      if (r.price && r.offer && days !== null && days > 0) {
        try {
          var res = C.calculate({ current_price: r.price, offer_price: r.offer, days: days,
            expected_dividends: Number(d.expected_dividends) || 0, tax_pct: tax });
          r.spread = res.gross_spread; r.annual = res.annualized_simple;
          r.compound = res.annualized_compound; r.net = res.net_annualized_simple;
        } catch (e) { r.error = e.message; }
      } else if (days !== null && days <= 0) {
        r.error = "data de închidere a trecut";
      } else if (!r.price) {
        r.error = "fără preț";
      }
      return r;
    });
  }

  function filtered() {
    var q = document.getElementById("f-search").value.trim().toLowerCase();
    var st = document.getElementById("f-status").value;
    var min = parseFloat(document.getElementById("f-minspread").value);
    return rows.filter(function (r) {
      if (q && (r.ticker + " " + r.name + " " + (r.deal.acquirer_name || "")).toLowerCase().indexOf(q) === -1) return false;
      if (st === "open" && !(r.status === "active" || r.status === "pending")) return false;
      if (st && st !== "open" && r.status !== st) return false;
      if (!isNaN(min) && (r.spread === null || r.spread * 100 < min)) return false;
      return true;
    });
  }

  function render(list) {
    if (!list.length) {
      tbody.innerHTML = '<tr><td colspan="12" class="muted">Nicio tranzacție. Adaugă oferte în data/deals_manual.json ' +
        "(vezi PASI_PENTRU_MINE.md) sau schimbă filtrele.</td></tr>";
      return;
    }
    tbody.innerHTML = list.map(function (r) {
      var d = r.deal, p = r.priceInfo;
      var priceCell = r.price ? MA.usd(r.price) + '<br><span class="muted">' + MA.esc(p.source || "") + ", " +
        MA.esc(MA.ago(p.fetched_at)) + "</span>" : '<span class="muted">–</span>';
      if (p && p.cross_check && p.cross_check.ok === false) priceCell += ' <span class="badge warning" title="Sursele de preț diferă">≠ ' +
        MA.num(p.cross_check.diff_pct) + "%</span>";
      var calcHref = "calculator.html?" + new URLSearchParams({
        price: r.price || "", offer: r.offer || "", div: d.expected_dividends || 0,
        date: d.expected_close_date || "", down: d.downside_price || "", t: r.ticker
      }).toString();
      return "<tr>" +
        "<td><strong>" + MA.esc(r.ticker) + "</strong>" + (d.source === "demo" || d.demo ? ' <span class="badge demo">DEMO</span>' :
          d.source === "manual" ? ' <span class="badge">manual</span>' : "") + "</td>" +
        '<td class="wrap"' + (d.notes ? ' title="' + MA.esc(d.notes) + '"' : "") + ">" + MA.esc(r.name || "–") +
          '<br><span class="muted">← ' + MA.esc(d.acquirer_name || "?") + "</span>" + (d.notes ? ' <span class="muted">ⓘ</span>' : "") + "</td>" +
        '<td class="num">' + MA.usd(r.offer) + (Number(d.expected_dividends) ? '<br><span class="muted">+ div. ' + MA.usd(Number(d.expected_dividends)) + "</span>" : "") + "</td>" +
        '<td class="num">' + priceCell + "</td>" +
        '<td class="num ' + MA.signClass(r.spread) + '">' + (r.error ? '<span class="muted">' + MA.esc(r.error) + "</span>" : MA.pct(r.spread)) + "</td>" +
        '<td class="num ' + MA.signClass(r.annual) + '">' + MA.pct(r.annual) + "</td>" +
        '<td class="num ' + MA.signClass(r.compound) + '">' + MA.pct(r.compound) + "</td>" +
        '<td class="num ' + MA.signClass(r.net) + '">' + MA.pct(r.net) + "</td>" +
        '<td class="num">' + (r.days === null ? "–" : MA.esc(r.days)) + '<br><span class="muted">' + MA.esc(d.expected_close_date || "") + "</span></td>" +
        '<td><span class="badge ' + MA.esc(r.status) + '">' + MA.esc(MA.STATUS_LABELS[r.status] || r.status) + "</span></td>" +
        "<td>" + (MA.safeUrl(d.filing_url) ? MA.link(d.filing_url, "EDGAR ↗") : "–") + "</td>" +
        '<td><a href="' + MA.esc(calcHref) + '">Calculează</a></td>' +
        "</tr>";
    }).join("");
  }

  function refresh() { render(filtered()); }

  MA.showModeBanner(main).then(function () {
    return Promise.all([MA.load("deals.json"), MA.load("deals_manual.json"), MA.load("prices_latest.json")]);
  }).then(function (res) {
    var deals = MA.mergeDeals(res[0], res[1]);
    var prices = (res[2] && res[2].prices) || {};
    var tax = parseFloat(taxInput.value);
    rows = compute(deals, prices, isNaN(tax) ? defaultTax : tax);
    refresh();
    var gen = res[2] && res[2].generated_at;
    MA.setLastUpdate(gen, "Ultima actualizare a prețurilor");
    document.getElementById("deals-meta").textContent = deals.length + " tranzacții (" +
      deals.filter(function (d) { return d.source === "manual"; }).length + " manuale).";
    MA.makeSortable(document.getElementById("deals-table"), filtered, render);
    taxInput.addEventListener("change", function () {
      var t = parseFloat(taxInput.value);
      if (isNaN(t) || t < 0 || t >= 100) { taxInput.value = defaultTax; t = defaultTax; }
      MA.storeSet("ma-tax", String(t));
      rows = compute(deals, prices, t);
      refresh();
    });
  }).catch(function (e) {
    tbody.innerHTML = '<tr><td colspan="12" class="neg">Eroare la încărcarea datelor: ' + MA.esc(e.message) + "</td></tr>";
  });

  ["f-search", "f-status", "f-minspread"].forEach(function (id) {
    document.getElementById(id).addEventListener("input", refresh);
  });
});
