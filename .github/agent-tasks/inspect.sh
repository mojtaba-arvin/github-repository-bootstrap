#!/usr/bin/env bash
set -euo pipefail

printf '%s\n' "Repository inspection"
printf 'Repository: %s\n' "${GITHUB_REPOSITORY:-unknown}"
printf 'Commit: %s\n' "$(git rev-parse HEAD 2>/dev/null || printf 'not-a-git-checkout')"
printf '\nTop-level project files (first 200):\n'
find . -maxdepth 2 -type f ! -path './.git/*' -print | LC_ALL=C sort | sed -n '1,200p'
