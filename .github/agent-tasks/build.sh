#!/usr/bin/env bash
set -euo pipefail

if [[ -f go.mod ]]; then
  go build ./...
elif [[ -f Cargo.toml ]]; then
  if [[ -f Cargo.lock ]]; then cargo build --locked; else cargo build; fi
elif [[ -f package.json ]] && node -e "const p=require('./package.json'); process.exit(p.scripts && p.scripts.build ? 0 : 1)"; then
  npm run build
elif [[ -f pyproject.toml ]] && python3 -c "import build" >/dev/null 2>&1; then
  python3 -m build --no-isolation
else
  echo "UNSUPPORTED: no recognized build entry point or preinstalled build backend is present; refusing to report a false green build." >&2
  exit 2
fi
