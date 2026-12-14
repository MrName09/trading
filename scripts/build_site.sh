#!/usr/bin/env bash
# Construiește folderul _site/ pentru publicare (GitHub Pages sau Cloudflare Pages).
# Nu există pas de compilare: copiem site/ și fișierele de date publice în _site/data/.
set -euo pipefail
cd "$(dirname "$0")/.."

rm -rf _site
mkdir -p _site/data/prices
cp -R site/. _site/
for f in candidates.json deals.json deals_manual.json prices_latest.json news.json alerts.json job_runs.json \
         deal_drafts.json deal_filings_state.json downside_auto.json milestones.json deal_news.json; do
  if [ -f "data/$f" ]; then cp "data/$f" "_site/data/$f"; fi
done
# Istoricul de prețuri (CSV) – util pentru grafice ulterioare
if compgen -G "data/prices/*.csv" > /dev/null; then cp data/prices/*.csv _site/data/prices/; fi
# NU se publică: edgar_state.json (intern), cache/ (fișierul SEC de tickere)
touch _site/.nojekyll
echo "Site construit în _site/ ($(find _site -type f | wc -l) fișiere)"
