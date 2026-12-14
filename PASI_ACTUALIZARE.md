# Pașii de actualizare (Windows + GitHub Desktop)

Durează aproximativ 15 minute. Nu ai nevoie de chei noi: se folosesc secretele pe care le ai deja
(SEC_USER_AGENT, FINNHUB_API_KEY, ALPACA_KEY_ID, ALPACA_SECRET, opțional NTFY_TOPIC).
Arhiva nu conține datele tale reale și **nu modifică `data/deals_manual.json`**.

## 1. Pregătește folderul

1. Deschide **GitHub Desktop** și asigură-te că repository-ul `trading` este selectat (stânga sus).
2. Apasă **Fetch origin**, apoi **Pull origin**, dacă apare, ca să ai ultimele date de pe GitHub.
3. Meniul **Repository → Show in Explorer**. Se deschide folderul proiectului (îl vom numi „folderul proiectului”).

## 2. Copiază fișierele noi peste proiect

1. Dezarhivează `merger-arb-site-update.zip` (clic dreapta → **Extract All…**) într-un folder temporar,
   de exemplu `Descărcări\update`.
2. În acel folder vei vedea foldere precum `src`, `site`, `scripts`, `tests`, `config`, `data`, `.github` și câteva
   fișiere `.md`. Folderul `.github` poate fi ascuns: în Explorer, **View → Show → Hidden items**.
3. Selectează **tot conținutul** folderului dezarhivat (Ctrl+A) și copiază-l (Ctrl+C).
4. Deschide folderul proiectului și lipește (Ctrl+V). Când Windows întreabă, alege
   **Replace the files in the destination** (înlocuiește fișierele).
5. Verificare rapidă: în folderul proiectului există acum `site\calendar.html`, `site\tranzactie.html` și
   `src\ingest\extract.py`, iar `data\deals_manual.json` are în continuare tranzacția ta PRTH.

## 3. Commit și push

1. Revino în **GitHub Desktop**. În stânga apar fișierele modificate și cele noi (aproximativ 65).
   Nu trebuie să apară `data\deals_manual.json`. Dacă apare, **nu** îl include: debifează-l.
2. Jos-stânga, la **Summary**, scrie: `Etapa 2: funcțiile F1–F7`.
3. Apasă **Commit to main**, apoi **Push origin**.
4. Pe GitHub, tab-ul **Actions**: workflow-ul **CI** pornește singur. Așteaptă bifa verde (~1–2 minute).
   Dacă e roșu, deschide-l și trimite-mi mesajul de eroare.

## 4. Prima rulare manuală

1. GitHub → **Actions** → **Ingestie date** → **Run workflow**.
2. Lasă `steps` = `all`, `backfill_days` gol, `test_tickers` nebifat → **Run workflow**.
3. Așteaptă bifa verde (2–4 minute la prima rulare, pentru că se procesează draft-urile candidaților existenți).
4. Deschide rularea → pasul **Rulează pipeline-ul** → la final, la „Rezumat”, trebuie să vezi 9 joburi:
   `edgar`, `deal_filings`, `drafts`, `prices`, `downside`, `news`, `deal_news`, `calendar`, `alerts`,
   fiecare `ok` sau `warning`.
5. După 1–2 minute, workflow-ul **Publicare GitHub Pages** actualizează site-ul.

## 5. Ce trebuie să apară pe site

Deschide <https://mrname09.github.io/trading/> (Ctrl+F5 pentru reîncărcare completă).

| Funcție | Unde te uiți | Ce ar trebui să vezi |
|---|---|---|
| F5 Probabilitatea minimă | **Oportunități**, coloana „Prob. minimă” | la PRTH ≈ 94–95% (brut) și „net …%” dedesubt; tooltip cu explicația. În **Calculator**: carduri „Probabilitate minimă” și, dacă completezi „Probabilitatea mea de succes (%)”, profitul așteptat |
| F4 Downside automat | clic pe **PRTH** în Oportunități → secțiunea **Downside** | „Automat: $5,83 – estimat automat din închiderea din 2026-09-18”; valoarea ta manuală are prioritate |
| F1 Draft-uri | **Candidați noi** | la candidații cu scor mare, un tabel „Draft automat” cu valori, încredere și fragmente; butonul albastru „Copiază pentru deals_manual.json” doar la tranzacțiile cash |
| F2 Filing-uri noi | **Oportunități** (sub numele companiei) și pagina PRTH → **Filing-uri** | lista filing-urilor PRTH; insigna „filing nou” apare doar când apare un filing nou după prima verificare |
| F3 Calendar | meniul **Calendar** | reperele PRTH: adunarea acționarilor (13.01.2027), outside date (18.12.2027), închiderea estimată |
| F6 Știri pe tranzacție | pagina PRTH → **Știri** | știrile potrivite cu PRTH (poate fi goală dacă nu au apărut știri) |
| F7 Riscuri | **Știri** (filtrul „Risc”), sub numele companiei în Oportunități și pe pagina PRTH | insigne colorate, de exemplu „Investigații / avocați”, „Antitrust / reglementare” |

Valorile extrase automat sunt **de verificat**: compară-le mereu cu documentul din EDGAR (link la fiecare câmp).

## 6. Verifică „Starea sistemului”

1. Meniul **Starea sistemului**.
2. Sunt carduri noi: „Filing-uri tranzacții (F2)”, „Extragere oferte (F1)”, „Downside automat (F4)”,
   „Știri pe tranzacție (F6)”, „Calendar (F3)”. Fiecare trebuie să fie verde (ok) sau galben (avertisment).
3. Un avertisment la „Downside automat” de tipul „Lipsesc cheile Alpaca” înseamnă că secretele Alpaca lipsesc
   sau sunt greșite.
4. În tabelul „Vechimea datelor” apar și fișierele noi (`deal_drafts.json`, `milestones.json` etc.).

## 7. Opțional: zi neafectată pentru PRTH

Dacă vrei ca downside-ul automat să folosească prețul dinaintea propunerii inițiale din noiembrie 2025:
1. GitHub → `data/deals_manual.json` → creionul (Edit).
2. În blocul PRTH, după `"announced_date": "2026-09-21",` adaugă rândul `"unaffected_date": "2025-11-07",`.
3. **Commit changes**. După ~2 minute, pagina PRTH → Downside arată „estimat automat din închiderea din 2025-11-07”.
   Valoarea manuală `downside_price` (5,83) rămâne cea folosită în calcule cât timp este completată; șterge-o
   (pune `null`) dacă vrei să folosești varianta automată.

## Dacă ceva nu merge

- CI roșu după push: trimite-mi mesajul de eroare din pasul care a eșuat.
- Un job nou roșu în Starea sistemului: deschide cardul → „Erori” și trimite-mi textul.
- Poți reveni oricând la versiunea anterioară: GitHub Desktop → **History** → clic dreapta pe commit-ul
  „Etapa 2…” → **Revert changes in commit** → **Push origin**.
