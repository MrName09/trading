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
| `cache/` | jobul EDGAR | fișierul SEC CIK→ticker; ignorat de git |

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

## `edgar_state.json` (intern)

`seen` (filing-uri deja procesate, 45 de zile), `indexes_done` (indexuri zilnice citite complet),
`pending` (filing-uri care au dat eroare și se reîncearcă, max. 5 încercări). Nu îl edita.
