#!/bin/sh
# Run the tests, then commit everything and push: ./sync.sh "what changed"
cd "$(dirname "$0")" || exit 1
PY=.venv/bin/python; [ -x "$PY" ] || PY=python3
"$PY" tests/test_classify.py || { echo "classification tests failed, not syncing"; exit 1; }
git add -A
git diff --cached --quiet && { echo "nothing to commit"; git push -q 2>/dev/null; exit 0; }
git commit -q -m "${1:-update}" && git push -q && echo "synced"
