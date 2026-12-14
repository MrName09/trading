# Raport – etapa 1 (fundația)

Data: 13 decembrie 2026. Mediul de construcție: Linux, Python 3.12.13 și 3.13, Node.js 22,
**fără acces la internet către sec.gov, stooq.com, finnhub.io, alpaca.markets și site-urile RSS**
(conexiunile erau blocate de proxy-ul mediului cu HTTP 403; erau permise doar PyPI și GitHub).

## 1. Ce este gata

| Componentă | Stare |
|---|---|
| Calculator Python + JavaScript, aceleași formule, 30 de cazuri comune (17 valide + 13 erori) | gata, testat |
| Pagina `calculator.html` cu explicațiile formulelor | gata, verificată vizual |
| Ingestie EDGAR (index zilnic + feed „current”, 8 tipuri de formular, Item 1.01/8.01, CIK→ticker, filtru euristic, idempotență, reîncercări, 5 cereri/s, refuz fără `SEC_USER_AGENT`) | gata, testat doar simulat |
| Prețuri (Alpaca/Finnhub/Stooq, rezervă automată, verificare încrucișată >1%, istoric CSV) | gata, testat doar simulat |
| Știri (RSS + Finnhub, dedup după URL, etichete M&A, 30 de zile, verificarea feed-urilor) | gata, testat doar simulat |
| Alerte + GitHub Issues (cu deduplicare) + ntfy opțional | gata, testat doar simulat |
| Site: 6 pagini, tabel sortabil/filtrabil, temă deschisă/închisă, responsive, date DEMO | gata, verificat în Chrome headless |
| Workflow-uri: ingest, deploy-pages, ci, maintenance | gata, validate static (pyyaml + actionlint); **nu au rulat pe GitHub** |
| Documentație: README, PASI_PENTRU_MINE, DECIZII, INTREBARI, data/README | gata |

## 2. Ce a fost testat REAL

- **93 de teste pytest trec** pe Python 3.12.13 cu versiunile fixate din `requirements-dev.txt`
  (httpx 0.28.1, pydantic 2.11.7, PyYAML 6.0.2, pytest 8.4.1) și pe Python 3.13.
- **ruff**: fără erori.
- **Calculatorul JavaScript** rulat în Node.js 22 pe `tests/cases.json`: toate cele 30 de cazuri trec
  (inclusiv 95$ → 100$ = spread 5,26%).
- **Workflow-urile**: parsate cu pyyaml, verificate că toate acțiunile sunt fixate pe SHA de commit,
  apoi **actionlint: OK**. SHA-urile au fost citite direct din repository-urile `actions/*` (git ls-remote).
- **Site-ul** a fost deschis în Chrome headless (Playwright), pe toate cele 6 pagini, în temă
  deschisă și închisă, la 1280 px și pe mobil (390 px):
  - mod DEMO: se încarcă corect, bannerul galben apare; singura eroare de consolă este un 404
    așteptat (site-ul caută întâi `data/` lângă pagini, apoi `../data/`);
  - mod real, cu datele produse de rularea simulată: **zero erori de consolă**.
- **Încercarea reală** de rulare (`python -m scripts.run_pipeline --backfill-days 7 --test-tickers`)
  a fost făcută: toate cererile au fost blocate de proxy-ul mediului (HTTP 403 de la proxy, nu de la
  surse). Codul s-a comportat corect – fiecare job a înregistrat eroarea în `job_runs.json`,
  celelalte au continuat, iar comanda a ieșit cu cod 1 („Toți pașii de ingestie au eșuat”):
  ```
  edgar   error   HttpError: ... https://www.sec.gov/files/company_tickers.json (403 Forbidden (agent proxy ...))
  prices  error   0/10 prețuri
  news    error   0 știri noi (0 în total)
  alerts  ok      Alerte noi: 0
  ```
  Aceste date de eroare **nu** sunt incluse în arhivă; fișierele din `data/` sunt goale.

## 3. Ce a fost testat DOAR SIMULAT (mock) – NEVERIFICAT pe date reale

Testele folosesc răspunsuri scrise de mine după formatele documentate. **Nu am putut confirma că
sursele reale răspund exact așa.** De verificat la prima rulare pe GitHub:

| Ce | Risc | Cum verifici |
|---|---|---|
| Formatul indexului zilnic EDGAR (`form.AAAALLZZ.idx`) și parsarea pe coloane | mediu | rularea cu `backfill_days=7`; „Starea sistemului” → EDGAR: „X filing-uri noi” > 0 |
| Formatul feed-ului Atom `getcurrent` (titlu, „Filed:”, „AccNo:”, Item-uri) | mediu | EDGAR fără avertismente „Feed curent … indisponibil” |
| Antetul SGML (`ITEM INFORMATION`, `SUBJECT COMPANY`, `FILED BY`) | mic | candidații au `items` și compania țintă corectă |
| Denumirile tipurilor de formular în 2026 (`SC TO-T`, `SC 14D9` etc.) | mediu | dacă un tip nu apare deloc câteva zile, verifică denumirea în EDGAR și actualizează `config/settings.yaml` |
| `company_tickers.json` (structura) | mic | candidații au ticker |
| Alpaca `/v2/stocks/snapshots` cu `feed=iex` | mic | sursa „alpaca” în `prices_latest.json` |
| Finnhub `/quote` și `/news?category=merger` cu cheia în antet | mic | sursa „finnhub” |
| Stooq `/q/l/` – din 2026 cere cheie; nu am putut verifica dacă endpoint-ul „lite” acceptă parametrul `apikey` | **mare** | dacă apare „Stooq a răspuns fără date CSV”, folosește Finnhub/Alpaca |
| URL-urile celor 5 feed-uri RSS | **mare** | rulează workflow-ul „Întreținere”; le dezactivează automat pe cele moarte |
| API-ul GitHub Issues cu `GITHUB_TOKEN`, ntfy.sh | mic | primul Issue „Candidați noi la achiziție – …” |
| Push-ul din workflow, concurrency, `workflow_run` pentru Pages | mic | commit-urile „[skip ci]” și publicarea după ingestie |
| Cron-urile | mic | tab-ul Actions arată rulări programate în zilele lucrătoare |

Rularea completă simulată (`tests/test_end_to_end_offline.py`) a produs, cu datele de test:
```
edgar   warning  2 candidați noi din 6 filing-uri noi   (un filing simulat cu HTTP 500 → pus în reîncercare)
prices  ok       1/1 prețuri                            (Finnhub 26,10 vs Stooq 26,12 → verificare OK)
news    ok       2 știri noi (2 în total)
alerts  warning  Alerte noi: 2                          (avertisment: lipsește GITHUB_TOKEN local – normal)
```
A doua rulare simulată nu a dublat nimic și nu a re-descărcat filing-urile deja procesate.

**Nu am rulat backfill-ul EDGAR real pe 7 zile și nici descărcarea prețurilor pentru cele 10 tickere
de test** – mediul nu a permis. Le faci la pasul 8 din PASI_PENTRU_MINE.md (bifa „test_tickers”).

## 4. Consumul estimat de minute GitHub Actions (repository privat)

Notă: din toamna lui 2026, documentația GitHub exprimă cota planului Free ca 12 USD de „compute”
inclus pe lună; la tariful Linux standard de 0,006 USD/min, asta înseamnă tot ~2.000 de minute.
GitHub rotunjește în sus fiecare job la minut întreg. În repository **public**, minutele sunt gratuite.

| Workflow | Rulări / lună | Minute facturate / rulare | Minute / lună |
|---|---|---|---|
| Ingestie programată (18 pe zi lucrătoare × ~21,7 zile) | ~391 (max. 414) | 2 (estimat: setup ~20–30 s + pipeline ~20–60 s + commit) | ~782–828 |
| Ingestie la editarea `deals_manual.json` | ~10 | 1 | ~10 |
| CI (la push-urile tale) | ~20 | 2 | ~40 |
| Întreținere (săptămânal) | ~4–5 | 1 | ~5 |
| Publicare GitHub Pages | – | 0 în privat (job sărit) | 0 |
| Prima rulare cu `backfill_days=7` (o singură dată) | 1 | ~10 | ~10 |
| **Total estimat** | | | **~850–900 / lună** |

Scenariu pesimist (3 minute pe fiecare ingestie): 414 × 3 + 55 ≈ **1.300 de minute** – tot sub
pragul de 1.500. Durata reală pe GitHub **nu a putut fi măsurată**; verifică după o săptămână în
Settings → Billing and plans → Usage. Dacă ai nevoie de economie: rulare la o oră sau runner
`ubuntu-slim` (vezi INTREBARI.md).

Cloudflare Pages (plan Free): ~391 de commit-uri automate/lună + commit-urile tale → sub limita de
500 de build-uri/lună, dar cu rezervă mică. „Build watch paths” și omiterea build-urilor depășite
(Cloudflare sare peste build-urile puse la coadă și înlocuite) ajută.

## 5. Limite cunoscute

- **Prețul ofertei nu se extrage automat** – trebuie introdus manual în `deals_manual.json`.
- Filtrul euristic va avea **fals pozitive** (ex. 8-K despre alte acorduri care menționează
  „merger agreement”) și poate rata anunțuri formulate neobișnuit.
- Doar tranzacțiile **cash**; cele pe acțiuni sau mixte nu sunt modelate (scor redus prin „exchange ratio”).
- Prețurile Alpaca pe planul gratuit vin din feed-ul IEX (o parte din volum) – pot diferi ușor de
  prețul consolidat; Stooq poate fi întârziat. De aici pot apărea avertismente de verificare încrucișată.
- Cron-urile GitHub pot întârzia sau, rar, sări rulări la aglomerare.
- Feed-ul „current” EDGAR are max. 100 de intrări per formular; pentru zilele foarte aglomerate,
  completarea vine din indexul zilnic a doua zi.
- Impozitul este un model simplificat (fără reținere la sursă pe dividende, fără curs valutar).
- Datele demo sunt fictive și se afișează doar cât timp nu există rulări reale.

## 6. Ce urmează (etapa 2)

1. Extragerea prețului ofertei și a datei estimate cu reguli (regex) → `deals.json` cu status
   `pending`, confirmare manuală dintr-un clic (copiere în `deals_manual.json`).
2. Urmărirea amendamentelor și a ofertelor mărite pentru tranzacțiile active.
3. Grafic de spread în timp (din `data/prices/<TICKER>.csv`) pe pagina fiecărei tranzacții.
4. Analiza cu AI și scoringul (cerute explicit pentru o etapă ulterioară).
5. După prima săptămână reală: ajustarea cuvintelor-cheie și a pragului euristic pe baza
   fals pozitivelor observate.
