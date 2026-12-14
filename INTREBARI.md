# Întrebări pentru proprietar

Proiectul funcționează și fără răspunsuri: pentru fiecare întrebare am aplicat deja varianta
recomandată (marcată ✅). Răspunsurile tale schimbă doar setări sau direcția etapei următoare.

1. **Repository public sau privat?**
   - a) Public + GitHub Pages – cel mai simplu, minute Actions nelimitate; lista ta de tranzacții și
     notele sunt publice.
   - b) Privat + Cloudflare Pages – datele din repository rămân private; ~880 din 2000 de minute/lună;
     site-ul `*.pages.dev` e tot public, dacă nu adaugi Cloudflare Access.
   - c) Privat + Cloudflare Pages + Cloudflare Access – complet privat, câțiva pași în plus.
   - ✅ Recomandare: **a**, dacă nu te deranjează vizibilitatea; altfel **c**.

2. **Stooq cere acum cheie API. Ce sursă de rezervă pentru prețuri vrei?**
   - a) Obții cheia gratuită Stooq (CAPTCHA) și o pui în `STOOQ_API_KEY`.
   - b) Folosești doar Finnhub + Alpaca (două surse gratuite, suficiente pentru verificarea încrucișată).
   - c) Adaug o sursă neoficială fără cheie (ex. endpoint-ul Yahoo) – fragilă și posibil contrară
     termenilor de utilizare.
   - ✅ Recomandare: **b** (Finnhub + Alpaca), plus **a** dacă vrei a treia sursă. Nu recomand **c**.

3. **Câte notificări pe e-mail pentru candidați?**
   - a) Un Issue pe zi cu toți candidații cu scor ≥ 4 (implicit acum).
   - b) Prag mai mare (ex. scor ≥ 7) – mai puține, dar riști să ratezi ceva.
   - c) Fără Issue-uri pentru candidați; doar pentru erori. Candidații rămân vizibili în site.
   - ✅ Recomandare: **a** în prima săptămână, apoi ajustează pragul `issue_min_candidate_score`
     din `config/settings.yaml` după câte fals pozitive vezi.

4. **Impozitul din calculator**
   - a) Simplu: 16% pe tot câștigul (preț + dividende), cum e acum.
   - b) Separat: impozit pe câștigul de capital + reținere la sursă în SUA pe dividende (procent configurabil).
   - ✅ Recomandare: **a** acum (dividendele sunt mici în tranzacțiile cash); **b** dacă urmărești
     tranzacții cu dividende mari. Verifică regulile fiscale exacte cu un specialist.

5. **Frecvența de actualizare**
   - a) La 30 de minute în orele de piață, luni–vineri (acum).
   - b) La 15 minute – doar dacă repository-ul e public (în privat ar depăși 1500 de minute/lună).
   - c) La o oră – consum minim.
   - ✅ Recomandare: **a**.

6. **Runner mai ieftin pentru repository privat (`ubuntu-slim`)?**
   - a) Rămâne `ubuntu-latest` (testat pe scară largă, ~880 min/lună estimat).
   - b) Trec pe `ubuntu-slim` (1 nucleu, cost ~1/3), după ce verifici o rulare manuală.
   - ✅ Recomandare: **a** la început; **b** doar dacă te apropii de limită.

7. **Etapa următoare: extragerea automată a prețului ofertei**
   - a) Întâi reguli (expresii regulate pe „$X.XX per share in cash”) – gratuit, transparent,
     populează `deals.json` cu status `pending` pentru confirmare manuală.
   - b) Direct analiză cu AI (cere un API, posibil plătit).
   - c) Rămâne manual.
   - ✅ Recomandare: **a**, apoi AI doar pentru cazurile ambigue.

8. **Ce faci cu amendamentele (`S-4/A`, `DEFM14A/A`, `SC TO-T/A`)?**
   - a) Ignorate (acum) – mai puțin zgomot.
   - b) Incluse – utile pentru urmărirea schimbărilor de preț (ex. ofertă mărită).
   - ✅ Recomandare: **a** acum; **b** în etapa următoare, legat de tranzacțiile deja urmărite.

## Etapa 2 (F1–F7)

9. **Pragul pentru extragerea automată (F1)**
   - a) Scor ≥ 6 (acum) – cele mai multe tranzacții reale, câteva fals pozitive.
   - b) Scor ≥ 8 – mai puține descărcări, risc de a rata anunțuri formulate neobișnuit.
   - ✅ Recomandare: **a** în primele două săptămâni, apoi ajustezi `extraction.min_candidate_score`.

10. **Impozitul în probabilitatea minimă (F5)**
    - a) Doar pe câștig, pierderea nu e deductibilă (acum).
    - b) Și pierderea se reduce (dacă îți poți compensa pierderile fiscal).
    - ✅ Recomandare: **a**; schimbă în **b** doar după ce verifici regulile cu un specialist.

11. **Statusul propus în blocul copiat (F1)**
    - a) `pending` (acum) – te obligă să confirmi manual trecerea în `active`.
    - b) `active` – un pas mai puțin.
    - ✅ Recomandare: **a**.

12. **PRTH – ce zi neafectată folosești pentru downside (F4)?**
    - a) Fără `unaffected_date`: închiderea din 18.09.2026 (5,83 $, ultima zi dinaintea anunțului) – coincide cu
      valoarea manuală actuală.
    - b) `"unaffected_date": "2025-11-07"`: închiderea dinaintea propunerii inițiale (4,87 $) – un downside mai
      prudent, pentru că prețul a urcat după propunere.
    - ✅ Recomandare: **b** pentru prudență; păstrează valoarea manuală dacă ai alt motiv.
