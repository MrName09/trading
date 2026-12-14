#!/usr/bin/env bash
# Comite modificările din data/ (și opțional config/) și le împinge, cu reîncercare la conflict.
# Folosit de workflow-uri. Mesajul conține [skip ci] ca să nu declanșeze CI.
set -euo pipefail

MESSAGE="${1:-chore(data): actualizare automată [skip ci]}"
PATHS="${2:-data}"

git config user.name  "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"

# shellcheck disable=SC2086
git add -A $PATHS
if git diff --cached --quiet; then
  echo "Nicio modificare de comis."
  exit 0
fi
git commit -m "$MESSAGE"

for attempt in 1 2 3 4 5; do
  if git push; then
    echo "Push reușit (încercarea $attempt)."
    exit 0
  fi
  echo "Push respins (încercarea $attempt); sincronizez cu remote și reîncerc..."
  sleep $((attempt * 5))
  # Rebase: proprietarul editează doar deals_manual.json/config, botul doar fișierele generate,
  # deci conflictele reale sunt rare. La conflict, păstrăm versiunea botului pentru fișierele generate.
  if ! git pull --rebase; then
    git rebase --abort || true
    git pull --rebase -X theirs || { echo "Rebase imposibil"; exit 1; }
  fi
done
echo "Push eșuat după 5 încercări."
exit 1
