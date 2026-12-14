# Lista fișierelor din actualizare (etapa 2, F1–F7)

Arhiva `merger-arb-site-update.zip` conține DOAR fișierele de mai jos, cu căile originale.
**Nu conține** fișierele de date reale din `data/` (în special `data/deals_manual.json`), care rămân neatinse.
Fișierele de date noi se creează automat la prima rulare.

## Fișiere noi

- `site/calendar.html` – pagina Calendar (F3)
- `site/demo/deal_drafts.json`
- `site/demo/deal_filings_state.json`
- `site/demo/deal_news.json`
- `site/demo/downside_auto.json`
- `site/demo/milestones.json`
- `site/js/calendar.js` – logica paginii Calendar
- `site/js/deal.js` – logica paginii de detaliu
- `site/tranzactie.html` – pagina de detaliu tranzactie.html#TICKER
- `src/common/risk.py` – F7: etichete de risc pe cuvinte-cheie
- `src/ingest/deal_filings.py` – F2: filing-uri noi/amendamente pentru tranzacțiile urmărite
- `src/ingest/deal_news.py` – F6: știri potrivite pe tranzacție
- `src/ingest/downside.py` – F4: downside automat din barele zilnice Alpaca
- `src/ingest/drafts.py` – F1: jobul de draft-uri (descărcare o singură dată, plafoane, comparație cu deals_manual)
- `src/ingest/extract.py` – F1+F3: reguli de extragere (preț, contraprestație, date, cumpărător, repere)
- `src/ingest/milestones.py` – F3: calendarul de repere
- `tests/fixtures/prth_defm14a.txt` – fixture PRTH (fraze reale scurte + fraze sintetice marcate [S])
- `tests/fixtures/prth_submissions.json` – fixture: lista de filing-uri PRTH (simulată)
- `tests/test_deal_pipeline.py` – teste F1/F2/F3 cap-coadă
- `tests/test_downside.py` – teste F4
- `tests/test_extract.py` – teste F1/F3 (reguli)
- `tests/test_news_risk.py` – teste F6/F7 (inclusiv fals-pozitive)
- `LISTA_FISIERE.md` – acest fișier
- `PASI_ACTUALIZARE.md` – pașii de actualizare

## Fișiere modificate

- `.github/workflows/ingest.yml` – pașii impliciți „all”; la editarea deals_manual.json rulează „deals” (acțiuni neschimbate)
- `DECIZII.md`
- `INTREBARI.md`
- `PASI_PENTRU_MINE.md`
- `RAPORT.md`
- `README.md`
- `config/settings.yaml` – secțiuni noi: breakeven, extraction, deal_filings, deal_news, risk_tags
- `data/README.md`
- `pyproject.toml` – ruff: lungimea liniilor ignorată doar pentru extract.py (expresii regulate)
- `scripts/build_site.sh` – publică și fișierele de date noi
- `scripts/gen_cases.py` – cazuri de paritate F5
- `scripts/init_data.py` – creează automat fișierele de date noi
- `scripts/make_demo_data.py` – date DEMO pentru funcțiile noi
- `scripts/run_pipeline.py` – pași noi + aliasurile all/deals
- `site/alerte.html`
- `site/calculator.html`
- `site/candidati.html`
- `site/css/style.css`
- `site/demo/news.json`
- `site/index.html`
- `site/js/alerts.js`
- `site/js/calc.js` – F5: breakEven() (aceleași formule)
- `site/js/calculator-page.js`
- `site/js/candidates.js`
- `site/js/common.js`
- `site/js/config.js`
- `site/js/news.js`
- `site/js/opportunities.js`
- `site/js/status.js`
- `site/stiri.html`
- `src/common/alerts.py` – alerte noi (filing nou, preț/dată diferită, finalizare, risc mare)
- `src/common/config.py` – valori implicite pentru secțiunile noi
- `src/common/deals.py` – câmpuri opționale noi: unaffected_date, milestones, aliases
- `src/common/notify.py` – Issue zilnic „Tranzacții urmărite – de verificat”
- `src/finance/calculator.py` – F5: funcția breakeven()
- `src/ingest/edgar.py` – diagnostic: codul HTTP al indexului zilnic
- `src/ingest/news.py` – F7: etichete de risc pe fiecare știre
- `tests/cases.json` – cazuri noi break-even (Python = JS)
- `tests/js/test_calc.js`
- `tests/test_calculator.py`
- `tests/test_site_and_repo.py` – testul „fișiere goale” înlocuit cu testul de schemă; pagini noi

## Fișiere șterse sau redenumite

Niciunul. (Testul `_test_initial_data_files_exist_and_are_empty` din `tests/test_site_and_repo.py` a fost
înlocuit în același fișier cu `test_data_files_schema`.)

## Fișiere de date create automat la prima rulare (NU sunt în arhivă)

- `data/deal_drafts.json`, `data/deal_filings_state.json`, `data/downside_auto.json`, `data/milestones.json`,
  `data/deal_news.json`
- `data/cache/docs/` (local, ignorat de git)
