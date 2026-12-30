#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
root=$(git rev-parse --show-toplevel)
cd "$root"
if [[ $(git rev-parse --is-shallow-repository) == true ]]; then
  echo 'Full history required. Fetch tags and unshallow first.' >&2
  exit 1
fi
git rev-parse --verify HEAD >/dev/null
range=HEAD
if tag=$(git describe --tags --abbrev=0 HEAD 2>/dev/null); then
  range="refs/tags/$tag..HEAD"
fi
file=CHANGELOG.md
if [[ -L $file || ( -e $file && ! -f $file ) ]]; then
  echo 'Expected a regular CHANGELOG.md' >&2
  exit 1
fi
tmp=$(mktemp -d .changelog.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT
git log --no-merges --format='%h %s' "$range" -- |
awk '
{
  id=$1
  sub(/^[^ ]+ /,"")
  key=tolower($0)
  sub(/\([^)]*\)!?: /,": ",key)
  group="Changed"
  if (key ~ /^(add|added|feat|feature|create|introduce|first commit|initial commit)([ !:]|$)/) group="Added"
  else if (key ~ /^(fix|fixed|fixes|bugfix|hotfix|resolve|repair)([ !:]|$)/) group="Fixed"
  else if (key ~ /^(remove|removed|delete|drop|revert)([ !:]|$)/) group="Removed"
  gsub(/&/,"\\&amp;"); gsub(/</,"\\&lt;"); gsub(/>/,"\\&gt;")
  gsub(/[][\\*_~`]/,"\\\\&")
  entries[group]=entries[group] "- " $0 " (`" id "`)\n"
}
END {
  print "<!-- changelog:start -->\n## [Unreleased]"
  split("Added Fixed Changed Removed",groups," ")
  for(i=1;i<=4;i++) {
    g=groups[i]
    if(entries[g]) printf "\n### %s\n\n%s",g,entries[g]
  }
  if(!NR) print "\nNo changes."
  print "<!-- changelog:end -->"
}' > "$tmp/block"
if [[ -s $file ]]; then
  awk -v block="$tmp/block" '
  function emit() {while ((getline line < block)>0) print line; close(block)}
  /^<!-- changelog:start -->$/ {if(start++) exit 2; emit(); next}
  /^<!-- changelog:end -->$/ {if(!start || stop++) exit 2; next}
  !start || stop {print}
  END {if(!stop) exit 2}' "$file" > "$tmp/out" || {
    echo 'Refusing to overwrite an unmanaged or malformed changelog.' >&2
    exit 1
  }
else
  { printf "# Changelog\n\n"; cat "$tmp/block"; } > "$tmp/out"
fi
mv "$tmp/out" "$file"
