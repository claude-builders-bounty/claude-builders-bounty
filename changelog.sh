#!/usr/bin/env bash
# changelog.sh - Generate CHANGELOG.md from git history
# Usage: ./changelog.sh [--since TAG] [--output FILE] [--dry-run]

set -euo pipefail

VERSION="1.0.0"
SCRIPT_NAME="$(basename "$0")"

SINCE_TAG=""
OUTPUT_FILE="CHANGELOG.md"
DRY_RUN=false

if [[ -t 1 ]]; then
    RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; BLUE='\033[0;34m'; NC='\033[0m'
else
    RED=''; GREEN=''; YELLOW=''; BLUE=''; NC=''
fi

log_info()  { echo -e "${BLUE}[INFO]${NC} $*"; }
log_warn()  { echo -e "${YELLOW}[WARN]${NC} $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*" >&2; }
log_ok()    { echo -e "${GREEN}[OK]${NC} $*"; }

usage() {
    cat <<EOF
$SCRIPT_NAME v$VERSION - Generate CHANGELOG.md from git history

USAGE:
    $SCRIPT_NAME [OPTIONS]

OPTIONS:
    --since TAG       Start from this tag (default: latest tag)
    --output FILE     Write to FILE instead of CHANGELOG.md
    --dry-run         Print to stdout only
    -h, --help        Show this help
    -v, --version     Show version
EOF
    exit 0
}

version() { echo "$SCRIPT_NAME v$VERSION"; exit 0; }

while [[ $# -gt 0 ]]; do
    case $1 in
        --since) SINCE_TAG="${2:-}"; shift 2 ;;
        --output|-o) OUTPUT_FILE="${2:-}"; shift 2 ;;
        --dry-run) DRY_RUN=true; shift ;;
        -h|--help) usage ;;
        -v|--version) version ;;
        *) log_error "Unknown option: $1"; usage ;;
    esac
done

if ! git rev-parse --git-dir >/dev/null 2>&1; then
    log_error "Not a git repository"; exit 1
fi

if [[ -z "$SINCE_TAG" ]]; then
    SINCE_TAG=$(git describe --tags --abbrev=0 2>/dev/null || echo "")
    if [[ -z "$SINCE_TAG" ]]; then
        log_warn "No tags found, using full history"; SINCE_ARG=""
    else
        log_info "Using latest tag: $SINCE_TAG"; SINCE_ARG="${SINCE_TAG}..HEAD"
    fi
else
    if ! git rev-parse "$SINCE_TAG" >/dev/null 2>&1; then
        log_error "Tag '$SINCE_TAG' not found"; exit 1
    fi
    log_info "Using specified tag: $SINCE_TAG"; SINCE_ARG="${SINCE_TAG}..HEAD"
fi

log_info "Fetching commits..."
COMMITS=$(git log $SINCE_ARG --pretty=format:"%H|%s|%b" --reverse 2>/dev/null || echo "")

if [[ -z "$COMMITS" ]]; then
    log_warn "No commits found in range"
    HEADER="# Changelog\n\nAll notable changes to this project will be documented in this file.\n\nThe format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),\nand this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).\n"
    if [[ "$DRY_RUN" == true ]]; then echo -e "$HEADER"; else echo -e "$HEADER" > "$OUTPUT_FILE"; log_ok "Created empty $OUTPUT_FILE"; fi
    exit 0
fi

declare -a ADDED=() FIXED=() CHANGED=() REMOVED=()
has_substantive=false

while IFS='|' read -r hash subject body; do
    [[ -z "$hash" ]] && continue
    breaking=false
    [[ "$body" == *"BREAKING CHANGE"* ]] || [[ "$subject" == *"!"* ]] && breaking=true
    category=""
    if [[ "$subject" =~ ^([a-zA-Z]+)(\(.+\))?!?: ]]; then
        type="${BASH_REMATCH[1],,}"
        case "$type" in
            feat) category="added" ;;
            fix) category="fixed" ;;
            perf|refactor|chore|docs|style|test|build|ci) category="changed" ;;
            revert) category="removed" ;;
            *) category="changed" ;;
        esac
    else
        subject_lower="${subject,,}"
        if [[ "$subject_lower" =~ ^(add|create|implement|introduce|support) ]]; then category="added"
        elif [[ "$subject_lower" =~ ^(fix|resolve|correct|patch|bug) ]]; then category="fixed"
        elif [[ "$subject_lower" =~ ^(remove|delete|drop) ]]; then category="removed"
        else category="changed"; fi
    fi
    [[ "$breaking" == true ]] && category="added"
    display_msg="$subject"
    [[ "$display_msg" =~ ^[a-zA-Z]+(\(.+\))?!?:\ (.+) ]] && display_msg="${BASH_REMATCH[2]}"
    [[ "$subject" =~ ^[a-zA-Z]+(\((.+)\))!?: ]] && display_msg="(${BASH_REMATCH[2]}) $display_msg"
    [[ "$breaking" == true ]] && display_msg="⚠️ BREAKING: $display_msg"
    short_hash="${hash:0:7}"
    REPO_PATH=$(git remote get-url origin 2>/dev/null | sed -E 's/.*github.com[:/]([^/]+\/[^/]+)(\.git)?$/\1/')
    [[ -n "$REPO_PATH" ]] && display_msg="$display_msg ([$short_hash](https://github.com/${REPO_PATH%.git}/commit/$hash))"
    case "$category" in
        added) ADDED+=("$display_msg") ;;
        fixed) FIXED+=("$display_msg") ;;
        changed) CHANGED+=("$display_msg") ;;
        removed) REMOVED+=("$display_msg") ;;
    esac
    [[ "$type" != "chore" && "$type" != "docs" && "$type" != "style" && "$type" != "test" && "$type" != "build" && "$type" != "ci" ]] && has_substantive=true
done <<< "$COMMITS"

DATE=$(date +"%Y-%m-%d")
VERSION_TAG="${SINCE_TAG:-"unreleased"}"
content="# Changelog\n\nAll notable changes to this project will be documented in this file.\n\nThe format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),\nand this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).\n\n"
[[ -z "$SINCE_TAG" ]] && content+="## [Unreleased] - $DATE\n\n" || content+="## [$VERSION_TAG] - $DATE\n\n"
[[ ${#ADDED[@]} -gt 0 ]] && { content+="### Added\n"; for i in "${ADDED[@]}"; do content+="- $i\n"; done; content+="\n"; }
[[ ${#FIXED[@]} -gt 0 ]] && { content+="### Fixed\n"; for i in "${FIXED[@]}"; do content+="- $i\n"; done; content+="\n"; }
[[ ${#CHANGED[@]} -gt 0 ]] && { [[ "$has_substantive" == true || (${#ADDED[@]} -eq 0 && ${#FIXED[@]} -eq 0 && ${#REMOVED[@]} -eq 0) ]] && { content+="### Changed\n"; for i in "${CHANGED[@]}"; do content+="- $i\n"; done; content+="\n"; } }
[[ ${#REMOVED[@]} -gt 0 ]] && { content+="### Removed\n"; for i in "${REMOVED[@]}"; do content+="- $i\n"; done; content+="\n"; }

if [[ "$DRY_RUN" == true ]]; then
    echo -e "$content"
else
    if [[ -f "$OUTPUT_FILE" ]]; then
        log_info "Prepending to existing $OUTPUT_FILE"
        tail -n +8 "$OUTPUT_FILE" > "${OUTPUT_FILE}.tmp" 2>/dev/null || echo "" > "${OUTPUT_FILE}.tmp"
        echo -e "$content\n$(cat "${OUTPUT_FILE}.tmp")" > "$OUTPUT_FILE"
        rm -f "${OUTPUT_FILE}.tmp"
    else
        echo -e "$content" > "$OUTPUT_FILE"
    fi
    log_ok "Generated $OUTPUT_FILE"
fi
log_info "Summary: ${#ADDED[@]} added, ${#FIXED[@]} fixed, ${#CHANGED[@]} changed, ${#REMOVED[@]} removed"
