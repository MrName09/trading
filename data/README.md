# Fișierele de date (`data/`)

Toate fișierele sunt generate de joburile din GitHub Actions și comise automat (mesaj cu `[skip ci]`),
**cu o singură excepție: `deals_manual.json`, pe care îl editezi tu.** Fișierele JSON generate au
întotdeauna `schema_version` (acum `1`) și `generated_at` (ora UTC, format ISO 8601, ex. `2026-12-11T21:05:00Z`).

Datele DEMO pentru site sunt separate, în `site/demo/`, și nu se amestecă niciodată cu acestea.

| Fișier | Scris de | Conținut |
|---|---|---|
| `candidates.json` | jobul EDGAR | candidați automați (filtru euristic), de verificat manual |
| `deals.json` | rezervat (etapa următoare) | tranzacții confirmate automat; acum gol |
| `deals_manual.json` | **proprietarul** | ofertele introduse manual |
| `prices_latest.json` | jobul de prețuri | ultimul preț pe ticker, cu sursă și verificare încrucișată |
| `prices/<TICKER>.csv` | jobul de prețuri | istoricul prețurilor |
| `news.json` | jobul de știri | știri din ultimele 30 de zile |
| `alerts.json` | jobul de alerte | alerte (ultimele 30 de zile, max. 500) + stare internă |
| `job_runs.json` | toate joburile | ultimele 500 de rulări |
| `edgar_state.json` | jobul EDGAR | stare internă pentru idempotență (nu se publică pe site) |
| `deal_drafts.json` | jobul `drafts` (F1) | draft-uri de ofertă extrase automat, „de verificat” |
| `deal_filings_state.json` | jobul `deal_filings` (F2) | filing-urile tranzacțiilor urmărite, CIK, coada de re-extragere |
| `downside_auto.json` | jobul `downside` (F4) | downside estimat automat din istoricul de prețuri |
| `milestones.json` | jobul `calendar` (F3) | reperele (adunări, HSR, outside date, tender, închidere) |
| `deal_news.json` | jobul `deal_news` (F6, F7) | știrile potrivite pe fiecare tranzacție + rezumatul riscurilor |
| `cache/` | joburile EDGAR | fișierul SEC CIK→ticker și documentele descărcate (`cache/docs/`); ignorat de git |

Fișierele noi (`deal_*.json`, `downside_auto.json`, `milestones.json`) **se creează automat** la prima rulare
după actualizare (pasul „Inițializează fișierele de date lipsă”). Nu trebuie create sau editate manual.

---

## `deals_manual.json` (editat de tine)

```json
{
  "schema_version": 1,
  "deals": [
    {
      "id": "ABCD-2026-12",
      "target_ticker": "ABCD",
      "target_name": "Exemplu Țintă Inc.",
      "acquirer_name": "Exemplu Cumpărător Corp.",
      "acquirer_ticker": null,
      "offer_price_cash": 27.00,
      "expected_dividends": 0,
      "downside_price": 18.50,
      "announced_date": "2026-12-10",
      "expected_close_date": "2027-04-30",
      "status": "active",
      "filing_url": "https://www.sec.gov/Archives/edgar/data/.../...-index.htm",
      "notes": "orice observație"
    }
  ]
}
```

| Câmp | Obligatoriu | Descriere |
|---|---|---|
| `id` | recomandat | identificator unic (ex. `TICKER-AAAA-LL`); dacă lipsește se folosește tickerul |
| `target_ticker` | **da** | tickerul companiei cumpărate (majuscule, max. 10 caractere) |
| `target_name`, `acquirer_name`, `acquirer_ticker` | nu | nume afișate în site |
| `offer_price_cash` | **da** | prețul ofertei în numerar, în $ pe acțiune (> 0) |
| `expected_dividends` | nu | dividende așteptate până la închidere, $ pe acțiune (implicit 0) |
| `downside_price` | nu | prețul estimat dacă tranzacția eșuează (pentru probabilitate și risc) |
| `announced_date` | nu | `AAAA-LL-ZZ` |
| `expected_close_date` | **da, pentru calcul** | `AAAA-LL-ZZ`; fără ea nu se pot calcula zilele și randamentul |
| `status` | nu | `active` (implicit), `pending`, `closed` sau `terminated`; prețurile se descarcă doar pentru `active`/`pending` |
| `filing_url`, `notes` | nu | link către filing și note |
| `unaffected_date` | nu (nou) | `AAAA-LL-ZZ` – **ultima zi de tranzacționare neafectată** (ex. înainte de o propunere inițială). Dacă există, downside-ul automat (F4) folosește închiderea din acea zi; altfel, ultima zi de tranzacționare dinaintea `announced_date` |
| `milestones` | nu (nou) | listă de repere manuale pentru calendar (F3): `[{"date": "2027-01-13", "type": "shareholder_meeting", "label": "...", "notes": "...", "url": "..."}]`. `type` ∈ `shareholder_meeting`, `hsr_expiry`, `second_request`, `outside_date`, `tender_expiry`, `expected_close`, `regulatory`, `other` |
| `aliases` | nu (nou) | alte nume ale țintei pentru potrivirea știrilor (F6), ex. `["Priority Tech"]` |

Câmpurile noi sunt opționale: intrările existente rămân valide fără ele (`schema_version` rămâne 1).
Exemplu PRTH cu reper neafectat la propunerea inițială: `"unaffected_date": "2025-11-07"` → downside automat 4,87 $
(fără el: închiderea din 2026-09-18, ultima zi dinaintea anunțului din 2026-09-21).

Intrările invalide (ex. preț ≤ 0, status necunoscut) sunt ignorate și apar ca alertă „intrare invalidă”.
Regula de îmbinare cu `deals.json`: la același `id` (sau, fără id, la același ticker) **câștigă intrarea manuală**.

## `deals.json`

Aceeași schemă ca `deals_manual.json`, plus `"source": "auto"`. Rezervat pentru extragerea automată a
ofertelor (etapa următoare). Momentan este gol.

## `candidates.json`

```json
{ "schema_version": 1, "generated_at": "…", "candidates": [ {
  "accession": "0003333333-26-000030",
  "form": "8-K",
  "filed_date": "2026-12-10",
  "company_name": "TARGETCO INC",          // compania țintă (SUBJECT COMPANY dacă există, altfel depunătorul)
  "cik": 3333333, "ticker": "TGCO", "all_tickers": ["TGCO"],
  "filer_name": "…", "filer_cik": 0, "filer_ticker": null,
  "items": ["1.01", "9.01"],               // doar pentru 8-K
  "score": 10, "matched_keywords": ["per share in cash", "…"],
  "snippet": "primele max. 2000 de caractere de text",
  "context": "~300 de caractere în jurul celui mai relevant cuvânt-cheie",
  "url_index": "https://www.sec.gov/Archives/…-index.htm",
  "url_txt": "https://www.sec.gov/Archives/….txt",
  "source": "current-feed | daily-index",
  "found_at": "2026-12-10T20:37:12Z",
  "status": "new"
} ] }
```
Se păstrează 120 de zile. Nu se salvează documentele întregi.

## `prices_latest.json`

```json
{ "schema_version": 1, "generated_at": "…", "prices": {
  "TGCO": { "ticker": "TGCO", "price": 26.10, "source": "alpaca | finnhub | stooq",
            "quote_time": "ora cotației raportată de sursă (dacă există)",
            "fetched_at": "2026-12-11T20:37:40Z",
            "cross_check": { "source": "stooq", "price": 26.12, "diff_pct": 0.077, "ok": true } }
} }
```
`cross_check` este `null` când există o singură sursă. `ok: false` = diferență peste pragul de 1%.

## `prices/<TICKER>.csv`

Coloane: `fetched_at,quote_time,price,source`. Un rând nou doar când cotația (ora + sursa) e nouă,
deci rulările repetate cu piața închisă nu dublează rânduri.

## `news.json`

```json
{ "schema_version": 1, "generated_at": "…", "feeds": { "prnewswire-ma": "ok (20)", "finnhub": "eroare" },
  "items": [ { "id": "…", "title": "…", "url": "https://…", "published": "…", "fetched_at": "…",
               "summary": "max. 600 de caractere", "source": "prnewswire-ma",
               "ma": true, "ma_keywords": ["merger"], "tickers": ["ABCD"] } ] }
```
Deduplicat după URL normalizat (fără parametri `utm_*`), păstrat 30 de zile, max. 3000 de elemente.

## `alerts.json`

```json
{ "schema_version": 1, "generated_at": "…",
  "state": { "spreads": { "ABCD-2026-12": 3.42 } },
  "alerts": [ { "id": "…", "key": "spread_negative:ABCD-2026-12:2026-12-11", "type": "spread_negative",
                "severity": "info | warning | error", "title": "…", "message": "…", "ticker": "ABCD",
                "link": null, "created_at": "…", "notify": ["ntfy"], "notified": { "issue": 12, "ntfy": true } } ] }
```
Tipuri: `candidate`, `spread_negative`, `spread_move`, `closing_soon`, `overdue`, `no_price`, `stale_price`,
`price_mismatch`, `news`, `job_errors`, `deal_invalid`. O alertă cu aceeași `key` nu se repetă.

## `job_runs.json`

```json
{ "schema_version": 1, "generated_at": "…", "runs": [ {
  "job": "edgar | prices | news | alerts", "started_at": "…", "finished_at": "…", "duration_s": 12.3,
  "status": "ok | warning | error", "message": "…", "stats": { }, "warnings": ["…"], "errors": ["…"] } ] }
```
Se păstrează ultimele 500 de rulări. Aici apar și avertismentele de preț (diferențe > 1% între surse).

## Câmpul nou `risk_tags` în `news.json` (F7)

Fiecare știre primește `"risk_tags": [{"category": "antitrust", "label": "Antitrust / reglementare",
"severity": "high", "keyword": "second request"}]` – o etichetă pe categorie. Categoriile, cuvintele-cheie și
severitățile (`low`, `medium`, `high`, `positive`) se editează în `config/settings.yaml` → `risk_tags`.

## `deal_drafts.json` (F1)

```json
{ "schema_version": 1, "generated_at": "…", "extractor_version": 1,
  "processed": { "0001213900-26-128438": { "status": "ok", "at": "…" } },
  "drafts": [ {
    "accession": "0001213900-26-128438", "form": "DEFM14A", "filed_date": "2026-12-10",
    "url_index": "https://www.sec.gov/…-index.htm", "origin": "candidate | tracked_deal",
    "deal_id": "PRTH-2026-09", "is_amendment": false, "truncated": false, "status": "de verificat",
    "offer_price_cash":   { "value": 8.05, "snippet": "…$8.05 in cash for each share…", "confidence": "mare",
                            "verify": true, "url": "…", "note": null },
    "consideration_type": { "value": "cash | stock | mixed | unknown", … },
    "target_name": {…}, "target_ticker": {…}, "acquirer_name": {…}, "financing": {…},
    "announced_date": {…}, "closing_period": { "value": "first half of 2027", … },
    "proposed_close_date": { "value": "2027-06-30", … },
    "milestones": [ { "type": "shareholder_meeting", "date": "2027-01-13", "label": "…", "snippet": "…",
                      "confidence": "mare", "verify": true, "url": "…" } ],
    "flags": ["range", "up_to", "cvr", "election", "multiple_classes", "foreign_currency"],
    "verify_list": ["Verifică toate valorile…", "…"],
    "proposal_block": { …exact schema din deals_manual.json, status "pending"… } ,
    "excluded_reason": null,
    "comparison": { "status": "ok | mismatch", "differences": ["price"],
                    "price": { "manual": 8.05, "extracted": 8.05, "match": true },
                    "close_date": { "manual": "2027-06-30", "extracted": "2027-06-30", "match": true } }
} ] }
```
Fiecare câmp extras are valoare, fragmentul exact din document (≤ 200 de caractere), link, încredere
(`mare`/`mediu`/`mic`) și `verify: true`. Valorile nesigure rămân `null`. `proposal_block` există doar pentru
contraprestație 100% cash. `comparison` apare doar pentru draft-urile legate de o tranzacție urmărită.

## `deal_filings_state.json` (F2)

```json
{ "schema_version": 1, "generated_at": "…",
  "deals": { "PRTH-2026-09": {
     "ticker": "PRTH", "cik": 1653558, "cik_source": "company_tickers.json", "baseline_at": "…", "checked_at": "…",
     "filings": [ { "accession": "…", "form": "DEFM14A/A", "filed_date": "…", "items": [], "url_index": "…",
                    "is_new": true, "is_amendment": true, "completion": false, "extract": true, "first_seen_at": "…" } ],
     "latest_new": { …ultimul filing nou din ultimele 7 zile sau null… },
     "completion": { "accession": "…", "form": "15-12B", "filed_date": "…", "url_index": "…" } | null,
     "seen": ["…"] } },
  "extract_queue": [ { "accession": "…", "form": "…", "url_txt": "…", "deal_id": "…" } ] }
```
La prima verificare a unei tranzacții, filing-urile existente sunt doar memorate (fără „nou” și fără alerte).

## `downside_auto.json` (F4)

```json
{ "schema_version": 1, "generated_at": "…", "deals": { "PRTH-2026-09": {
   "ticker": "PRTH", "status": "ok | missing", "close": 5.83, "trading_day": "2026-09-18",
   "source": "alpaca-sip | alpaca-iex", "used": "unaffected_date | announced_date",
   "label": "estimat automat din închiderea din 2026-09-18", "manual_downside": 5.83, "warning": null,
   "candidates": [ { "reference": "announced_date", "reference_date": "2026-09-21", "trading_day": "2026-09-18",
                     "close": 5.83, "source": "alpaca-sip", "checked_on": "…" } ] } } }
```
Valoarea manuală `downside_price` are prioritate în calcule. Lipsa datelor → `close: null` + avertisment.

## `milestones.json` (F3)

```json
{ "schema_version": 1, "generated_at": "…", "items": [
  { "deal_id": "PRTH-2026-09", "ticker": "PRTH", "type": "shareholder_meeting", "label": "Adunarea acționarilor",
    "date": "2027-01-13", "source": "filing | manual", "confidence": "mare | mediu | mic | manual",
    "verify": true, "snippet": "…", "url": "…", "accession": "…", "form": "DEFM14A", "filed_date": "…" } ] }
```

## `deal_news.json` (F6, F7)

```json
{ "schema_version": 1, "generated_at": "…", "finnhub_last": { "PRTH": "…" },
  "deals": { "PRTH-2026-09": { "ticker": "PRTH", "target_name": "…", "aliases": ["priority technology"],
    "items": [ { "id": "…", "title": "…", "source": "…", "published": "…", "url": "…",
                 "summary": "max. 300 de caractere", "match_score": 5, "match_reasons": ["ticker de bursă"],
                 "risk_tags": [ … ] } ],
    "risk_summary": { "highest": "high | medium | low | null",
                      "categories": { "antitrust": { "label": "…", "severity": "high", "count": 1,
                                                     "last_published": "…", "last_title": "…", "last_url": "…" } } } } } }
```
Se păstrează doar titlu, sursă, dată, link și rezumatul scurt din feed (fără texte integrale), 60 de zile.

## Tipuri noi de alerte în `alerts.json`

`new_filing` (filing nou; amendamentele au severitate `warning`), `deal_mismatch` (prețul/data extrase diferă
de `deals_manual.json`, severitate `error`), `completion_filing`, `overdue` (acum `error` când lipsește un filing
de finalizare), `risk_high` (etichetă nouă de risc mare în știri, o dată pe tranzacție și categorie).

## `edgar_state.json` (intern)

`seen` (filing-uri deja procesate, 45 de zile), `indexes_done` (indexuri zilnice citite complet),
`pending` (filing-uri care au dat eroare și se reîncearcă, max. 5 încercări). Nu îl edita.
