/* Pagina Starea sistemului. */
document.addEventListener("DOMContentLoaded", function () {
  "use strict";
  var MA = window.MA;
  var main = document.getElementById("main");
  var JOBS = { edgar: "EDGAR", deal_filings: "Filing-uri tranzacții (F2)", drafts: "Extragere oferte (F1)",
    prices: "Prețuri", downside: "Downside automat (F4)", news: "Știri", deal_news: "Știri pe tranzacție (F6)",
    calendar: "Calendar (F3)", alerts: "Alerte" };
  var FILES = [
    ["candidates.json", "candidates"], ["deals.json", "deals"], ["deals_manual.json", "deals"],
    ["prices_latest.json", "prices"], ["news.json", "items"], ["alerts.json", "alerts"], ["job_runs.json", "runs"],
    ["deal_drafts.json", "drafts"], ["deal_filings_state.json", "deals"], ["downside_auto.json", "deals"],
    ["milestones.json", "items"], ["deal_news.json", "deals"]
  ];
  var STATUS = { ok: "ok", warning: "avertisment", error: "eroare" };

  function count(d, key) {
    if (!d || !d[key]) return null;
    return Array.isArray(d[key]) ? d[key].length : Object.keys(d[key]).length;
  }

  MA.showModeBanner(main).then(function () {
    return Promise.all(FILES.map(function (f) { return MA.load(f[0]); }));
  }).then(function (all) {
    var byName = {};
    FILES.forEach(function (f, i) { byName[f[0]] = all[i]; });
    var runs = (byName["job_runs.json"] && byName["job_runs.json"].runs) || [];

    // Carduri per job
    document.getElementById("jobs").innerHTML = Object.keys(JOBS).map(function (job) {
      var mine = runs.filter(function (r) { return r.job === job; });
      var last = mine[mine.length - 1];
      var streak = 0;
      for (var i = mine.length - 1; i >= 0 && mine[i].status === "error"; i--) streak++;
      if (!last) return '<div class="card"><strong>' + JOBS[job] + '</strong><p class="muted">Nicio rulare încă.</p></div>';
      var stale = MA.ageHours(last.finished_at);
      return '<div class="card"><strong>' + JOBS[job] + '</strong> <span class="badge ' + MA.esc(last.status) + '">' +
        MA.esc(STATUS[last.status] || last.status) + "</span>" +
        '<div class="meta-line">Ultima rulare: ' + MA.fmtDate(last.finished_at) + " (" + MA.esc(MA.ago(last.finished_at)) + ")</div>" +
        '<div class="meta-line">Durată: ' + MA.esc(last.duration_s) + " s</div>" +
        "<p>" + MA.esc(last.message) + "</p>" +
        (streak ? '<p class="neg">Eșecuri consecutive: ' + streak + "</p>" : "") +
        (stale !== null && stale > 26 ? '<p class="neg">Atenție: datele au peste 26 de ore.</p>' : "") +
        ((last.errors || []).length ? '<details><summary>Erori</summary><pre class="snippet">' + MA.esc(last.errors.join("\n")) + "</pre></details>" : "") +
        ((last.warnings || []).length ? '<details><summary>Avertismente (' + last.warnings.length + ')</summary><pre class="snippet">' + MA.esc(last.warnings.join("\n")) + "</pre></details>" : "") +
        "</div>";
    }).join("");

    // Vechimea fișierelor
    document.querySelector("#freshness tbody").innerHTML = FILES.map(function (f) {
      var d = byName[f[0]];
      var gen = d && d.generated_at;
      var h = MA.ageHours(gen);
      return "<tr><td>" + MA.esc(f[0]) + "</td><td>" + (gen ? MA.fmtDate(gen) : '<span class="muted">–</span>') + "</td>" +
        '<td class="' + (h !== null && h > 26 ? "neg" : "") + '">' + (gen ? MA.esc(MA.ago(gen)) : (d ? "fără dată (editat manual)" : '<span class="neg">lipsește</span>')) + "</td>" +
        '<td class="num">' + (count(d, f[1]) === null ? "–" : count(d, f[1])) + "</td></tr>";
    }).join("");

    // Avertismente de preț
    var prices = (byName["prices_latest.json"] && byName["prices_latest.json"].prices) || {};
    var warns = Object.keys(prices).filter(function (t) { return prices[t].cross_check && prices[t].cross_check.ok === false; });
    var lastPriceRun = runs.filter(function (r) { return r.job === "prices"; }).pop();
    var html = warns.length ? '<ul class="list">' + warns.map(function (t) {
      var p = prices[t], c = p.cross_check;
      return "<li><strong>" + MA.esc(t) + "</strong>: " + MA.esc(p.source) + " " + MA.usd(p.price) + " vs " + MA.esc(c.source) + " " +
        MA.usd(c.price) + ' – diferență <span class="neg">' + MA.num(c.diff_pct) + "%</span></li>";
    }).join("") + "</ul>" : '<p class="muted">Nicio diferență peste prag între surse.</p>';
    if (lastPriceRun && (lastPriceRun.warnings || []).length) {
      html += '<details><summary>Avertismentele ultimei rulări de prețuri</summary><pre class="snippet">' +
        MA.esc(lastPriceRun.warnings.join("\n")) + "</pre></details>";
    }
    document.getElementById("price-warnings").innerHTML = html;

    // Feed-uri
    var feeds = (byName["news.json"] && byName["news.json"].feeds) || {};
    var keys = Object.keys(feeds);
    document.getElementById("feeds").innerHTML = keys.length ? '<div class="chips">' + keys.map(function (k) {
      return '<span class="badge ' + (feeds[k] === "eroare" ? "error" : "ok") + '">' + MA.esc(k) + ": " + MA.esc(feeds[k]) + "</span>";
    }).join("") + "</div>" : '<p class="muted">Jobul de știri nu a rulat încă.</p>';

    // Ultimele rulări
    document.querySelector("#runs tbody").innerHTML = runs.slice(-40).reverse().map(function (r) {
      return "<tr><td>" + MA.esc(JOBS[r.job] || r.job) + "</td><td>" + MA.fmtDate(r.started_at) + '</td><td class="num">' +
        MA.esc(r.duration_s) + ' s</td><td><span class="badge ' + MA.esc(r.status) + '">' + MA.esc(STATUS[r.status] || r.status) +
        '</span></td><td class="wrap">' + MA.esc(r.message) + "</td></tr>";
    }).join("") || '<tr><td colspan="5" class="muted">Nicio rulare.</td></tr>';

    var last = runs[runs.length - 1];
    MA.setLastUpdate(last && last.finished_at, "Ultima rulare a unui job");
  });
});
