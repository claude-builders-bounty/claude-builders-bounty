#!/usr/bin/env bash
set -eu
for py in python3 python; do
  if "$py" -c 'import sys; assert sys.version_info >= (3,8)' 2>/dev/null; then
    exec "$py" "$(dirname "$0")/changelog.py" "$@"
  fi
done
echo "Python 3.8+ required" >&2
exit 1
