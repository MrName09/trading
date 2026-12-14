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
