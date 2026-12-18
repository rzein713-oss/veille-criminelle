#!/usr/bin/env bash
# Publie les données (data/) si elles ont changé; si le site a été modifié entre-temps, intègre ces changements et réessaie.
set -u
message="$1"
if [ -z "$(git status --porcelain -- data)" ]; then
  echo "Rien de nouveau."
  exit 0
fi
git config user.name "veille-bot"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add -A data
git commit -q -m "$message"
for n in 1 2 3 4; do
  git push && exit 0
  sleep $((n*15))
  git pull --rebase -X theirs || { git rebase --abort; exit 1; }
done
exit 1
