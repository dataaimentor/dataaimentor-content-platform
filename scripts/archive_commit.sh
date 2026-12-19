#!/usr/bin/env bash
# Archive commit that cannot die with exit 128 ("cannot pull with
# rebase: You have unstaged changes"): stage EVERYTHING first (the
# song workflow staged only output/+data/, leaving generated state
# unstaged), commit, rebase with JSON-conflict merge, push w/ retry.
set -euo pipefail
msg="${1:-chore: archive run [skip ci]}"
git config user.name "github-actions[bot]"
git config user.email "github-actions[bot]@users.noreply.github.com"
git add -A
if git diff --cached --quiet; then echo "No archive changes."; exit 0; fi
git commit -m "$msg"
for i in 1 2 3; do
  if git pull --rebase origin main; then
    git push origin main && exit 0
  else
    mapfile -t conflicts < <(git diff --name-only --diff-filter=U)
    if [ ${#conflicts[@]} -gt 0 ]; then
      PYTHONPATH=src python scripts/merge_concurrent_json.py "${conflicts[@]}" || true
      git add -- "${conflicts[@]}"
      GIT_EDITOR=true git rebase --continue || git rebase --abort
    else
      git rebase --abort || true
    fi
  fi
  sleep $((i * 5))
done
echo "::warning::archive push failed after retries (media artifact retained)"
exit 0
