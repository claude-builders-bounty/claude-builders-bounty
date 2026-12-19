#!/usr/bin/env bash
#
# changelog.sh — Generate a structured CHANGELOG.md from git history.
#
# Usage: bash changelog.sh [output_file]
#
# Default output: CHANGELOG.md
#
# Part of the Claude Builders Bounty ($50).
# https://github.com/claude-builders-bounty/claude-builders-bounty/issues/1

set -euo pipefail

OUTPUT="${1:-CHANGELOG.md}"

# Derive GitHub repo URL from remote
REMOTE_URL="$(git remote get-url origin 2>/dev/null || true)"
REMOTE_URL="${REMOTE_URL%.git}"
if [[ "${REMOTE_URL}" =~ ^git@ ]]; then
    # Convert SSH URL to HTTPS
    REMOTE_URL="https://github.com/${REMOTE_URL#git@github.com:}"
elif [[ "${REMOTE_URL}" =~ ^https://github.com/ ]]; then
    : # Already HTTPS
elif [[ "${REMOTE_URL}" =~ ^git:// ]]; then
    REMOTE_URL="https://${REMOTE_URL#git://}"
else
    REMOTE_URL=""
fi

# Find the most recent tag
LAST_TAG="$(git describe --tags --abbrev=0 2>/dev/null || true)"

if [[ -z "${LAST_TAG}" ]]; then
    # No tags — use the first commit as the baseline
    COMMITS="$(git log --pretty=format:'%H|%s' --max-count=1 --reverse 2>/dev/null || true)"
    TAG_NAME="Initial release"
    TAG_DATE=""
else
    COMMITS="$(git log --pretty=format:'%H|%s' "${LAST_TAG}..HEAD" 2>/dev/null || true)"
    TAG_NAME="${LAST_TAG}"
    TAG_DATE="$(git log -1 --format='%ad' --date=short "${LAST_TAG}" 2>/dev/null || true)"
fi

# Categorize a commit message
categorize() {
    local msg="$1"
    local lower
    lower="$(echo "${msg}" | tr '[:upper:]' '[:lower:]')"

    if echo "${lower}" | grep -qE '\b(feat|add|new|create|implement|introduce)\b'; then
        echo "Added"
    elif echo "${lower}" | grep -qE '\b(fix|bug|patch|resolve|correct)\b'; then
        echo "Fixed"
    elif echo "${lower}" | grep -qE '\b(remove|delete|drop|eliminate|unset)\b'; then
        echo "Removed"
    else
        echo "Changed"
    fi
}

# Build sections
ADDED=""
FIXED=""
CHANGED=""
REMOVED=""

if [[ -n "${COMMITS}" ]]; then
    while IFS='|' read -r hash subject; do
        [[ -z "${hash}" ]] && continue
        category="$(categorize "${subject}")"
        short_hash="${hash:0:7}"
        if [[ -n "${REMOTE_URL}" ]]; then
            link="${REMOTE_URL}/commit/${hash}"
            entry="- ${subject} ([\`${short_hash}\`](${link}))"
        else
            entry="- ${subject} (\`${short_hash}\`)"
        fi

        case "${category}" in
            Added)    ADDED="${ADDED}\n${entry}" ;;
            Fixed)    FIXED="${FIXED}\n${entry}" ;;
            Changed)  CHANGED="${CHANGED}\n${entry}" ;;
            Removed)  REMOVED="${REMOVED}\n${entry}" ;;
        esac
    done <<< "${COMMITS}"
fi

# Section header
if [[ -z "${LAST_TAG}" ]]; then
    SECTION="## [Unreleased]"
else
    SECTION="## [${TAG_NAME}]"
    if [[ -n "${TAG_DATE}" ]]; then
        SECTION="${SECTION} - ${TAG_DATE}"
    fi
fi

# Write CHANGELOG
{
    echo "# Changelog"
    echo ""
    echo "All notable changes to this project will be documented in this file."
    echo ""
    echo "The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),"
    echo "and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html)."
    echo ""
    echo "${SECTION}"
    echo ""

    if [[ -n "${ADDED}" ]]; then
        echo "### Added"
        echo -e "${ADDED}"
        echo ""
    fi
    if [[ -n "${FIXED}" ]]; then
        echo "### Fixed"
        echo -e "${FIXED}"
        echo ""
    fi
    if [[ -n "${CHANGED}" ]]; then
        echo "### Changed"
        echo -e "${CHANGED}"
        echo ""
    fi
    if [[ -n "${REMOVED}" ]]; then
        echo "### Removed"
        echo -e "${REMOVED}"
        echo ""
    fi
} > "${OUTPUT}"

echo "CHANGELOG written to ${OUTPUT}"