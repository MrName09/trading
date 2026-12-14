/* Pagina Alerte. */
document.addEventListener("DOMContentLoaded", function () {
  "use strict";
  var MA = window.MA;
  var main = document.getElementById("main");
  var list = document.getElementById("alert-list");
  var items = [];
  var TYPES = { candidate: "candidat nou", spread_negative: "spread negativ", spread_move: "schimbare de spread",
    closing_soon: "închidere apropiată", overdue: "termen depășit", no_price: "preț lipsă", stale_price: "preț vechi",
    price_mismatch: "surse de preț diferite", news: "știre", job_errors: "erori repetate", deal_invalid: "intrare invalidă",
    new_filing: "filing nou", deal_mismatch: "preț/dată diferită", completion_filing: "filing de finalizare",
    risk_high: "risc mare în știri" };

  function render() {
    var sev = document.getElementById("f-sev").value;
    var type = document.getElementById("f-type").value;
    var data = items.filter(function (a) { return (!sev || a.severity === sev) && (!type || a.type === type); });
    if (!data.length) { list.innerHTML = '<li class="muted">Nicio alertă.</li>'; return; }
    list.innerHTML = data.map(function (a) {
      var notified = a.notified && (a.notified.issue || a.notified.ntfy) ?
        ' <span class="badge">notificat' + (a.notified.issue ? " · Issue #" + MA.esc(a.notified.issue) : "") + "</span>" : "";
      return '<li><div class="title"><span class="badge ' + MA.esc(a.severity) + '">' + MA.esc(MA.SEVERITY_LABELS[a.severity] || a.severity) +
        "</span> " + MA.esc(a.title) + (a.demo ? ' <span class="badge demo">DEMO</span>' : "") + notified + "</div>" +
        '<div class="meta-line">' + MA.esc(TYPES[a.type] || a.type) + " · " + MA.fmtDate(a.created_at) + "</div>" +
        (a.message ? "<p>" + MA.esc(a.message) + "</p>" : "") +
        (MA.safeUrl(a.link) ? MA.link(a.link, "Detalii ↗") : "") + "</li>";
    }).join("");
  }

  MA.showModeBanner(main).then(function () { return MA.load("alerts.json"); }).then(function (d) {
    items = (d && d.alerts) || [];
    var types = Array.from(new Set(items.map(function (a) { return a.type; }))).sort();
    var sel = document.getElementById("f-type");
    types.forEach(function (t) { var o = document.createElement("option"); o.value = t; o.textContent = TYPES[t] || t; sel.appendChild(o); });
    MA.setLastUpdate(d && d.generated_at, "Ultima generare a alertelor");
    render();
  });
  ["f-sev", "f-type"].forEach(function (id) { document.getElementById(id).addEventListener("input", render); });
});
