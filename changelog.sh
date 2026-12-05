#!/usr/bin/env bash
# changelog.sh - generate a structured CHANGELOG.md from git history.
set -euo pipefail
OUT="${1:-CHANGELOG.md}"
LAST_TAG="$(git describe --tags --abbrev=0 2>/dev/null || true)"
if [ -n "${LAST_TAG}" ]; then RANGE="${LAST_TAG}..HEAD"; else RANGE="HEAD"; LAST_TAG="(none)"; fi
COMMITS="$(git log ${RANGE} --pretty=format:'%s' 2>/dev/null || true)"
added=""; fixed=""; changed=""; removed=""
while IFS= read -r line; do
  [ -z "${line}" ] && continue
  case "${line}" in
    feat*|add:*)        added="${added}- ${line}
" ;;
    fix*|bug:*)         fixed="${fixed}- ${line}
" ;;
    remove*|drop:*)     removed="${removed}- ${line}
" ;;
    *)                  changed="${changed}- ${line}
" ;;
  esac
done <<< "${COMMITS}"
VERSION="$(git describe --tags --abbrev=0 2>/dev/null || echo 'Unreleased')"
DATE="$(date +%Y-%m-%d)"
{
  echo "# Changelog"; echo ""
  echo "## [${VERSION}] - ${DATE}"; echo ""
  [ -n "${added}" ]   && { echo "### Added";   printf '%b' "${added}";   echo ""; }
  [ -n "${fixed}" ]   && { echo "### Fixed";   printf '%b' "${fixed}";   echo ""; }
  [ -n "${changed}" ] && { echo "### Changed"; printf '%b' "${changed}"; echo ""; }
  [ -n "${removed}" ] && { echo "### Removed"; printf '%b' "${removed}"; echo ""; }
} > "${OUT}"
echo "CHANGELOG written to ${OUT}"
