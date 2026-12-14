/* Pagina Candidați noi. */
document.addEventListener("DOMContentLoaded", function () {
  "use strict";
  var MA = window.MA;
  var main = document.getElementById("main");
  var list = document.getElementById("cand-list");
  var items = [];

  function template(c) {
    return {
      id: (c.ticker || "TICKER") + "-" + String(c.filed_date || "").slice(0, 7),
      target_ticker: c.ticker || "COMPLETEAZĂ",
      target_name: c.company_name || "",
      acquirer_name: c.filer_name && c.filer_name !== c.company_name ? c.filer_name : "COMPLETEAZĂ",
      offer_price_cash: 0,
      expected_dividends: 0,
      downside_price: null,
      announced_date: c.filed_date || null,
      expected_close_date: "AAAA-LL-ZZ",
      status: "active",
      filing_url: c.url_index || null,
      notes: "Din candidatul " + c.accession + " (" + c.form + ")"
    };
  }

  function filtered() {
    var q = document.getElementById("f-search").value.trim().toLowerCase();
    var form = document.getElementById("f-form").value;
    var min = parseFloat(document.getElementById("f-score").value);
    var tick = document.getElementById("f-ticker").value;
    return items.filter(function (c) {
      if (form && c.form !== form) return false;
      if (!isNaN(min) && (c.score || 0) < min) return false;
      if (tick && !c.ticker) return false;
      if (q) {
        var hay = [c.company_name, c.ticker, c.filer_name, (c.matched_keywords || []).join(" "), c.context].join(" ").toLowerCase();
        if (hay.indexOf(q) === -1) return false;
      }
      return true;
    });
  }

  function render() {
    var data = filtered();
    if (!data.length) { list.innerHTML = '<li class="muted">Niciun candidat pentru filtrele alese.</li>'; return; }
    list.innerHTML = data.map(function (c, i) {
      var kws = (c.matched_keywords || []).map(function (k) { return '<span class="badge">' + MA.esc(k) + "</span>"; }).join("");
      return "<li>" +
        '<div class="title">' + MA.esc(c.company_name || "?") + (c.ticker ? " (" + MA.esc(c.ticker) + ")" : ' <span class="muted">(fără ticker)</span>') +
        (c.demo ? ' <span class="badge demo">DEMO</span>' : "") + "</div>" +
        '<div class="meta-line">' + MA.esc(c.form) + " · depus " + MA.esc(c.filed_date || "?") + " · scor " + MA.esc(c.score) +
        (c.filer_name && c.filer_name !== c.company_name ? " · depus de " + MA.esc(c.filer_name) + (c.filer_ticker ? " (" + MA.esc(c.filer_ticker) + ")" : "") : "") +
        (c.items && c.items.length ? " · Item " + MA.esc(c.items.join(", ")) : "") + "</div>" +
        '<div class="chips">' + kws + "</div>" +
        (c.context ? '<p class="meta-line">' + MA.esc(c.context) + "</p>" : "") +
        "<details><summary>Primele caractere din document</summary><pre class=\"snippet\">" + MA.esc(c.snippet || "") + "</pre></details>" +
        '<div class="chips">' + MA.link(c.url_index, "Deschide în EDGAR ↗") +
        ' <button type="button" class="secondary" data-copy="' + i + '">Copiază pentru deals_manual.json</button></div>' +
        "</li>";
    }).join("");
    list.querySelectorAll("button[data-copy]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var c = data[Number(btn.getAttribute("data-copy"))];
        MA.copyText(JSON.stringify(template(c), null, 2)).then(function () {
          btn.textContent = "Copiat ✓ – lipește în lista \"deals\"";
        }, function () { btn.textContent = "Copierea a eșuat"; });
      });
    });
  }

  var edit = MA.editUrl("data/deals_manual.json");
  document.getElementById("edit-hint").innerHTML = edit ?
    "După copiere: " + MA.link(edit, "editează deals_manual.json în GitHub ↗") + " și lipește intrarea în lista „deals”." :
    "După copiere, editează data/deals_manual.json în repository-ul tău GitHub (vezi PASI_PENTRU_MINE.md).";

  MA.showModeBanner(main).then(function () { return MA.load("candidates.json"); }).then(function (d) {
    items = (d && d.candidates) || [];
    var forms = Array.from(new Set(items.map(function (c) { return c.form; }))).sort();
    var sel = document.getElementById("f-form");
    forms.forEach(function (f) { var o = document.createElement("option"); o.value = f; o.textContent = f; sel.appendChild(o); });
    MA.setLastUpdate(d && d.generated_at, "Ultima actualizare EDGAR");
    render();
  });
  ["f-search", "f-form", "f-score", "f-ticker"].forEach(function (id) {
    document.getElementById(id).addEventListener("input", render);
  });
});
