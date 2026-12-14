# Raport

## Etapa 2 – funcțiile F1–F7 (14 decembrie 2026)

Mediul de lucru: folder temporar, mediu virtual Python 3.12.13, Node.js 22. **Codul nu a avut acces la
sec.gov, data.sec.gov, Alpaca, Finnhub sau RSS** (blocate de proxy-ul mediului). Pentru a construi un caz de test
realist PRTH am citit, separat de cod, câteva fraze scurte din DEFM14A-ul real PRTH printr-un instrument de
citire web; codul proiectului nu a descărcat nimic real.

### Ce este gata

| Funcție | Stare |
|---|---|
| F5 Probabilitatea minimă (Python + JS, coloană în Oportunități, câmpuri în Calculator) | gata, testat |
| F4 Downside automat (Alpaca bars, `unaffected_date`, prioritate pentru valoarea manuală) | gata, testat simulat |
| F1 Draft-uri de ofertă (reguli, încredere, fragmente, bloc de copiat doar pentru cash) | gata, testat pe texte de test |
| F3 Calendar de repere (extragere + repere manuale + pagină nouă + alertă termen depășit) | gata, testat simulat |
| F2 Filing-uri noi și amendamente (CIK, submissions SEC, re-extragere, alertă preț/dată diferită) | gata, testat simulat |
| F6 Știri pe tranzacție (scor de potrivire, Finnhub company-news opțional, pagină de detaliu) | gata, testat simulat |
| F7 Etichete de risc (reguli editabile, insigne, filtru, alertă la risc mare nou) | gata, testat |
| Testul dezactivat `_test_initial_data_files_exist_and_are_empty` | înlocuit cu `test_data_files_schema` |

### Ce a fost testat REAL (rulat efectiv)

- **163 de teste pytest trec** pe Python 3.12.13 cu versiunile fixate (erau 92 active). Testele noi: 22 de reguli
  de extragere, 5 cap-coadă F1/F2/F3, 5 pentru F4, 20 pentru F6/F7 (inclusiv 6 fals-pozitive), 15+2 pentru F5.
  Testele rulează pe datele reale din `data/` ale proiectului (copia primită), deci și testul de schemă nou.
- **Paritate Python/JS**: 30 de cazuri vechi + 15 cazuri noi de probabilitate minimă, în `tests/cases.json`,
  trec în ambele implementări (exemplul cerut: 8,05 / 7,93 / 5,83 → pierdere 2,10, câștig 0,12, 94,6%).
- **ruff**: fără erori. **actionlint** și `scripts/validate_workflows.py`: OK; acțiunile rămân fixate pe aceleași SHA.
- **Site-ul** a fost deschis în Chrome headless, în ambele teme și pe mobil, pe toate paginile, în trei variante:
  (1) cu datele reale ale proiectului, înainte de crearea fișierelor noi; (2) cu datele reale plus fișierele noi
  produse de o rulare simulată; (3) în modul DEMO. **Zero erori JavaScript.**
- **Rularea simulată pe o copie a datelor reale** (PRTH, 19 candidați, 132 de știri), cu răspunsuri SEC/Alpaca/Finnhub
  false: `deal_filings` ok (1 tranzacție, 1 document pus în coadă), `drafts` ok (6 draft-uri, PRTH coincide cu
  `deals_manual.json`), `downside` ok (PRTH 5,83 $ din 2026-09-18), `deal_news` ok, `calendar` ok (4 repere),
  `alerts` ok.

### Ce a fost testat DOAR SIMULAT – de verificat la prima rulare reală

| Ce | Risc | Cum verifici |
|---|---|---|
| Formatul `data.sec.gov/submissions` (coloanele `accessionNumber`, `form`, `filingDate`, `items`) | mic | Starea sistemului → „Filing-uri tranzacții (F2)” ok; pagina PRTH → secțiunea Filing-uri are rânduri |
| Dacă submissions include și filing-urile depuse de cumpărător despre țintă (SC TO-T) | mediu | ca rezervă, F2 folosește și candidații EDGAR cu același CIK |
| Barele zilnice Alpaca cu `feed=sip` pe planul gratuit (și rezerva IEX) | mic–mediu | pagina PRTH → Downside: „alpaca-sip”, 5,83 $ din 2026-09-18 |
| Finnhub `/company-news` (gratuit, cheie în antet) | mic | Starea sistemului → „Știri pe tranzacție (F6)” fără avertismente |
| **Extragerea pe documentul real PRTH** (4,2 MB; se citesc primii 1,5 MB) | **mediu** | Candidați noi → PRTH: preț 8,05 (mare), închidere 2027-06-30, adunare 2027-01-13, outside date 2027-12-18 |
| Fraza „first half of 2027” în DEFM14A: **nu am găsit-o** în primele ~300.000 de caractere citite; în fixture este sintetică (marcată `[S]`), luată din descrierea ta | **mare** | dacă data propusă lipsește pentru PRTH, fraza e în altă parte sau doar în comunicatul din septembrie |
| Data anunțului PRTH 2026-09-21: în fixture vine dintr-o frază sintetică despre comunicat; documentul real sigur conține doar „On September 18, 2026, the Company entered into the Merger Agreement” | mediu | dacă draft-ul arată 2026-09-18 cu încredere „mediu”, e data semnării (notat ca atare) |
| Cumpărătorul PRTH: fraza „investor group led by Thomas Priore” este sintetică; sigur reale sunt „Searchlight Capital IV, L.P.” (sursă de finanțare) și „Parent is a Delaware corporation…” | mediu | draft-ul poate arăta alt nume de cumpărător → de verificat |
| Formulări reale neobișnuite (alte feluri de a scrie prețul sau perioada) | mediu | lista „De verificat” și nivelul de încredere |

### Presupuneri făcute
- `unaffected_date` = ultima zi neafectată, inclusiv acea zi; altfel ultima zi STRICT dinaintea anunțului.
- Impozitul din F5 se aplică doar câștigului (pierderea nu e deductibilă) – configurabil.
- Blocul propus are `status: "pending"` și `downside_price: null` (downside-ul vine din F4).
- Prima verificare F2 a unei tranzacții doar memorează filing-urile existente (fără alerte „nou”).
- Detalii complete în `DECIZII.md` (punctele 45–64).

### Timp suplimentar pe rulare (cerință: max. ~20 s)
- Rulare obișnuită: `deal_filings` 1 cerere pe tranzacție (~0,3–0,6 s); `downside` 0 cereri (rezultat memorat);
  `deal_news` o cerere Finnhub la 6 ore pe tranzacție; `drafts` 0 documente; `calendar` local.
  **Estimat: +1–3 s.**
- Cel mai rău caz (sosesc mulți candidați noi): max. 6 documente × max. 1,5 MB ≈ 10–20 s, o singură dată pe document.
- Prima rulare după actualizare: draft-urile pentru candidații existenți cu scor ≥ 6 (în datele tale: 6) se
  procesează într-o singură rulare.
- Repository-ul este public, deci minutele GitHub Actions nu sunt facturate; estimarea de ~850–900 de minute pe lună
  (pentru varianta privată) crește cu cel mult ~5%.
- `job_runs.json` primește acum 9 rulări la fiecare execuție în loc de 4, deci istoricul de 500 de rulări acoperă
  ~2–3 zile în loc de ~5.

### Limitări cunoscute
- Extragerea se bazează pe reguli: formulările neobișnuite pot fi ratate sau interpretate greșit. De aceea
  valorile nesigure rămân goale și totul e marcat „de verificat”.
- Documentele foarte mari sunt citite doar parțial (1,5 MB); informațiile de la final pot lipsi (`truncated: true`).
- Tranzacțiile mixte/pe acțiuni sunt doar marcate, nu calculate. CVR-urile nu sunt incluse în preț.
- Potrivirea știrilor poate da fals pozitive pentru nume foarte comune; folosește `aliases` sau crește `min_score`.
- Etichetele de risc sunt pe cuvinte-cheie: o știre poate fi marcată din cauza unui context neprevăzut.
- **Observat în datele reale:** indexul zilnic EDGAR a lipsit în 6 din 7 zile la prima rulare (doar 2026-12-04 a
  fost citit); feed-ul „current” a compensat. Am adăugat codul HTTP în statistici (`index_status` în
  `job_runs.json`) ca să se vadă cauza la următoarea rulare.

### Lista de verificat la prima rulare reală
1. Actions → „Ingestie date” → Run workflow (`steps` = `all`) → bifă verde; în log, la „Rezumat”, apar 9 joburi.
2. În `data/` apar fișierele noi: `deal_drafts.json`, `deal_filings_state.json`, `downside_auto.json`,
   `milestones.json`, `deal_news.json`.
3. Starea sistemului: cardurile noi (F1, F2, F4, F6, F3) sunt ok/avertisment, nu eroare.
4. Candidați noi → PRTH (DEFM14A 2026-12-10): draft cu 8,05 $ și încredere „mare”.
5. Oportunități → PRTH: „Prob. minimă” ≈ 94–95% (depinde de preț); clic pe PRTH → pagina de detaliu.
6. Pagina PRTH → Downside automat 5,83 $ din 2026-09-18 (sau 4,87 $ din 2025-11-07 dacă adaugi `unaffected_date`).
7. Calendar → PRTH: adunarea 13.01.2027 și outside date 18.12.2027 (de verificat în document).
8. În `job_runs.json`, la jobul edgar, `index_status` arată codul HTTP pentru zilele lipsă.

---

## Etapa 1 – fundația (13 decembrie 2026)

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
