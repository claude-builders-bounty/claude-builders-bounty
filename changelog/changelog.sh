#!/usr/bin/env bash
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
head=$(git rev-parse --verify HEAD)
tag=$(git describe --tags --abbrev=0 "$head" 2>/dev/null || true)
range=$head
if [[ -n $tag ]]; then
  range="refs/tags/$tag..$head"
elif [[ $(git rev-parse --is-shallow-repository) == true ]]; then
  echo 'No reachable tag in shallow history. Fetch full history and tags first.' >&2
  exit 1
fi

file=CHANGELOG.md
tmp=$(mktemp "./$file.XXXXXX")
trap 'rm -f "$tmp"' EXIT
begin='<!-- generated:changelog:start -->'
end='<!-- generated:changelog:end -->'
if [[ ! -s $file ]]; then
  printf '# Changelog\n\n' > "$tmp"
elif ! grep -Fxq "$begin" "$file"; then
  echo 'Existing CHANGELOG.md is unmanaged. Back it up and move it aside first.' >&2
  exit 1
else
  awk -v b="$begin" -v e="$end" '
    $0==b {starts++; inside=1; next}
    $0==e {if (!inside) exit 1; ends++; inside=0; next}
    !inside && !starts {print}
    END {if (starts!=1 || ends!=1) exit 1}
  ' "$file" > "$tmp" || { echo 'Invalid changelog markers.' >&2; exit 1; }
fi

{
  echo "$begin"
  printf '## Unreleased\n\n'
  git log --no-merges --format='%h %s' "$range" | awk '
    BEGIN {split("Added Fixed Changed Removed", names)}
    {
      hash=$1
      sub(/^[^ ]+ */, "")
      s=tolower($0)
      group=3
      if (s ~ /^(remove|removed|delete|deleted|drop|dropped|revert)([^a-z]|$)/ ||
          s ~ /^[a-z]+(\([^)]*\))?!?: *(remove|delete|drop) /) group=4
      else if (s ~ /^(feat|feature|add|added|introduce)([^a-z]|$)/) group=1
      else if (s ~ /^(fix|fixed|bugfix|hotfix|resolve)([^a-z]|$)/) group=2
      gsub(/&/, "\\&amp;")
      gsub(/</, "\\&lt;")
      gsub(/>/, "\\&gt;")
      entries[group,++count[group]]="- " $0 " (`" hash "`)"
    }
    END {
      if (!NR) print "No changes.\n"
      for (i=1;i<=4;i++) if (count[i]) {
        print "### " names[i] "\n"
        for (j=1;j<=count[i];j++) print entries[i,j]
        print ""
      }
    }'
  echo "$end"
  if [[ -s $file ]]; then
    awk -v e="$end" 'past {print} $0==e {past=1}' "$file"
  fi
} >> "$tmp"
mv "$tmp" "$file"
