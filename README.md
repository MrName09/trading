# Merger Arb – urmărirea arbitrajului de fuziuni (NYSE/NASDAQ), 100% gratuit

Sistemul urmărește anunțurile de achiziții **cash** ale companiilor listate în SUA, calculează
spread-ul și randamentul anualizat și le afișează într-un site static, în română.

Totul rulează gratuit în GitHub: joburile de colectare în **GitHub Actions**, datele ca fișiere
JSON/CSV în `data/`, iar site-ul pe **GitHub Pages** (repository public) sau **Cloudflare Pages**
(repository privat). Fără servere, fără baze de date, fără broker, fără tranzacții.

> **Nu este sfat de investiții.** Datele sunt colectate automat, pot fi greșite sau întârziate.
> Verifică întotdeauna documentele originale din SEC EDGAR.

Pentru pașii de instalare, în ordine, vezi **[PASI_PENTRU_MINE.md](PASI_PENTRU_MINE.md)**.

---

## Ce face (etapa 1 – fundația)

| Componentă | Ce face | Unde |
|---|---|---|
| Calculator | spread brut, randament anualizat simplu și compus, probabilitate implicită, așteptare, raport câștig/pierdere, net după comision și impozit (implicit 16%) – aceleași formule în Python și JavaScript | `src/finance/`, `site/js/calc.js` |
| Ingestie EDGAR | filing-uri 8-K (Item 1.01/8.01), 425, SC TO-T, SC TO-C, SC 14D9, PREM14A, DEFM14A, S-4; filtru euristic pe cuvinte-cheie; CIK → ticker | `src/ingest/edgar.py` |
| Prețuri | Alpaca → Finnhub → Stooq, cu rezervă automată și verificare încrucișată (avertisment peste 1%) | `src/ingest/prices.py` |
| Știri | RSS (Business Wire, PR Newswire, GlobeNewswire) + Finnhub opțional; dedup, etichetare M&A, 30 de zile | `src/ingest/news.py` |
| Alerte | candidați noi, spread negativ/schimbări mari, termene, prețuri lipsă/vechi/divergente, erori repetate | `src/common/alerts.py` |
| Notificări | secțiunea Alerte din site, GitHub Issues (e-mail automat de la GitHub), opțional ntfy.sh | `src/common/notify.py` |
| Site | Oportunități, Calculator, Calendar, Candidați noi, Știri, Alerte, Starea sistemului, pagina de detaliu a tranzacției; temă deschisă/închisă; date DEMO | `site/` |

### Funcțiile adăugate în etapa 2 (F1–F7)

| Funcție | Ce face | Unde |
|---|---|---|
| **F1** Draft-uri de ofertă | pentru candidații peste prag (8-K + Exhibit 99.1, DEFM14A, PREM14A, SC TO-T, SC 14D9) extrage prețul cash pe acțiune, tipul contraprestației, ținta, cumpărătorul, data anunțului, perioada de închidere și o dată propusă prudentă; fiecare valoare cu fragmentul din document, link și încredere; buton „Copiază pentru deals_manual.json” doar pentru tranzacții 100% cash | `src/ingest/extract.py`, `src/ingest/drafts.py`, `data/deal_drafts.json` |
| **F2** Filing-uri noi și amendamente | pentru fiecare tranzacție activă: CIK din ticker, lista oficială de filing-uri SEC, „filing nou” în Oportunități, amendamentele marcate, re-extragere F1 și alertă de prioritate mare dacă prețul/data diferă de `deals_manual.json` (fișier care NU este modificat niciodată) | `src/ingest/deal_filings.py`, `data/deal_filings_state.json` |
| **F3** Calendar de repere | adunarea acționarilor, HSR / „second request”, outside date, expirarea ofertei publice, închiderea estimată; repere manuale opționale (`milestones`); alertă dacă data de închidere a trecut fără filing de finalizare | `src/ingest/milestones.py`, `site/calendar.html`, `data/milestones.json` |
| **F4** Downside automat | închiderea din ultima zi neafectată (`unaffected_date`, opțional) sau dinaintea anunțului, din barele zilnice Alpaca; valoarea manuală are prioritate | `src/ingest/downside.py`, `data/downside_auto.json` |
| **F5** Probabilitatea minimă | pierdere / (pierdere + câștig), brut și după impozit; „n/a” cu explicație în cazuri-limită; coloană în Oportunități și în Calculator, cu „probabilitatea mea de succes” | `src/finance/calculator.py`, `site/js/calc.js` |
| **F6** Știri pe tranzacție | potrivire după ticker, nume normalizat, aliasuri și cumpărător, cu scor; opțional Finnhub `/company-news`; pagina `tranzactie.html#TICKER` | `src/ingest/deal_news.py`, `data/deal_news.json` |
| **F7** Etichete de risc | reguli de cuvinte-cheie editabile (investigații, antitrust, vot, finanțare, reziliere, ofertă concurentă, semnale pozitive); insigne în Oportunități și pe pagina de detaliu, filtru în Știri, alertă doar la o etichetă nouă de risc mare | `src/common/risk.py`, `config/settings.yaml` → `risk_tags` |

Toate extragerile sunt **reguli** (expresii regulate, parsare HTML, cuvinte-cheie), fără AI. Nimic extras automat
nu intră singur în lista de tranzacții și nu modifică `data/deals_manual.json`.

## Arhitectură

```
GitHub Actions (cron, zile lucrătoare, ~la 30 min)
  ingest.yml ──► EDGAR ──► deal_filings (F2) ──► drafts (F1+F3) ──► prețuri ──► downside (F4)
             ──► știri (+F7) ──► deal_news (F6) ──► calendar (F3) ──► alerte ──► git commit data/ [skip ci]
                                                   │
                                                   ├─► GitHub Issue (candidați noi / erori repetate) ─► e-mail
                                                   └─► ntfy.sh (opțional)
  deploy-pages.yml (după fiecare ingestie, doar repo public) ─► GitHub Pages
  Cloudflare Pages (repo privat) ─► reconstruiește la fiecare commit
  ci.yml (la fiecare push): ruff + pytest + test Node pentru calculatorul JS + validare workflow-uri
  maintenance.yml (săptămânal): verifică feed-urile RSS, le dezactivează pe cele moarte

Browser ─► site/ (HTML/CSS/JS simplu, fără build) ─► citește data/*.json
```

## Structura

```
src/common/     configurare, HTTP (limită de rată, reîncercări), stocare, joburi, tranzacții, alerte, notificări
src/finance/    calculatorul (Python)
src/ingest/     edgar.py, prices.py, news.py
scripts/        run_pipeline.py, init_data.py, check_feeds.py, build_site.sh, commit_data.sh,
                validate_workflows.py, gen_cases.py, make_demo_data.py
tests/          pytest (+ tests/js/test_calc.js pentru Node), tests/cases.json (cazuri comune Python/JS)
data/           datele (schema în data/README.md)
site/           site-ul static; site/demo/ = date fictive
config/         settings.yaml (cuvinte-cheie, praguri), feeds.yaml (feed-uri RSS)
.github/workflows/  ingest, deploy-pages, ci, maintenance
```

## Unde public site-ul? (recomandare)

| | **GitHub Pages** | **Cloudflare Pages** |
|---|---|---|
| Repository | trebuie să fie **public** (pe planul Free) | poate fi **privat** |
| Cost | gratuit | gratuit (plan Free) |
| Minute Actions | nelimitate pentru repository public | ~880 min/lună estimat (din 2000 incluse) – vezi RAPORT.md |
| Configurare | Settings → Pages → Source: GitHub Actions | cont Cloudflare + conectare la GitHub |
| Limite | site public; GitHub Pages are limite de mărime/trafic generoase | 500 de build-uri/lună pe Free; ~390 commit-uri automate/lună încap, dar fără multă rezervă |
| Vizibilitate site | public | **tot public** la adresa `*.pages.dev`, chiar dacă repo-ul e privat (se poate proteja cu Cloudflare Access) |

**Recomandare:** dacă nu te deranjează ca lista ta de tranzacții urmărite și notele să fie
publice, alege **repository public + GitHub Pages** – e cel mai simplu și nu consumă din cota de
minute. Dacă vrei ca datele să rămână private, alege **repository privat + Cloudflare Pages** și,
opțional, protejează site-ul cu Cloudflare Access.

Note despre costuri (verificate în decembrie 2026): pentru repository-uri private, planul GitHub Free
include 2.000 de minute/lună (documentația mai nouă exprimă cota ca 12 USD de „compute” inclus, adică tot
~2.000 de minute la tariful Linux standard de 0,006 USD/min). Joburile publice pe runner-e standard sunt
gratuite. GitHub Pages din repository privat cere un plan plătit.

## Surse de date și chei

| Sursă | Cheie | Notă |
|---|---|---|
| SEC EDGAR | nu, dar **SEC_USER_AGENT** obligatoriu (nume + e-mail) | max. 10 cereri/s permise; folosim 5/s |
| Alpaca (prețuri) | `ALPACA_KEY_ID`, `ALPACA_SECRET` (gratuit) | feed IEX pe planul gratuit |
| Finnhub (prețuri + știri) | `FINNHUB_API_KEY` (gratuit) | 60 cereri/min pe planul gratuit |
| Stooq (prețuri, rezervă) | `STOOQ_API_KEY` (gratuit, prin CAPTCHA) | **din 2026 Stooq cere cheie**; fără ea, sursa e sărită |
| RSS | nu | feed-urile care nu răspund sunt dezactivate automat săptămânal |
| ntfy.sh | `NTFY_TOPIC` (opțional) | notificări push pe telefon |

Fără nicio cheie de prețuri, site-ul funcționează (EDGAR, știri, calculator), dar pagina
Oportunități nu va avea prețuri curente. Recomandat: cel puțin Finnhub sau Alpaca.

## Rulare locală (opțional)

```bash
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env    # completează valorile; încarcă-le în shell (ex. `set -a; source .env; set +a`)
python scripts/init_data.py
python -m scripts.run_pipeline --steps edgar --backfill-days 7
python -m scripts.run_pipeline --steps prices --test-tickers
python -m scripts.run_pipeline --steps deals            # doar pașii legați de tranzacțiile urmărite
python -m http.server 8000          # apoi deschide http://localhost:8000/site/
pytest && ruff check . && node tests/js/test_calc.js
```

Site-ul arată automat **date DEMO** (marcate vizibil) cât timp nu există rulări reale.
Forțezi modul demo cu `?demo=1` și datele reale cu `?demo=0`.

## Securitate

- Niciun secret în cod; toate cheile vin din GitHub Secrets. `.env` este în `.gitignore`.
- Cheile Finnhub și Alpaca se trimit în antete HTTP, nu în URL; logurile `httpx` sunt reduse la WARNING.
- Workflow-urile au permisiuni minime și acțiuni fixate pe SHA de commit.
- Site-ul tratează tot textul din EDGAR/RSS ca text (fără HTML injectat); linkurile sunt doar `http(s)`.
- XML-ul din feed-uri este refuzat dacă are `DOCTYPE`/`ENTITY`.

## Depanare rapidă

| Simptom | Cauză probabilă |
|---|---|
| EDGAR: „SEC_USER_AGENT lipsește” | secretul lipsește sau are valoarea de exemplu |
| EDGAR: HTTP 403 | User-Agent fără e-mail real sau prea multe cereri |
| Prețuri: „niciun furnizor nu a întors preț” | lipsesc cheile; Stooq fără `STOOQ_API_KEY` |
| Push respins în workflow | Settings → Actions → General → Workflow permissions → „Read and write” |
| Site gol / DEMO | jobul de ingestie nu a rulat încă sau Pages nu e configurat |
| Nu primesc e-mail pentru Issue-uri | verifică Settings → Notifications și „Watch” pe repository |
| „Prob. minimă” arată n/a | lipsește downside-ul (manual sau automat) sau prețul curent e peste ofertă – vezi tooltipul |
| Downside automat lipsă | lipsesc cheile Alpaca sau `announced_date`/`unaffected_date` – vezi pagina tranzacției |
| Niciun draft pentru un candidat | scorul e sub `extraction.min_candidate_score` sau formularul nu e în `extraction.forms` |

Mai multe: `RAPORT.md` (ce e testat și ce nu), `DECIZII.md` (alegerile făcute), `INTREBARI.md`.
