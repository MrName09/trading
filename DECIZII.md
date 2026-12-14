# Decizii luate în timpul construcției

Regula de lucru a fost: la orice nelămurire, aleg varianta cea mai rezonabilă, o notez aici și
continui. Întrebările deschise sunt în `INTREBARI.md`.

## Arhitectură și date

1. **Un singur workflow de ingestie** (`ingest.yml`) care rulează secvențial EDGAR → prețuri →
   știri → alerte într-un singur job. Motiv: GitHub rotunjește în sus minutele *pe job*; un job în
   loc de patru reduce consumul de ~4 ori.
2. **Pașii sunt izolați**: un pas căzut nu oprește restul; eroarea ajunge în `job_runs.json`.
   Workflow-ul iese cu cod de eroare doar dacă toți pașii de ingestie au eșuat. Commit-ul datelor
   rulează oricum (`if: always()`).
3. **Programare**: minutele `:07` și `:37`, nu `:00`/`:30`, pentru că GitHub întârzie mai des
   cron-urile de la ora fixă. Interval 13:07–21:07 UTC (acoperă ora de vară și de iarnă) + o rulare
   după închidere la 21:52 UTC. Total 18 rulări pe zi lucrătoare.
4. **Grup de concurență comun** (`data-writer`) pentru `ingest.yml` și `maintenance.yml`, ca două
   scrieri în repository să nu se suprapună; `cancel-in-progress: false`.
5. **Push cu reîncercare**: 5 încercări cu `git pull --rebase` între ele; la conflict real, versiunea
   botului câștigă pentru fișierele generate (proprietarul editează doar `deals_manual.json`/config).
6. **`deals.json` este rezervat** pentru extragerea automată (etapa următoare) și este gol. Toate
   tranzacțiile reale vin acum din `deals_manual.json`. La același `id`/ticker, intrarea manuală câștigă.
7. **Stare EDGAR separată** (`edgar_state.json`), nepublicată pe site: filing-uri văzute (45 de zile),
   indexuri citite complet, filing-uri eșuate care se reîncearcă (max. 5 încercări).
8. **Indexul zilei curente nu se marchează ca „citit complet”**, pentru că SEC îl publică seara
   (~22:00 ET); se recitește până a doua zi.
9. **Fișierul SEC CIK→ticker** (~1 MB) se descarcă la fiecare rulare (o cerere) într-un cache ignorat
   de git, ca repository-ul să rămână mic. Dacă descărcarea eșuează, jobul continuă fără tickere.
10. **Pentru 8-K** se folosesc întâi Item-urile din feed-ul „current events” (fără a descărca
    documentul); din indexul zilnic, Item-urile se citesc din antetul SGML. Se păstrează doar
    Item 1.01 și 8.01.
11. **Citire parțială a filing-urilor**: doar primii 300 KB ai fișierului `.txt` (antet + începutul
    documentului). Se salvează doar 2000 de caractere (`snippet`) plus ~300 de caractere în jurul
    celui mai relevant cuvânt-cheie (`context`) – util la verificare, tot mic.
12. **Compania țintă** = „SUBJECT COMPANY” din antet dacă există (425, SC TO-T, SC 14D9), altfel
    depunătorul. Depunătorul (de obicei cumpărătorul) este salvat separat.
13. **Euristica** este un scor pe cuvinte-cheie ponderate, cu cuvinte negative (ex. „exchange ratio”
    pentru tranzacții pe acțiuni). Pragul implicit 4. Totul configurabil în `config/settings.yaml`.
14. **Formularele SEC** sunt listate exact cum apar în index (`SC TO-T`, `SC 14D9` etc.).
    Amendamentele (`/A`) nu sunt incluse implicit, pentru a limita zgomotul. Dacă SEC redenumește
    tipurile de formular, se adaugă noile denumiri în `config/settings.yaml`.

## Prețuri

15. **Ordinea furnizorilor**: Alpaca → Finnhub → Stooq; furnizorii fără cheie sunt săriți.
    Rezerva primește doar tickerele pe care sursa anterioară nu le-a întors.
16. **Verificarea încrucișată** se face cu următoarea sursă disponibilă (nu cu toate), ca să
    limităm cererile. Prag 1%, configurabil.
17. **Stooq cere cheie API din 2026** (gratuită, prin CAPTCHA). Am păstrat Stooq ca rezervă, cu
    `STOOQ_API_KEY` opțional, și detectez răspunsul HTML „cere cheie” ca eroare clară. Nu am adăugat
    surse neoficiale (ex. Yahoo) – vezi întrebarea 2.
18. **Prețurile se descarcă doar pentru tranzacțiile `active`/`pending`**; cele 10 tickere de test
    doar la cerere (`--test-tickers` sau bifa din workflow).
19. **CSV-ul de istoric** adaugă un rând doar pentru o cotație nouă (cheie: ora cotației + sursa),
    deci rulările cu piața închisă nu dublează rânduri.
20. **Cheile Finnhub/Alpaca se trimit în antete**, nu în URL; logurile `httpx` sunt reduse la WARNING.
    Excepție: Stooq acceptă cheia doar ca parametru în URL (nu apare în loguri).

## Calculator

21. **Probabilitate proprie**: cu probabilitatea implicită, așteptarea iese mereu 0 (identitate
    matematică). De aceea calculatorul acceptă opțional *probabilitatea ta*; implicit o folosește pe
    cea implicită și explică acest lucru în pagină.
22. **U (valoarea la închidere)** = ofertă + dividende, dacă nu e dată explicit (ex. pentru un CVR).
23. **Comisionul** este o sumă totală dus-întors, în $, pentru numărul de acțiuni ales (implicit 100).
24. **Impozitul** (implicit 16%) se aplică pe profitul total pozitiv după comision, inclusiv
    dividende; nu se modelează reținerea la sursă pe dividende sau cursul valutar. Model simplificat,
    explicat în pagină.
25. **Validări**: zile > 0, prețuri > 0, D > 0, U > D, dividende ≥ 0, comision ≥ 0, acțiuni > 0,
    impozit în [0, 100), probabilitate în [0, 1]. Coduri de eroare identice în Python și JS.
26. **Cazurile de test** (`tests/cases.json`, 17 valide + 13 de eroare) sunt generate cu fracții exacte
    de `scripts/gen_cases.py`, independent de codul testat.

## Alerte și notificări

27. **Un Issue pe zi pentru candidați** („Candidați noi la achiziție – AAAA-LL-ZZ”), completat cu
    comentarii la rulările următoare, în loc de un Issue per candidat (evită zeci de e-mailuri pe zi).
    Doar candidații cu scor ≥ 4 ajung în Issue; toți apar în site.
28. **Un Issue per job pentru erori repetate** (≥ 3 eșecuri consecutive), cu deduplicare printr-un
    marcaj ascuns în corpul Issue-ului; un nou șir de erori adaugă un comentariu, nu un Issue nou.
29. **Mențiune `@proprietar`** în Issue-uri, ca GitHub să trimită sigur e-mail.
30. **ntfy**: max. 10 mesaje pe rulare, doar pentru alerte marcate (candidați cu scor mare, spread
    negativ/schimbări mari, termene depășite, erori repetate).
31. **Alertele se deduplică prin cheie** (ex. `spread_negative:<deal>:<zi>`); se păstrează 30 de
    zile, max. 500.

## Site

32. **HTML/CSS/JS simplu, fără build și fără biblioteci externe** (nimic încărcat de pe CDN).
33. **Detectarea datelor**: site-ul caută `data/` (varianta publicată) apoi `../data/` (rulare locală
    din rădăcina repository-ului). Dacă nu există rulări reale, afișează **date DEMO** din
    `site/demo/` cu banner galben; `?demo=1`/`?demo=0` forțează modul.
34. **Date DEMO fictive**, cu tickere inexistente (`DMO1`…`DMO6`) și nume marcate „(fictivă)”, ca
    să nu sugereze tranzacții reale. Datele și orele demo sunt mutate relativ la „azi” în browser.
35. **Linkurile „Editează în GitHub”** detectează automat repository-ul pe GitHub Pages; pe
    Cloudflare se completează `site/js/config.js`.
36. **Impozitul modificat în interfață** se ține minte local în browser (localStorage, cu fallback).
37. **`edgar_state.json` și cache-ul nu se publică** pe site (`scripts/build_site.sh`).

## Workflow-uri și calitate

38. **Acțiuni fixate pe SHA** (checkout v7.0.1, setup-python v7.1.0, configure-pages v6.0.0,
    upload-pages-artifact v5.0.0, deploy-pages v5.0.1), cu versiunea în comentariu.
39. **`deploy-pages.yml` rulează după fiecare ingestie** (`workflow_run`), pentru că commit-urile
    făcute cu `GITHUB_TOKEN` nu declanșează evenimente `push`. Jobul are condiția
    `repository.private == false`, deci în repository-urile private este sărit (0 minute).
40. **Un commit al proprietarului în `deals_manual.json` declanșează** ingestia doar pentru
    prețuri + alerte, ca tranzacția nouă să apară imediat cu preț.
41. **Runner `ubuntu-latest`**. Runner-ul mai ieftin `ubuntu-slim` (1 nucleu) ar reduce costul în
    repository privat, dar nu l-am putut testa – vezi întrebarea 6.
42. **Dependențe**: httpx, pydantic, PyYAML (rulare); pytest, ruff (dezvoltare). **pandas nu este
    folosit** – nu a fost necesar, iar instalarea lui ar lungi fiecare rulare.
43. **Python 3.12** în workflow-uri; codul a fost testat local pe Python 3.13 (compatibil cu 3.12:
    nu folosește funcții apărute în 3.13).
44. **Validarea YAML**: `scripts/validate_workflows.py` (pyyaml + verificarea SHA-urilor) și
    `actionlint`, dacă este instalat (rulat local cu succes; în CI se folosește doar dacă există).

## Etapa 2 (F1–F7), decembrie 2026

45. **Fișiere de date separate pentru fiecare funcție** (`deal_drafts.json`, `deal_filings_state.json`,
    `downside_auto.json`, `milestones.json`, `deal_news.json`), create automat de `scripts/init_data.py`.
    Schemele existente nu s-au schimbat; `schema_version` rămâne 1. Câmpuri noi doar opționale:
    `unaffected_date`, `milestones`, `aliases` în `deals_manual.json` și `risk_tags` în `news.json`.
46. **Pipeline**: pași noi `deal_filings`, `drafts`, `downside`, `deal_news`, `calendar`; aliasurile `all`
    (implicit) și `deals`. Workflow-ul de ingestie folosește `all`; un commit în `deals_manual.json` rulează `deals`.
47. **F1 – ce se descarcă**: candidații cu scor ≥ `extraction.min_candidate_score` (implicit 6) din formularele
    8-K, DEFM14A, PREM14A, SC TO-T, SC 14D9 (fără 425, de obicei tranzacții pe acțiuni) și filing-urile puse în
    coadă de F2. Plafon 1,5 MB pe document și 6 documente noi pe rulare. Fiecare accession procesat este ținut
    minte și nu se mai descarcă; documentele sunt păstrate și într-un cache local ignorat de git (`data/cache/docs`).
    Nu am adăugat `actions/cache`: memorarea accession-urilor procesate evită deja descărcările repetate.
48. **F1 – alegerea prețului**: se adună toate sumele „$X per share in cash” (și variantele „in cash for each
    share”, „right to receive $X”); se penalizează contextele de propunere, interval, preț de închidere, primă,
    dividend; se ia valoarea cu scorul total cel mai mare. Încredere „mare” doar dacă apare de cel puțin două ori
    fără concurență; la „mic” valoarea rămâne `null`. Intervalele, „up to”, monedele străine dau `null` + avertisment.
49. **F1 – tipul contraprestației**: „exchange ratio”, „X shares of … common stock for each”, „all-stock” = acțiuni;
    cu sumă cash = mixt; opțiune de alegere („elect to receive”, „proration”) = mixt; CVR = cash cu avertisment
    (plata condiționată nu e inclusă). Doar „cash” primește bloc de copiat.
50. **F1 – data propusă**: sfârșitul perioadei (H1 → 30 iunie, trimestru → ultima zi a trimestrului, lună →
    ultima zi, „early/mid/late” → 30 iunie/30 septembrie/31 decembrie cu încredere medie, doar anul → 31 decembrie
    cu încredere mică; an fiscal → încredere mică).
51. **F1 – data anunțului**: comunicatul de presă (fraza „issued a press release” sau antetul „/PRNewswire/”) are
    prioritate; altfel data semnării acordului, marcată „poate fi cu o zi lucrătoare înainte de anunț”.
52. **F1 – blocul propus** are exact cele 12 câmpuri din schema existentă, `status: "pending"` și `downside_price:
    null` (downside-ul vine din F4); câmpurile nesigure sunt `null`, iar `notes` conține lista „DE VERIFICAT”.
53. **F2 – sursa filing-urilor**: API-ul oficial `data.sec.gov/submissions/CIK##########.json` (1 cerere pe
    tranzacție și rulare, cu User-Agent-ul SEC și aceeași limită de 5 cereri/s), plus candidații EDGAR deja găsiți
    pentru aceeași companie (pentru SC TO-T depuse de cumpărător). Prima verificare doar memorează (fără alerte).
    Comparația cu `deals_manual.json` folosește doar valori cu încredere mare/medie; toleranța la dată este 0 zile
    (configurabilă).
54. **F2 – finalizare**: 15-12B/15-12G/15-15D/25-NSE/25 sau 8-K cu Item 2.01/5.01 = semn de finalizare.
55. **F3**: pentru fiecare tip de reper se păstrează valorile din cel mai recent filing; reperele manuale și
    `expected_close_date` apar mereu. Alerta „termen depășit fără filing de finalizare” are severitate `error`;
    dacă există un filing de finalizare, alerta devine `completion_filing` (info).
56. **F4 – regula zilei de referință**: `unaffected_date` = ultima zi neafectată, inclusiv acea zi (dacă e zi
    liberă, ziua de tranzacționare anterioară); `announced_date` = ultima zi de tranzacționare STRICT înainte de
    anunț. Sursa: Alpaca `/v2/stocks/bars`, feed SIP (permis pe planul gratuit pentru date mai vechi de 15 minute),
    cu rezervă pe IEX (marcat „doar bursa IEX”). Finnhub candles nu e folosit (nu e gratuit). Rezultatele se
    calculează o singură dată pe dată de referință; o eroare se reîncearcă cel mult o dată pe zi.
57. **F5 – impozitul**: implicit se aplică doar câștigului; pierderea nu e redusă (presupunere prudentă,
    `breakeven.tax_on_loss` în settings.yaml și `breakevenTaxOnLoss` în `site/js/config.js`, de păstrat la fel).
    Valoarea impozitului folosită în site este cea din câmpul „Impozit pe câștig” (implicit 16%).
58. **F6 – scor de potrivire**: ticker de bursă 5, „$XYZ”/„(XYZ)” 4, nume în titlu 4, în rezumat 3, știre Finnhub
    pe companie 3, ticker simplu în titlu 3 (2 pentru 3 litere; cuvintele comune sunt ignorate), cumpărător +1;
    prag 3. Numele se normalizează (fără „Inc.”, „Holdings”, „Corp.” etc.); numele de un singur cuvânt scurt nu
    se folosesc singure. Finnhub `/company-news` cel mult o dată la 6 ore pe tranzacție.
59. **F7 – reguli**: expresii întregi, fără diferență majuscule/minuscule, cu contexte „exclude” (ex. „clinical
    investigation”, „CMA CGM”). O etichetă pe categorie (severitatea maximă). Alerta `risk_high` se deduplică pe
    tranzacție + categorie; poate reapărea după 30 de zile (retenția alertelor) dacă știrea e încă în fereastră.
60. **Notificări noi**: alertele importante ale tranzacțiilor urmărite intră într-un Issue zilnic
    „Tranzacții urmărite – de verificat” și pe ntfy (dacă e configurat).
61. **Site**: coloana „Anualizat compus” a fost mutată sub „Anualizat” și semnalele (filing nou, diferențe,
    riscuri) sub numele companiei, ca tabelul să încapă pe ecran. Pagini noi: `calendar.html`,
    `tranzactie.html#TICKER`.
62. **Diagnostic EDGAR**: statisticile jobului EDGAR includ acum codul HTTP pentru fiecare index zilnic
    (`index_status`), pentru că în datele reale indexul a lipsit 6 zile din 7.
63. **Testul „fișiere goale”** a fost înlocuit cu `test_data_files_schema` (verifică chei, tipuri și
    `schema_version`, nu conținutul).
64. **`pipeline` – rezumatul de la final** filtrează rulările după ora de start (înainte număra după poziție și
    putea afișa greșit când `job_runs.json` ajungea la 500 de intrări).
