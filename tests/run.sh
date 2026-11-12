#!/bin/bash
# Run every test: Python unittest, node --test, and shell tests.
set -e
cd "$(dirname "$0")/.."
python3 -m unittest discover -s tests
node --test tests/*.test.js
for t in tests/test_*.sh; do [ -e "$t" ] && bash "$t"; done
echo "ALL TESTS PASSED"
