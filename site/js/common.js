/* Funcții comune: navigare, temă, încărcarea datelor (reale sau DEMO), formatare, siguranță. */
(function () {
  "use strict";

  var PAGES = [
    ["index.html", "Oportunități"],
    ["calculator.html", "Calculator"],
    ["calendar.html", "Calendar"],
    ["candidati.html", "Candidați noi"],
    ["stiri.html", "Știri"],
    ["alerte.html", "Alerte"],
    ["stare.html", "Starea sistemului"]
  ];
  var STATUS_LABELS = { active: "activă", pending: "în așteptare", closed: "finalizată", terminated: "anulată" };
  var SEVERITY_LABELS = { info: "info", warning: "avertisment", error: "eroare" };
  var RISK_LABELS = { high: "mare", medium: "mediu", low: "mic", positive: "pozitiv" };
  var CONS_LABELS = { cash: "cash", stock: "acțiuni", mixed: "mixt", unknown: "necunoscut" };

  /* Insigne comune pentru funcțiile noi */
  function confBadge(conf) {
    if (!conf) return "";
    var cls = conf === "mare" ? "ok" : conf === "mediu" ? "warning" : conf === "manual" ? "info" : "error";
    return '<span class="badge ' + cls + '" title="Nivel de încredere al extragerii automate">încredere ' + esc(conf) + "</span>";
  }
  function riskBadge(tag) {
    var sev = tag.severity || "low";
    var cls = sev === "high" ? "error" : sev === "medium" ? "warning" : sev === "positive" ? "ok" : "info";
    return '<span class="badge ' + cls + '" title="' + esc((tag.keyword ? "Cuvânt-cheie: " + tag.keyword + " · " : "") +
      "severitate " + (RISK_LABELS[sev] || sev)) + '">' + esc(tag.label || tag.category) + "</span>";
  }
  function detailHref(ticker) { return "tranzactie.html#" + encodeURIComponent(String(ticker || "")); }

  /* ---------- stocare locală tolerantă la erori (mod privat, iframe etc.) ---------- */
  function storeGet(key, fallback) {
    try { var v = window.localStorage.getItem(key); return v === null ? fallback : v; } catch (e) { return fallback; }
  }
  function storeSet(key, value) {
    try { window.localStorage.setItem(key, value); } catch (e) { /* ignorăm */ }
  }

  /* ---------- siguranță: tot ce vine din date (EDGAR, RSS) e tratat ca text ---------- */
  function esc(s) {
    return String(s === null || s === undefined ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  function safeUrl(u) {
    if (typeof u !== "string") return null;
    return /^https?:\/\//i.test(u.trim()) ? u.trim() : null;
  }
  function link(u, text) {
    var s = safeUrl(u);
    return s ? '<a href="' + esc(s) + '" target="_blank" rel="noopener noreferrer">' + esc(text) + "</a>" : esc(text);
  }

  /* ---------- formatare (ro-RO) ---------- */
  var nf2 = new Intl.NumberFormat("ro-RO", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  var nf4 = new Intl.NumberFormat("ro-RO", { minimumFractionDigits: 2, maximumFractionDigits: 4 });
  function pct(x, digits) {
    if (x === null || x === undefined || !isFinite(x)) return "–";
    return (x * 100).toLocaleString("ro-RO", { minimumFractionDigits: digits === undefined ? 2 : digits,
      maximumFractionDigits: digits === undefined ? 2 : digits }) + "%";
  }
  function usd(x) { return x === null || x === undefined || !isFinite(x) ? "–" : "$" + nf4.format(x); }
  function num(x) { return x === null || x === undefined || !isFinite(x) ? "–" : nf2.format(x); }
  function signClass(x) { return x > 0 ? "pos" : x < 0 ? "neg" : ""; }
  function fmtDate(iso) {
    if (!iso) return "–";
    var d = new Date(iso);
    if (isNaN(d)) return esc(iso);
    return d.toLocaleString("ro-RO", { dateStyle: "medium", timeStyle: "short" });
  }
  function ago(iso) {
    if (!iso) return "necunoscut";
    var t = Date.parse(iso);
    if (isNaN(t)) return "necunoscut";
    var s = Math.round((Date.now() - t) / 1000);
    if (s < 0) s = 0;
    if (s < 90) return "acum " + s + " s";
    var m = Math.round(s / 60);
    if (m < 90) return "acum " + m + " min";
    var h = Math.round(m / 60);
    if (h < 48) return "acum " + h + " h";
    return "acum " + Math.round(h / 24) + " zile";
  }
  function ageHours(iso) { var t = Date.parse(iso || ""); return isNaN(t) ? null : (Date.now() - t) / 3600000; }

  /* ---------- temă ---------- */
  function applyTheme(t) { document.documentElement.setAttribute("data-theme", t); }
  function currentTheme() {
    var saved = storeGet("ma-theme", null);
    if (saved === "light" || saved === "dark") return saved;
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  /* ---------- repo GitHub (pentru linkuri de editare) ---------- */
  function repoSlug() {
    var cfg = window.MA_CONFIG || {};
    if (cfg.repo) return cfg.repo;
    var host = location.hostname;
    if (/\.github\.io$/.test(host)) {
      var owner = host.split(".")[0];
      var first = location.pathname.split("/").filter(Boolean)[0];
      if (first && !/\.html$/.test(first)) return owner + "/" + first;
    }
    return "";
  }
  function editUrl(path) {
    var slug = repoSlug();
    var branch = (window.MA_CONFIG || {}).branch || "main";
    return slug ? "https://github.com/" + slug + "/edit/" + branch + "/" + path : null;
  }

  /* ---------- date: reale sau DEMO ---------- */
  var state = { mode: null, base: null };

  function fetchJson(url) {
    return fetch(url, { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }

  function detectMode() {
    if (state.mode) return Promise.resolve(state);
    var q = new URLSearchParams(location.search);
    if (q.get("demo") === "1") { state.mode = "demo"; state.base = "demo/"; return Promise.resolve(state); }
    var bases = ["data/", "../data/"];
    function tryBase(i) {
      if (i >= bases.length) { state.mode = "demo"; state.base = "demo/"; state.reason = "missing"; return state; }
      return fetchJson(bases[i] + "job_runs.json").then(function (d) {
        var hasRuns = d && Array.isArray(d.runs) && d.runs.length > 0;
        if (!hasRuns && q.get("demo") !== "0") { state.mode = "demo"; state.base = "demo/"; state.realBase = bases[i]; state.reason = "empty"; return state; }
        state.mode = "real"; state.base = bases[i]; return state;
      }).catch(function () { return tryBase(i + 1); });
    }
    return tryBase(0);
  }

  /* În modul DEMO, datele fictive au ore fixe; le mutăm relativ la „acum”, ca exemplul să pară proaspăt. */
  var TS_KEY = /(_at|^published|^quote_time)$/;
  function shiftTimes(obj, deltaMs) {
    if (Array.isArray(obj)) { obj.forEach(function (x) { shiftTimes(x, deltaMs); }); return obj; }
    if (obj && typeof obj === "object") {
      Object.keys(obj).forEach(function (k) {
        var v = obj[k];
        if (typeof v === "string" && TS_KEY.test(k) && /^\d{4}-\d{2}-\d{2}T/.test(v)) {
          var t = Date.parse(v);
          if (!isNaN(t)) obj[k] = new Date(t + deltaMs).toISOString().replace(/\.\d{3}Z$/, "Z");
        } else if (v && typeof v === "object") {
          shiftTimes(v, deltaMs);
        }
      });
    }
    return obj;
  }

  function load(name) {
    return detectMode().then(function (s) {
      return fetchJson(s.base + name).then(function (d) {
        if (s.mode === "demo" && d && d.generated_at) shiftTimes(d, Date.now() - Date.parse(d.generated_at));
        return d;
      }).catch(function () { return null; });
    });
  }

  /* Îmbină deals.json (automat) cu deals_manual.json (manual are prioritate la același id/ticker). */
  function mergeDeals(auto, manual) {
    var map = {}, order = [];
    function add(list, source) {
      ((list && list.deals) || []).forEach(function (d) {
        if (!d || !d.target_ticker) return;
        var key = String(d.id || d.target_ticker).toUpperCase();
        var copy = Object.assign({}, d, { source: d.source || source });
        // Doar în datele DEMO: data de închidere relativă la azi, ca exemplul să nu „expire”
        if (typeof d.demo_close_in_days === "number") {
          copy.expected_close_date = new Date(Date.now() + d.demo_close_in_days * 86400000).toISOString().slice(0, 10);
        }
        if (!(key in map)) order.push(key);
        map[key] = copy;
      });
    }
    add(auto, "auto");
    add(manual, "manual");
    return order.map(function (k) { return map[k]; });
  }

  /* ---------- schelet pagină ---------- */
  function renderChrome() {
    applyTheme(currentTheme());
    var here = location.pathname.split("/").pop() || "index.html";
    var nav = PAGES.map(function (p) {
      return '<a href="' + p[0] + '"' + (p[0] === here ? ' aria-current="page"' : "") + ">" + p[1] + "</a>";
    }).join("");
    var header = document.createElement("header");
    header.className = "topbar";
    header.innerHTML = '<div class="topbar-inner"><a class="brand" href="index.html">Merger Arb <small>· SUA</small></a>' +
      '<nav class="main" aria-label="Navigare principală">' + nav + "</nav>" +
      '<button class="icon-btn" id="theme-toggle" type="button" aria-label="Schimbă tema">◐ Temă</button></div>';
    document.body.insertBefore(header, document.body.firstChild);
    document.getElementById("theme-toggle").addEventListener("click", function () {
      var next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      applyTheme(next); storeSet("ma-theme", next);
    });
    var footer = document.createElement("footer");
    footer.className = "site";
    footer.innerHTML = '<div class="disclaimer"><strong>Avertisment:</strong> informațiile de pe acest site sunt ' +
      "generate automat, pot conține erori sau întârzieri și <strong>nu reprezintă sfat de investiții</strong>. " +
      "Verifică întotdeauna documentele originale (SEC EDGAR) înainte de orice decizie.</div>" +
      '<div id="last-update" class="meta-line"></div>';
    document.body.appendChild(footer);
  }

  function showModeBanner(container) {
    return detectMode().then(function (s) {
      if (s.mode !== "demo") return s;
      var div = document.createElement("div");
      div.className = "banner demo";
      div.setAttribute("role", "status");
      var why = s.reason === "empty" ? "Nu există încă rulări reale ale joburilor." :
        s.reason === "missing" ? "Fișierele de date reale nu au fost găsite." : "Ai cerut modul demo (?demo=1).";
      div.innerHTML = "DATE DEMO – fictive, doar pentru prezentare. " + esc(why) +
        ' <a href="?demo=0">Afișează datele reale</a>';
      container.insertBefore(div, container.firstChild);
      return s;
    });
  }

  function setLastUpdate(iso, label) {
    var el = document.getElementById("last-update");
    if (el) el.textContent = (label || "Ultima actualizare a datelor") + ": " + (iso ? fmtDate(iso) + " (" + ago(iso) + ")" : "necunoscută");
  }

  /* ---------- tabel sortabil ---------- */
  function makeSortable(table, getRows, render) {
    var state = { key: null, dir: 1 };
    table.querySelectorAll("th[data-key]").forEach(function (th) {
      th.classList.add("sortable");
      th.setAttribute("tabindex", "0");
      function go() {
        var key = th.getAttribute("data-key");
        state.dir = state.key === key ? -state.dir : (th.classList.contains("num") ? -1 : 1);
        state.key = key;
        table.querySelectorAll("th").forEach(function (o) { o.removeAttribute("aria-sort"); });
        th.setAttribute("aria-sort", state.dir === 1 ? "ascending" : "descending");
        var rows = getRows().slice().sort(function (a, b) {
          var x = a[key], y = b[key];
          if (x === null || x === undefined) return 1;
          if (y === null || y === undefined) return -1;
          if (typeof x === "string") return x.localeCompare(y, "ro") * state.dir;
          return (x - y) * state.dir;
        });
        render(rows);
      }
      th.addEventListener("click", go);
      th.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
    });
  }

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) return navigator.clipboard.writeText(text);
    var ta = document.createElement("textarea");
    ta.value = text; document.body.appendChild(ta); ta.select();
    try { document.execCommand("copy"); } finally { document.body.removeChild(ta); }
    return Promise.resolve();
  }

  window.MA = {
    esc: esc, safeUrl: safeUrl, link: link, pct: pct, usd: usd, num: num, signClass: signClass,
    fmtDate: fmtDate, ago: ago, ageHours: ageHours, load: load, detectMode: detectMode,
    mergeDeals: mergeDeals, renderChrome: renderChrome, showModeBanner: showModeBanner,
    setLastUpdate: setLastUpdate, makeSortable: makeSortable, copyText: copyText,
    storeGet: storeGet, storeSet: storeSet, editUrl: editUrl, repoSlug: repoSlug,
    STATUS_LABELS: STATUS_LABELS, SEVERITY_LABELS: SEVERITY_LABELS, RISK_LABELS: RISK_LABELS,
    CONS_LABELS: CONS_LABELS, confBadge: confBadge, riskBadge: riskBadge, detailHref: detailHref
  };

  document.addEventListener("DOMContentLoaded", renderChrome);
})();
