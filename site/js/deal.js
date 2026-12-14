/* Pagina de detaliu a unei tranzacții: tranzactie.html#TICKER (F2, F3, F4, F5, F6, F7). */
document.addEventListener("DOMContentLoaded", function () {
  "use strict";
  var MA = window.MA, C = window.MergerCalc;
  var main = document.getElementById("main");
  var body = document.getElementById("deal-body");
  var D = null;   // toate datele încărcate o singură dată
  var FIELDS = [["offer_price_cash", "Preț ofertă cash / acțiune"], ["consideration_type", "Tip contraprestație"],
    ["acquirer_name", "Cumpărător"], ["financing", "Finanțare"], ["announced_date", "Data anunțului"],
    ["closing_period", "Perioada de închidere (text original)"], ["proposed_close_date", "Data de închidere propusă"]];
  var REF = { unaffected_date: "unaffected_date (ultima zi neafectată)", announced_date: "ultima zi de tranzacționare înainte de anunț" };

  function key(d) { return String(d.id || d.target_ticker).toUpperCase(); }

  function section(id, title, html) {
    return '<section id="sec-' + id + '"><h2>' + title + "</h2>" + html + "</section>";
  }

  function val(k, f) {
    if (!f || f.value === null || f.value === undefined) return '<span class="muted">– (negăsit)</span>';
    if (k === "offer_price_cash") return MA.usd(f.value);
    if (k === "consideration_type") return MA.esc(MA.CONS_LABELS[f.value] || f.value);
    return MA.esc(f.value);
  }

  function listDeals(deals) {
    body.innerHTML = '<p>Alege o tranzacție:</p><ul class="list">' + deals.map(function (d) {
      return '<li><a href="' + MA.esc(MA.detailHref(d.target_ticker)) + '">' + MA.esc(d.target_ticker) + "</a> – " +
        MA.esc(d.target_name || "") + "</li>";
    }).join("") + "</ul>";
  }

  function render() {
    var deals = MA.mergeDeals(D.auto, D.manual);
    var want = decodeURIComponent((location.hash || "").replace(/^#/, "")).toUpperCase();
    var deal = deals.filter(function (d) { return d.target_ticker.toUpperCase() === want || key(d) === want; })[0];
    if (!deal) {
      document.getElementById("deal-title").textContent = "Tranzacție";
      listDeals(deals);
      if (want) body.insertAdjacentHTML("afterbegin", '<p class="neg">Nu am găsit tranzacția „' + MA.esc(want) + "”.</p>");
      return;
    }
    var k = key(deal), t = deal.target_ticker;
    document.title = t + " · Merger Arb";
    document.getElementById("deal-title").textContent = t + " – " + (deal.target_name || "");
    document.getElementById("deal-lead").textContent = "Cumpărător: " + (deal.acquirer_name || "?") + " · status: " +
      (MA.STATUS_LABELS[deal.status] || deal.status || "activă");
    var tax = parseFloat(MA.storeGet("ma-tax", String((window.MA_CONFIG || {}).defaultTaxPct || 16)));
    var p = D.prices[t] || null, price = p ? Number(p.price) : null;
    var auto = D.down[k] || null;
    var down = deal.downside_price ? { v: Number(deal.downside_price), s: "valoare manuală (are prioritate)" } :
      (auto && auto.status === "ok" ? { v: Number(auto.close), s: auto.label } : { v: null, s: "lipsă" });
    var days = C.daysUntil(deal.expected_close_date);
    var html = "";

    // Rezumat
    var res = null;
    if (price && days > 0) {
      try { res = C.calculate({ current_price: price, offer_price: deal.offer_price_cash, days: days,
        expected_dividends: Number(deal.expected_dividends) || 0, tax_pct: tax }); } catch (e) { res = null; }
    }
    var be = C.breakEven({ current_price: price, offer_price: deal.offer_price_cash, downside_price: down.v,
      expected_dividends: Number(deal.expected_dividends) || 0, tax_pct: tax,
      tax_on_loss: !!(window.MA_CONFIG || {}).breakevenTaxOnLoss });
    html += section("rezumat", "Rezumat", '<dl class="kv card">' +
      "<dt>Preț ofertă</dt><dd>" + MA.usd(Number(deal.offer_price_cash)) + "</dd>" +
      "<dt>Preț curent</dt><dd>" + (price ? MA.usd(price) + ' <span class="muted">(' + MA.esc(p.source) + ", " + MA.esc(MA.ago(p.fetched_at)) + ")</span>" : "–") + "</dd>" +
      "<dt>Spread brut</dt><dd>" + (res ? MA.pct(res.gross_spread) : "–") + "</dd>" +
      "<dt>Anualizat simplu / compus</dt><dd>" + (res ? MA.pct(res.annualized_simple) + " / " + MA.pct(res.annualized_compound) : "–") + "</dd>" +
      "<dt>Închidere estimată</dt><dd>" + MA.esc(deal.expected_close_date || "–") + (days !== null ? " (" + days + " zile)" : "") + "</dd>" +
      "<dt>Downside folosit</dt><dd>" + (down.v ? MA.usd(down.v) : "–") + ' <span class="muted">' + MA.esc(down.s) + "</span></dd>" +
      "<dt>Probabilitate minimă</dt><dd>" + (be.status === "ok" ? MA.pct(be.p_min_gross, 1) + " brut · " + MA.pct(be.p_min_net, 1) + " după impozit" :
        'n/a <span class="muted">' + MA.esc(C.NA_REASONS[be.reason] || "") + "</span>") + "</dd>" +
      '</dl><p><a href="calculator.html?' + MA.esc(new URLSearchParams({ price: price || "", offer: deal.offer_price_cash,
        div: deal.expected_dividends || 0, date: deal.expected_close_date || "", down: down.v || "", t: t }).toString()) +
      '">Deschide în Calculator</a></p>');

    // Downside (F4)
    var dh = "<p>Manual: " + (deal.downside_price ? MA.usd(Number(deal.downside_price)) + " (are prioritate)" : "necompletat") + "</p>";
    if (auto) {
      dh += "<p>Automat: " + (auto.status === "ok" ? "<strong>" + MA.usd(auto.close) + "</strong> – " + MA.esc(auto.label) +
        " · sursa folosită: " + MA.esc(REF[auto.used] || auto.used) : '<span class="neg">indisponibil</span> – ' + MA.esc(auto.warning || "")) + "</p>";
      dh += '<div class="table-wrap"><table><thead><tr><th>Referință</th><th>Data de referință</th><th>Zi de tranzacționare</th>' +
        '<th class="num">Închidere</th><th>Sursă</th><th>Observații</th></tr></thead><tbody>' +
        (auto.candidates || []).map(function (c) {
          return "<tr><td>" + MA.esc(REF[c.reference] || c.reference) + (c.reference === auto.used ? ' <span class="badge ok">folosită</span>' : "") +
            "</td><td>" + MA.esc(c.reference_date) + "</td><td>" + MA.esc(c.trading_day || "–") + '</td><td class="num">' +
            (c.close ? MA.usd(c.close) : "–") + "</td><td>" + MA.esc(c.source || "–") + '</td><td class="wrap">' +
            MA.esc(c.warning || c.note || "") + "</td></tr>";
        }).join("") + "</tbody></table></div>";
    } else {
      dh += '<p class="muted">Jobul „downside” nu a rulat încă pentru această tranzacție.</p>';
    }
    dh += '<p class="meta-line">Pentru a folosi altă zi de referință (ex. înainte de o propunere inițială), adaugă în deals_manual.json ' +
      'câmpul „unaffected_date” cu ultima zi de tranzacționare neafectată (ex. "2025-11-07").</p>';
    html += section("downside", "Downside", dh);

    // Extrageri (F1)
    var drs = D.drafts.filter(function (x) { return x.deal_id === k; });
    var eh = drs.length ? drs.slice(0, 5).map(function (dr) {
      var comp = dr.comparison || {};
      var compTxt = comp.status === "mismatch" ? '<span class="badge error">preț/dată diferită – verifică</span>' :
        comp.status === "ok" ? '<span class="badge ok">coincide cu deals_manual.json</span>' : "";
      return '<details' + (comp.status === "mismatch" ? " open" : "") + "><summary>" + MA.esc(dr.form) + " din " + MA.esc(dr.filed_date) +
        (dr.is_amendment ? ' <span class="badge warning">amendament</span>' : "") + " " + compTxt + "</summary>" +
        '<div class="table-wrap"><table class="field-table"><thead><tr><th>Câmp</th><th>Valoare</th><th>Încredere</th><th>Fragment</th></tr></thead><tbody>' +
        FIELDS.map(function (fd) {
          var f = dr[fd[0]];
          return "<tr><td>" + fd[1] + "</td><td>" + val(fd[0], f) + "</td><td>" + MA.confBadge(f && f.confidence) +
            '</td><td class="snip">' + MA.esc((f && f.snippet) || "") + "</td></tr>";
        }).join("") + '</tbody></table></div><ul class="verify-list">' + (dr.verify_list || []).map(function (v) {
          return "<li>" + MA.esc(v) + "</li>"; }).join("") + "</ul>" + MA.link(dr.url_index, "Documentul în EDGAR ↗") + "</details>";
    }).join("") : '<p class="muted">Nicio extragere încă pentru această tranzacție.</p>';
    html += section("extrageri", "Extrageri automate (de verificat)", eh);

    // Filing-uri (F2)
    var st = D.filings[k];
    var fh = st ? '<p class="meta-line">CIK ' + MA.esc(st.cik) + " · ultima verificare " + MA.esc(MA.ago(st.checked_at)) +
      (st.completion ? ' · <span class="badge ok">filing de finalizare: ' + MA.esc(st.completion.form) + "</span>" : "") + "</p>" +
      '<div class="table-wrap"><table><thead><tr><th>Depus</th><th>Formular</th><th>Semne</th><th>Link</th></tr></thead><tbody>' +
      (st.filings || []).map(function (f) {
        return "<tr><td>" + MA.esc(f.filed_date) + "</td><td>" + MA.esc(f.form) + (f.items && f.items.length ? ' <span class="muted">Item ' +
          MA.esc(f.items.join(", ")) + "</span>" : "") + "</td><td>" + (f.is_new ? '<span class="badge info">nou</span> ' : "") +
          (f.is_amendment ? '<span class="badge warning">amendament</span> ' : "") + (f.completion ? '<span class="badge ok">finalizare</span>' : "") +
          "</td><td>" + MA.link(f.url_index, "EDGAR ↗") + "</td></tr>";
      }).join("") + "</tbody></table></div>" : '<p class="muted">Jobul „deal_filings” nu a rulat încă.</p>';
    html += section("filinguri", "Filing-uri", fh);

    // Repere (F3)
    var ms = D.milestones.filter(function (m) { return m.ticker === t; });
    html += section("repere", "Repere", ms.length ? '<ul class="list">' + ms.map(function (m) {
      return "<li><strong>" + MA.esc(m.date || "fără dată") + "</strong> – " + MA.esc(m.label) + " " + MA.confBadge(m.confidence) +
        (m.snippet ? '<p class="meta-line">' + MA.esc(m.snippet) + "</p>" : " ") + (MA.safeUrl(m.url) ? MA.link(m.url, "sursă ↗") : "") + "</li>";
    }).join("") + '</ul><p><a href="calendar.html">Vezi calendarul complet</a></p>' : '<p class="muted">Niciun reper încă.</p>');

    // Știri (F6) și riscuri (F7)
    var dn = D.news[k];
    var nh = "";
    if (dn && dn.risk_summary && Object.keys(dn.risk_summary.categories || {}).length) {
      nh += '<div class="chips">' + Object.keys(dn.risk_summary.categories).map(function (c) {
        var x = dn.risk_summary.categories[c];
        return MA.riskBadge({ category: c, label: x.label + " (" + x.count + ")", severity: x.severity });
      }).join("") + "</div>";
    }
    nh += dn && dn.items.length ? '<ul class="list">' + dn.items.map(function (n) {
      return '<li><div class="title">' + MA.link(n.url, n.title || n.url) + "</div>" +
        '<div class="meta-line">' + MA.esc(n.source) + " · " + MA.fmtDate(n.published) + ' · potrivire ' + MA.esc(n.match_score) +
        " (" + MA.esc((n.match_reasons || []).join(", ")) + ")</div>" + (n.summary ? "<p>" + MA.esc(n.summary) + "</p>" : "") +
        '<div class="chips">' + (n.risk_tags || []).map(MA.riskBadge).join("") + "</div></li>";
    }).join("") + "</ul>" : '<p class="muted">Nicio știre potrivită încă.</p>';
    html += section("stiri", "Știri", nh);

    body.innerHTML = html;
    MA.setLastUpdate(D.genAt, "Ultima actualizare a datelor");
  }

  document.querySelectorAll(".section-nav a").forEach(function (a) {
    a.addEventListener("click", function (e) {
      e.preventDefault();
      var el = document.getElementById("sec-" + a.getAttribute("data-sec"));
      if (el) el.scrollIntoView();
    });
  });

  MA.showModeBanner(main).then(function () {
    return Promise.all(["deals.json", "deals_manual.json", "prices_latest.json", "downside_auto.json", "deal_drafts.json",
      "deal_filings_state.json", "milestones.json", "deal_news.json"].map(MA.load));
  }).then(function (r) {
    D = { auto: r[0], manual: r[1], prices: (r[2] && r[2].prices) || {}, down: (r[3] && r[3].deals) || {},
      drafts: (r[4] && r[4].drafts) || [], filings: (r[5] && r[5].deals) || {}, milestones: (r[6] && r[6].items) || [],
      news: (r[7] && r[7].deals) || {}, genAt: r[2] && r[2].generated_at };
    render();
    window.addEventListener("hashchange", render);
  });
});
