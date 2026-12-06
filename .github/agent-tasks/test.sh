#!/usr/bin/env bash
set -euo pipefail

if [[ -d tests ]] && find tests -type f \( -name 'test_*.py' -o -name '*_test.py' \) -print -quit | grep -q .; then
  python3 -m unittest discover -s tests -v
elif [[ -f go.mod ]]; then
  go test ./...
elif [[ -f Cargo.toml ]]; then
  if [[ -f Cargo.lock ]]; then cargo test --locked; else cargo test; fi
elif [[ -f package.json ]] && node -e "const p=require('./package.json'); process.exit(p.scripts && p.scripts.test ? 0 : 1)"; then
  npm test
else
  echo "UNSUPPORTED: no recognized test entry point is present; refusing to report a false green test run." >&2
  exit 2
fi
