/* Pagina Știri. */
document.addEventListener("DOMContentLoaded", function () {
  "use strict";
  var MA = window.MA;
  var main = document.getElementById("main");
  var list = document.getElementById("news-list");
  var items = [];

  function render() {
    var q = document.getElementById("f-search").value.trim().toLowerCase();
    var src = document.getElementById("f-source").value;
    var ma = document.getElementById("f-ma").value;
    var rk = document.getElementById("f-risk").value;
    var data = items.filter(function (n) {
      if (ma && !n.ma) return false;
      if (src && n.source !== src) return false;
      var tags = n.risk_tags || [];
      if (rk === "any" && !tags.some(function (t) { return t.severity !== "positive"; })) return false;
      if (rk && rk !== "any" && !tags.some(function (t) { return t.category === rk; })) return false;
      if (q && (n.title + " " + (n.tickers || []).join(" ")).toLowerCase().indexOf(q) === -1) return false;
      return true;
    }).slice(0, 300);
    document.getElementById("news-meta").textContent = data.length + " din " + items.length + " știri afișate (maximum 300).";
    if (!data.length) { list.innerHTML = '<li class="muted">Nicio știre pentru filtrele alese.</li>'; return; }
    list.innerHTML = data.map(function (n) {
      var chips = (n.tickers || []).map(function (t) { return '<span class="badge info">' + MA.esc(t) + "</span>"; }).join("") +
        (n.ma ? '<span class="badge ok">M&amp;A</span>' : "") + (n.risk_tags || []).map(MA.riskBadge).join("") +
        (n.demo ? '<span class="badge demo">DEMO</span>' : "");
      return '<li><div class="title">' + MA.link(n.url, n.title || n.url) + "</div>" +
        '<div class="meta-line">' + MA.esc(n.source) + " · " + MA.fmtDate(n.published || n.fetched_at) + "</div>" +
        (n.summary ? "<p>" + MA.esc(n.summary.slice(0, 300)) + (n.summary.length > 300 ? "…" : "") + "</p>" : "") +
        '<div class="chips">' + chips + "</div></li>";
    }).join("");
  }

  MA.showModeBanner(main).then(function () { return MA.load("news.json"); }).then(function (d) {
    items = (d && d.items) || [];
    var sources = Array.from(new Set(items.map(function (n) { return n.source; }))).sort();
    var sel = document.getElementById("f-source");
    sources.forEach(function (s) { var o = document.createElement("option"); o.value = s; o.textContent = s; sel.appendChild(o); });
    var cats = {};
    items.forEach(function (n) { (n.risk_tags || []).forEach(function (t) { cats[t.category] = t.label; }); });
    var rsel = document.getElementById("f-risk");
    Object.keys(cats).sort().forEach(function (c) { var o = document.createElement("option"); o.value = c; o.textContent = cats[c]; rsel.appendChild(o); });
    MA.setLastUpdate(d && d.generated_at, "Ultima actualizare a știrilor");
    render();
  });
  ["f-search", "f-source", "f-ma", "f-risk"].forEach(function (id) { document.getElementById(id).addEventListener("input", render); });
});
