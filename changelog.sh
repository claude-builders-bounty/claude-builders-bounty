#!/bin/bash

# This script generates a CHANGELOG.md from git history.

# Function to get commits for changelog
get_commits_for_changelog() {
  if git rev-list --tags --max-count=1 >/dev/null 2>&1; then
    # If tags exist, get commits from the very first commit up to HEAD
    git log --pretty=format:"%s"
  else
    # If no tags exist, get all commits
    git log --pretty=format:"%s"
  fi
}

# Function to categorize commit messages
categorize_commit() {
  local commit_message="$1"
  if [[ "$commit_message" =~ ^feat ]]; then
    echo "Added: ${commit_message#feat: }"
  elif [[ "$commit_message" =~ ^fix ]]; then
    echo "Fixed: ${commit_message#fix: }"
  elif [[ "$commit_message" =~ ^chore ]]; then
    echo "Changed: ${commit_message#chore: }"
  else
    echo "Changed: $commit_message"
  fi
}

# Main logic
echo "# CHANGELOG" > CHANGELOG.md
echo "" >> CHANGELOG.md

# Get all unique tags and sort them chronologically
ALL_TAGS=$(git tag --sort=v:refname)

if [ -z "$ALL_TAGS" ]; then
  # If no tags, treat all commits as "Unreleased"
  echo "## Unreleased" >> CHANGELOG.md
  echo "" >> CHANGELOG.md
  while IFS= read -r line; do
    categorized_line=$(categorize_commit "$line")
    echo "- $categorized_line" >> CHANGELOG.md
  done < <(git log --pretty=format:"%s")
else
  # Iterate through tags to create sections
  PREVIOUS_TAG=""
  for TAG in $ALL_TAGS; do
    echo "## $TAG" >> CHANGELOG.md
    echo "" >> CHANGELOG.md
    if [ -z "$PREVIOUS_TAG" ]; then
      # First tag, get commits from initial commit to this tag
      COMMITS=$(git log --pretty=format:"%s" "$TAG")
    else
      # Subsequent tags, get commits between previous tag and current tag
      COMMITS=$(git log --pretty=format:"%s" "$PREVIOUS_TAG".."$TAG")
    fi

    while IFS= read -r line; do
      categorized_line=$(categorize_commit "$line")
      echo "- $categorized_line" >> CHANGELOG.md
    done < <(echo "$COMMITS")
    echo "" >> CHANGELOG.md
    PREVIOUS_TAG="$TAG"
  done

  # Handle commits after the last tag
  COMMITS_AFTER_LAST_TAG=$(git log --pretty=format:"%s" "$PREVIOUS_TAG"..HEAD)
  if [ -n "$COMMITS_AFTER_LAST_TAG" ]; then
    echo "## Unreleased" >> CHANGELOG.md
    echo "" >> CHANGELOG.md
    while IFS= read -r line; do
      categorized_line=$(categorize_commit "$line")
      echo "- $categorized_line" >> CHANGELOG.md
    done < <(echo "$COMMITS_AFTER_LAST_TAG")
  fi
fi

echo "CHANGELOG.md generated successfully."
