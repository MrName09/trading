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

  var autoDown = {}, filingsState = {}, dealNews = {}, mismatches = {};
  var taxOnLoss = !!(window.MA_CONFIG || {}).breakevenTaxOnLoss;

  function downsideFor(d) {
    if (d.downside_price) return { value: Number(d.downside_price), source: "manual", label: "valoare manuală" };
    var a = autoDown[String(d.id || d.target_ticker).toUpperCase()];
    if (a && a.status === "ok") return { value: Number(a.close), source: "auto", label: a.label };
    return { value: null, source: "none", label: "lipsă" };
  }

  function compute(deals, prices, tax) {
    return deals.map(function (d) {
      var p = prices[String(d.target_ticker).toUpperCase()] || null;
      var days = C.daysUntil(d.expected_close_date);
      var r = { deal: d, ticker: d.target_ticker, name: d.target_name || "", offer: Number(d.offer_price_cash),
        price: p ? Number(p.price) : null, priceInfo: p, days: days, status: d.status || "active",
        spread: null, annual: null, compound: null, net: null, error: null, pmin: null, be: null, down: downsideFor(d) };
      r.be = C.breakEven({ current_price: r.price, offer_price: r.offer, downside_price: r.down.value,
        expected_dividends: Number(d.expected_dividends) || 0, tax_pct: tax, tax_on_loss: taxOnLoss });
      r.pmin = r.be.status === "ok" ? r.be.p_min_gross : null;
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
      var priceCell = r.price ? MA.usd(r.price) + '<br><span class="muted" title="' + MA.esc((p.source || "") + ", " +
        MA.ago(p.fetched_at)) + '">' + MA.esc(MA.ago(p.fetched_at).replace("acum ", "")) + "</span>" : '<span class="muted">–</span>';
      if (p && p.cross_check && p.cross_check.ok === false) priceCell += ' <span class="badge warning" title="Sursele de preț diferă">≠ ' +
        MA.num(p.cross_check.diff_pct) + "%</span>";
      var calcHref = "calculator.html?" + new URLSearchParams({
        price: r.price || "", offer: r.offer || "", div: d.expected_dividends || 0,
        date: d.expected_close_date || "", down: r.down.value || "", t: r.ticker
      }).toString();
      return "<tr>" +
        '<td><a href="' + MA.esc(MA.detailHref(r.ticker)) + '" title="Detalii, filing-uri, calendar și știri"><strong>' +
          MA.esc(r.ticker) + "</strong></a>" + (d.source === "demo" || d.demo ? ' <span class="badge demo">DEMO</span>' :
          d.source === "manual" ? ' <span class="badge">manual</span>' : "") + "</td>" +
        '<td class="wrap"' + (d.notes ? ' title="' + MA.esc(d.notes) + '"' : "") + ">" + MA.esc(r.name || "–") +
          '<br><span class="muted">← ' + MA.esc(d.acquirer_name || "?") + "</span>" + (d.notes ? ' <span class="muted">ⓘ</span>' : "") + signals(d) + "</td>" +
        '<td class="num">' + MA.usd(r.offer) + (Number(d.expected_dividends) ? '<br><span class="muted">+ div. ' + MA.usd(Number(d.expected_dividends)) + "</span>" : "") + "</td>" +
        '<td class="num">' + priceCell + "</td>" +
        '<td class="num ' + MA.signClass(r.spread) + '">' + (r.error ? '<span class="muted">' + MA.esc(r.error) + "</span>" : MA.pct(r.spread)) + "</td>" +
        '<td class="num ' + MA.signClass(r.annual) + '">' + MA.pct(r.annual) +
          (r.compound !== null ? '<br><span class="muted" title="Anualizat compus">comp. ' + MA.pct(r.compound) + "</span>" : "") + "</td>" +
        '<td class="num ' + MA.signClass(r.net) + '">' + MA.pct(r.net) + "</td>" +
        pminCell(r) +
        '<td class="num">' + (r.days === null ? "–" : MA.esc(r.days)) + '<br><span class="muted">' + MA.esc(d.expected_close_date || "") + "</span></td>" +
        '<td><span class="badge ' + MA.esc(r.status) + '">' + MA.esc(MA.STATUS_LABELS[r.status] || r.status) + "</span></td>" +
        "<td>" + (MA.safeUrl(d.filing_url) ? MA.link(d.filing_url, "EDGAR ↗") : "–") + "</td>" +
        '<td><a href="' + MA.esc(calcHref) + '">Calculează</a></td>' +
        "</tr>";
    }).join("");
  }

  function signals(d) {
    var k = String(d.id || d.target_ticker).toUpperCase(), out = [];
    var st = filingsState[k];
    if (st && st.latest_new) {
      var f = st.latest_new;
      out.push((MA.safeUrl(f.url_index) ? '<a href="' + MA.esc(f.url_index) + '" target="_blank" rel="noopener noreferrer">' : "") +
        '<span class="badge ' + (f.is_amendment ? "warning" : "info") + '" title="Depus ' + MA.esc(f.filed_date) + '">filing nou: ' +
        MA.esc(f.form) + "</span>" + (MA.safeUrl(f.url_index) ? "</a>" : ""));
    }
    if (mismatches[k]) out.push('<a href="' + MA.esc(MA.detailHref(d.target_ticker)) + '"><span class="badge error">preț/dată diferită – verifică</span></a>');
    var rs = dealNews[k] && dealNews[k].risk_summary;
    if (rs && rs.categories) {
      Object.keys(rs.categories).forEach(function (c) {
        var x = rs.categories[c];
        out.push(MA.riskBadge({ category: c, label: x.label + " (" + x.count + ")", severity: x.severity }));
      });
    }
    return out.length ? '<div class="chips">' + out.join("") + "</div>" : "";
  }

  function pminCell(r) {
    var be = r.be, dn = r.down;
    var downTxt = dn.value === null ? "downside lipsă" : "downside " + MA.usd(dn.value) + " (" + dn.label + ")";
    if (!be || be.status !== "ok") {
      var why = be && be.reason ? C.NA_REASONS[be.reason] : "date lipsă";
      return '<td class="num" title="' + MA.esc("n/a: " + why + " · " + downTxt) + '"><span class="muted">n/a</span></td>';
    }
    var tip = "Probabilitatea minimă de reușită la care profitul așteptat este zero. Brut: pierdere / (pierdere + câștig) = " +
      MA.usd(be.loss) + " / (" + MA.usd(be.loss) + " + " + MA.usd(be.gain) + "). După impozit: câștigul redus cu impozitul" +
      (taxOnLoss ? " și pierderea la fel" : ", pierderea neschimbată") + ". " + downTxt + ".";
    return '<td class="num" title="' + MA.esc(tip) + '">' + MA.pct(be.p_min_gross, 1) +
      '<br><span class="muted">net ' + MA.pct(be.p_min_net, 1) + (dn.source === "auto" ? " · auto" : "") + "</span></td>";
  }

  function refresh() { render(filtered()); }

  MA.showModeBanner(main).then(function () {
    return Promise.all([MA.load("deals.json"), MA.load("deals_manual.json"), MA.load("prices_latest.json"),
      MA.load("downside_auto.json"), MA.load("deal_filings_state.json"), MA.load("deal_news.json"),
      MA.load("deal_drafts.json")]);
  }).then(function (res) {
    autoDown = (res[3] && res[3].deals) || {};
    filingsState = (res[4] && res[4].deals) || {};
    dealNews = (res[5] && res[5].deals) || {};
    ((res[6] && res[6].drafts) || []).forEach(function (dr) {
      if (dr.deal_id && dr.comparison && dr.comparison.status === "mismatch") mismatches[dr.deal_id] = dr;
    });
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
