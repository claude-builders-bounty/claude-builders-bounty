#!/bin/bash

set -e

OUTPUT_FILE="CHANGELOG.md"

LAST_TAG=$(git describe --tags --abbrev=0 2>/dev/null || true)

if [ -z "$LAST_TAG" ]; then
    RANGE="HEAD"
    START_DESC="Initial Release"
else
    RANGE="$LAST_TAG..HEAD"
    START_DESC="$LAST_TAG"
fi

ADDED=()
FIXED=()
CHANGED=()
REMOVED=()

while IFS= read -r COMMIT; do

    LOWER=$(echo "$COMMIT" | tr '[:upper:]' '[:lower:]')

    if [[ "$LOWER" =~ ^(feat:|feature:|added:) ]]; then
        ADDED+=("${COMMIT#*: }")

    elif [[ "$LOWER" =~ ^(fix:|fixed:) ]]; then
        FIXED+=("${COMMIT#*: }")

    elif [[ "$LOWER" =~ ^(change:|changed:|refactor:|update:) ]]; then
        CHANGED+=("${COMMIT#*: }")

    elif [[ "$LOWER" =~ ^(remove:|removed:|delete:) ]]; then
        REMOVED+=("${COMMIT#*: }")
    fi

done < <(git log --no-merges --pretty=format:"%s" $RANGE)

{
echo "# Changelog"
echo
echo "Generated from commits since: $START_DESC"
echo

echo "## Added"
if [ ${#ADDED[@]} -eq 0 ]; then
    echo "- None"
else
    for item in "${ADDED[@]}"; do
        echo "- $item"
    done
fi
echo

echo "## Fixed"
if [ ${#FIXED[@]} -eq 0 ]; then
    echo "- None"
else
    for item in "${FIXED[@]}"; do
        echo "- $item"
    done
fi
echo

echo "## Changed"
if [ ${#CHANGED[@]} -eq 0 ]; then
    echo "- None"
else
    for item in "${CHANGED[@]}"; do
        echo "- $item"
    done
fi
echo

echo "## Removed"
if [ ${#REMOVED[@]} -eq 0 ]; then
    echo "- None"
else
    for item in "${REMOVED[@]}"; do
        echo "- $item"
    done
fi

} > "$OUTPUT_FILE"

echo "✅ Generated $OUTPUT_FILE"