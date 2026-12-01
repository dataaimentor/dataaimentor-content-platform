#!/usr/bin/env bash
set -euo pipefail

MESSAGE="${1:-chore: persist content platform state}"
git config user.name "dataaimentor-bot"
git config user.email "dataaimentor-bot@users.noreply.github.com"

# Include the complete current-run registry and archive state. No cleanup or
# deletion of historical assets is performed by this persistence operation.
git add -A -- data/registry/ archive/
# Generated media extensions are ignored by Git in some local configurations;
# force-add only files inside the archive tree so they are versioned with metadata.
find archive -type f \\( -name "*.mp4" -o -name "*.mov" -o -name "*.png" -o -name "*.jpg" -o -name "*.jpeg" -o -name "*.pdf" -o -name "*.mp3" -o -name "*.wav" \\) -print0 | xargs -0 -r git add -f --
if git diff --cached --quiet; then
  echo "No registry/archive state changes to persist."
  exit 0
fi

git commit -m "$MESSAGE"

STASH_CREATED=false
if ! git diff --quiet || [ -n "$(git ls-files --others --exclude-standard)" ]; then
  git stash push --include-untracked -m "workflow-persistence-temporaries"
  STASH_CREATED=true
fi

restore_stash() {
  if [ "$STASH_CREATED" = true ]; then
    git stash pop || {
      echo "::error::Could not restore temporary workflow files after persistence."
      return 1
    }
    STASH_CREATED=false
  fi
}

for attempt in 1 2 3 4 5; do
  git fetch origin main
  if ! git rebase origin/main; then
    if python scripts/resolve_json_merge_conflicts.py && [ -z "$(git diff --name-only --diff-filter=U)" ]; then
      GIT_EDITOR=true git rebase --continue || {
        git rebase --abort || true
        if [ "$attempt" -lt 5 ]; then continue; fi
        break
      }
    else
      git rebase --abort || true
      if [ "$attempt" -lt 5 ]; then
        echo "Non-JSON or unresolvable conflict; retrying after fetching main ($attempt/5)."
        continue
      fi
      break
    fi
  fi
  if git push origin HEAD:main; then
    restore_stash
    echo "Persisted workflow state to main."
    exit 0
  fi
  git rebase --abort || true
  if [ "$attempt" -lt 5 ]; then
    echo "main advanced during push; retrying ($attempt/5)."
  fi
done

restore_stash || true
echo "::error::Could not persist workflow state after five attempts."
exit 1
