/* Pagina Calendar (F3): reperele tranzacțiilor urmărite, ordonate cronologic. */
document.addEventListener("DOMContentLoaded", function () {
  "use strict";
  var MA = window.MA, C = window.MergerCalc;
  var main = document.getElementById("main");
  var tbody = document.querySelector("#cal-table tbody");
  var items = [];

  function when(d) {
    if (!d) return { key: "none", html: '<span class="badge">fără dată</span>', days: null };
    var days = C ? C.daysUntil(d) : null;
    if (days === null) {
      var t = Date.parse(d + "T00:00:00Z"), now = new Date();
      days = Math.round((t - Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate())) / 86400000);
    }
    if (days < 0) return { key: "past", html: '<span class="badge">trecut</span>', days: days };
    if (days <= 30) return { key: "soon", html: '<span class="badge warning">în ' + days + " zile</span>", days: days };
    return { key: "future", html: '<span class="badge info">peste ' + days + " zile</span>", days: days };
  }

  function render() {
    var deal = document.getElementById("f-deal").value;
    var w = document.getElementById("f-when").value;
    var rows = items.filter(function (i) {
      var k = when(i.date).key;
      if (deal && i.ticker !== deal) return false;
      if (w === "upcoming" && k === "past") return false;
      if (w === "30" && k !== "soon") return false;
      if (w === "past" && k !== "past") return false;
      return true;
    });
    if (!rows.length) { tbody.innerHTML = '<tr><td colspan="7" class="muted">Niciun reper pentru filtrele alese.</td></tr>'; return; }
    tbody.innerHTML = rows.map(function (i) {
      var wk = when(i.date);
      var src = i.source === "manual" ? '<span class="badge info">manual</span>' :
        (MA.safeUrl(i.url) ? MA.link(i.url, (i.form || "filing") + " " + (i.filed_date || "")) : MA.esc(i.form || "filing"));
      return '<tr class="' + (wk.key === "past" ? "cal-past" : wk.key === "soon" ? "cal-soon" : "") + '">' +
        "<td>" + MA.esc(i.date || "–") + "</td><td>" + wk.html + "</td>" +
        '<td><a href="' + MA.esc(MA.detailHref(i.ticker)) + '">' + MA.esc(i.ticker) + "</a></td>" +
        '<td class="wrap">' + MA.esc(i.label) + (i.verify ? ' <span class="badge warning">de verificat</span>' : "") + "</td>" +
        "<td>" + src + "</td><td>" + MA.confBadge(i.confidence) + "</td>" +
        '<td class="wrap">' + (i.snippet ? '<details><summary>fragment</summary><p class="meta-line">' + MA.esc(i.snippet) +
          "</p>" + (i.note ? '<p class="meta-line"><em>' + MA.esc(i.note) + "</em></p>" : "") + "</details>" : "–") + "</td></tr>";
    }).join("");
  }

  MA.showModeBanner(main).then(function () { return MA.load("milestones.json"); }).then(function (d) {
    items = (d && d.items) || [];
    var sel = document.getElementById("f-deal");
    Array.from(new Set(items.map(function (i) { return i.ticker; }))).sort().forEach(function (t) {
      var o = document.createElement("option"); o.value = t; o.textContent = t; sel.appendChild(o);
    });
    MA.setLastUpdate(d && d.generated_at, "Ultima actualizare a calendarului");
    render();
  });
  ["f-deal", "f-when"].forEach(function (id) { document.getElementById(id).addEventListener("input", render); });
});
