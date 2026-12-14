# Pașii pentru tine (proprietarul)

Urmează pașii în ordine. Durează aproximativ 30–45 de minute. Nu ai nevoie de card bancar
pentru nimic din ce e mai jos și nu se face nicio tranzacție la bursă.

---

## 0. Decide: repository public sau privat?

- **Public** (recomandat dacă nu te deranjează ca lista de tranzacții urmărite să fie vizibilă):
  site pe **GitHub Pages**, minute GitHub Actions nelimitate. Urmezi pasul 7A.
- **Privat**: site pe **Cloudflare Pages** (pasul 7B). Atenție: site-ul `*.pages.dev` este tot
  **public** dacă nu activezi protecția Cloudflare Access.

## 1. Creează contul GitHub

1. Mergi la <https://github.com/signup> și creează contul (gratuit).
2. Confirmă adresa de e-mail. Pe ea vei primi notificările despre Issue-uri.
3. Recomandat: activează autentificarea în doi pași (Settings → Password and authentication).

## 2. Creează repository-ul

1. Mergi la <https://github.com/new>.
2. „Repository name”: de exemplu `merger-arb-site`.
3. Alege **Public** sau **Private** (vezi pasul 0).
4. **Nu** bifa „Add a README”, „.gitignore” sau „license” (le ai deja în arhivă).
5. Apasă **Create repository**.

## 3. Încarcă arhiva

Dezarhivează `merger-arb-site.zip` pe calculator. Vei avea un folder `merger-arb-site/`.

**Varianta A – GitHub Desktop (cea mai sigură, fără linie de comandă)**
1. Instalează <https://desktop.github.com/> și autentifică-te.
2. File → Clone repository → alege repository-ul creat → clonează-l într-un folder.
3. Copiază **tot conținutul** folderului `merger-arb-site/` (inclusiv folderul ascuns `.github`
   și fișierele `.gitignore`, `.env.example`) în folderul clonat.
   Pe macOS, apasă Cmd+Shift+. în Finder ca să vezi fișierele ascunse; pe Windows, View → Hidden items.
4. În GitHub Desktop: scrie un mesaj (ex. „Proiect inițial”) → **Commit to main** → **Push origin**.

**Varianta B – linie de comandă (git)**
```bash
cd merger-arb-site
git init -b main
git add -A
git commit -m "Proiect inițial"
git remote add origin https://github.com/NUMELE-TAU/merger-arb-site.git
git push -u origin main
```

**Varianta C – încărcare din browser** („uploading an existing file” pe pagina repository-ului):
funcționează, dar unele sisteme nu trag folderele ascunse. După încărcare **verifică** că există
`.github/workflows/ingest.yml` în repository. Dacă lipsește, folosește varianta A sau B.

## 4. Obține cheile gratuite pentru prețuri (cel puțin una)

**Finnhub (recomandat, cel mai simplu)**
1. <https://finnhub.io/register> → creează cont.
2. În dashboard copiază **API key**.

**Alpaca (opțional, a doua sursă pentru verificarea încrucișată)**
1. <https://app.alpaca.markets/signup> → creează cont (contul „Paper Trading” e suficient; nu
   depui bani și nu tranzacționezi nimic).
2. În dashboard, secțiunea **API Keys** → **Generate New Keys** → copiază *Key ID* și *Secret Key*
   (secretul se afișează o singură dată).

**Stooq (opțional, rezervă)**
1. Deschide <https://stooq.com/q/d/?s=aapl.us&get_apikey>, completează codul CAPTCHA.
2. Copiază valoarea parametrului `apikey` din linkul de descărcare CSV afișat jos.

## 5. Adaugă secretele în GitHub

În repository: **Settings → Secrets and variables → Actions → New repository secret**
(documentație: <https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets>).

| Nume (exact) | Valoare | Obligatoriu |
|---|---|---|
| `SEC_USER_AGENT` | numele tău și un e-mail real, ex. `Ion Ionescu ion.ionescu@gmail.com` | **da** |
| `FINNHUB_API_KEY` | cheia Finnhub | recomandat |
| `ALPACA_KEY_ID` | Key ID Alpaca | opțional |
| `ALPACA_SECRET` | Secret Key Alpaca | opțional |
| `STOOQ_API_KEY` | cheia Stooq | opțional |
| `NTFY_TOPIC` | un nume lung, greu de ghicit, ex. `marb-7f3k9q2x` | opțional |

Nu pune ghilimele în jurul valorilor. SEC cere un User-Agent cu date de contact reale; altfel
jobul EDGAR refuză să pornească.

## 6. Activează GitHub Actions și permisiunile

1. Deschide tab-ul **Actions**. Dacă apare un buton de tipul „I understand my workflows, go ahead
   and enable them”, apasă-l.
2. **Settings → Actions → General → Workflow permissions**: alege **Read and write permissions**
   și salvează (workflow-urile cer explicit doar ce le trebuie, dar această setare evită blocaje).

## 7A. Publicare pe GitHub Pages (repository public)

1. **Settings → Pages → Build and deployment → Source: GitHub Actions**
   (documentație: <https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site>).
2. Tab-ul **Actions** → workflow-ul **Publicare GitHub Pages** → **Run workflow**.
3. După ~1 minut, adresa apare în Settings → Pages: `https://NUMELE-TAU.github.io/merger-arb-site/`.

## 7B. Publicare pe Cloudflare Pages (repository privat)

1. Creează cont gratuit: <https://dash.cloudflare.com/sign-up>.
2. În dashboard: **Workers & Pages → Create → Pages → Connect to Git** și autorizează aplicația
   Cloudflare pe GitHub doar pentru acest repository
   (documentație: <https://developers.cloudflare.com/pages/configuration/git-integration/github-integration/>).
3. Setări build:
   - Production branch: `main`
   - Framework preset: **None**
   - Build command: `bash scripts/build_site.sh`
   - Build output directory: `_site`
4. **Save and Deploy**. Adresa va fi de forma `https://merger-arb-site.pages.dev`.
5. Recomandat, ca să nu consumi build-uri inutil: în setările proiectului, **Build watch paths** →
   include doar `site/*`, `data/*`, `scripts/build_site.sh`.
6. Opțional, ca site-ul să fie privat: Cloudflare **Zero Trust → Access → Applications** → adaugă
   domeniul `*.pages.dev` al proiectului și permite doar adresa ta de e-mail (plan gratuit).
7. Deschide `site/js/config.js` din repository și completează `repo: "NUMELE-TAU/merger-arb-site"`
   (pentru linkurile „Editează în GitHub”). Pe GitHub Pages se detectează automat.

Workflow-ul „Publicare GitHub Pages” se sare singur în repository-urile private, deci nu consumă minute.

## 8. Prima rulare manuală și verificarea

1. **Actions → Ingestie date → Run workflow**:
   - `steps`: lasă `all`
   - `backfill_days`: `7` (prima dată; durează ~5–10 minute)
   - `test_tickers`: bifează (descarcă prețuri pentru AAPL, MSFT, JNJ, KO, PEP, XOM, PFE, DIS, INTC, CSCO)
2. Așteaptă bifa verde. Deschide rularea și citește „Rezumat” la final:
   fiecare job trebuie să fie `ok` sau `warning`.
3. Verifică în tab-ul **Code** că a apărut un commit „chore(data): actualizare automată [skip ci]”.
4. **Actions → Întreținere → Run workflow** (verifică feed-urile RSS și le dezactivează pe cele moarte).
5. Deschide site-ul → **Starea sistemului**: joburile apar cu ora ultimei rulări; bannerul galben
   „DATE DEMO” nu mai trebuie să apară.
6. Dacă un job e roșu, citește mesajul din „Starea sistemului” și tabelul de depanare din README.md.

De acum, ingestia rulează singură la fiecare 30 de minute, luni–vineri, în orele de piață americane.

## 9. Cum adaugi o tranzacție în `deals_manual.json`

1. În site, pagina **Candidați noi**, găsește filing-ul. Pentru candidații cu scor mare apare un
   **draft automat**: prețul, tipul contraprestației, cumpărătorul și datele, fiecare cu fragmentul din
   document și nivelul de încredere. Citește lista **„De verificat”** și deschide documentul în EDGAR.
2. Apasă **Copiază pentru deals_manual.json** (apare doar la tranzacțiile 100% cash). Fără draft, butonul
   „Copiază șablon gol” copiază un bloc de completat.
3. În GitHub, deschide `data/deals_manual.json` → iconița creion (**Edit this file**).
4. Lipește intrarea în lista `"deals"`. Între două intrări pune virgulă. Exemplu cu o intrare:
   ```json
   {
     "schema_version": 1,
     "deals": [
       {
         "id": "ABCD-2026-12",
         "target_ticker": "ABCD",
         "target_name": "Exemplu Țintă Inc.",
         "acquirer_name": "Exemplu Cumpărător Corp.",
         "offer_price_cash": 27.00,
         "expected_dividends": 0,
         "downside_price": 18.50,
         "announced_date": "2026-12-10",
         "expected_close_date": "2027-04-30",
         "status": "active",
         "filing_url": "https://www.sec.gov/Archives/edgar/data/...-index.htm",
         "notes": ""
       }
     ]
   }
   ```
5. Înlocuiește tot ce e `null`, `COMPLETEAZĂ`, `0` sau `AAAA-LL-ZZ` și verifică fiecare valoare. Prețul se scrie cu
   punct (`27.50`). Draft-ul propune `"status": "pending"`; schimbă-l în `"active"` după ce ai verificat.
6. **Commit changes**. În ~1–2 minute, workflow-ul de ingestie pornește automat (doar prețuri + alerte)
   și tranzacția apare în pagina **Oportunități** cu spread-ul calculat.
7. Când tranzacția se încheie sau e anulată, schimbă `"status"` în `"closed"` sau `"terminated"`.

Dacă o intrare e invalidă (ex. preț 0, dată greșită), e ignorată și apare o alertă „intrare invalidă”.
Schema completă: `data/README.md`.

## 10. Notificări

- **E-mail prin GitHub Issues**: implicit ești „Watching” pe propriul repository. Verifică la
  <https://github.com/settings/notifications> că e bifat „Email” pentru Watching/Participating.
  Primești un Issue pe zi cu candidații noi, un Issue pe zi „Tranzacții urmărite – de verificat” (amendamente,
  preț/dată diferită, termen depășit, risc mare în știri) și un Issue când un job eșuează de 3 ori la rând.
  Închide Issue-urile după ce le-ai citit.
- **ntfy (opțional)**: instalează aplicația ntfy (<https://ntfy.sh>), abonează-te la același nume
  pe care l-ai pus în secretul `NTFY_TOPIC`. Oricine știe numele poate citi notificările, de aceea
  alege unul greu de ghicit.

## 11. Câmpuri opționale noi în `deals_manual.json`

Le adaugi doar dacă vrei; intrările vechi rămân valide fără ele.
- `"unaffected_date": "2025-11-07"` – ultima zi de tranzacționare „neafectată” (ex. înainte de o propunere
  inițială). Downside-ul automat folosește atunci închiderea din acea zi.
- `"milestones": [{"date": "2027-01-10", "type": "regulatory", "label": "Aprobare licențe"}]` – repere proprii
  în Calendar. Tipuri: `shareholder_meeting`, `hsr_expiry`, `second_request`, `outside_date`,
  `tender_expiry`, `expected_close`, `regulatory`, `other`.
- `"aliases": ["Priority Tech"]` – alte nume ale companiei, pentru potrivirea știrilor.

Atenție la virgule: între câmpuri pune virgulă, după ultimul câmp nu. O intrare invalidă este ignorată și
apare o alertă „intrare invalidă”.

## 12. Întreținere

- Nimic de făcut zilnic. O dată pe săptămână uită-te la **Starea sistemului**.
- Dacă repository-ul e public și nu are activitate 60 de zile, GitHub poate dezactiva cron-urile;
  commit-urile automate ar trebui să mențină activitatea, dar dacă vezi un banner în tab-ul Actions,
  reactivează workflow-ul.
- Pentru a schimba cuvintele-cheie sau pragurile: `config/settings.yaml` (inclusiv `extraction`,
  `deal_filings`, `deal_news` și etichetele de risc `risk_tags`).
- Pagina **Calendar** arată reperele; pagina unei tranzacții (clic pe ticker în Oportunități) arată
  downside-ul automat, extragerile, filing-urile, reperele și știrile.
