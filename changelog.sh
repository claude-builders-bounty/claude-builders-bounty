#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
git rev-parse --verify HEAD >/dev/null 2>&1 || { echo "No Git commits found." >&2; exit 1; }
tag=$(git describe --tags --abbrev=0 HEAD 2>/dev/null || true)
range=HEAD
if [[ -n "$tag" ]]; then
    range="refs/tags/$tag..HEAD"
elif [[ $(git rev-parse --is-shallow-repository) == true ]]; then
    echo "Fetch full history and tags first." >&2
    exit 1
fi
out=CHANGELOG.md
[[ ! -L "$out" && ! -d "$out" ]] || exit 1
tmp=$(mktemp .changelog.XXXXXXXX)
trap 'rm -f -- "$tmp"' EXIT
start='<!-- generated:begin -->'
end='<!-- generated:end -->'
printf '%s\n# Changelog\n\n## [Unreleased]\n' "$start" > "$tmp"
git --no-pager log --no-color --no-show-signature --format='%h %s' "$range" -- | awk '
{
    hash=$1; sub(/^[^ ]+ /,"")
    s=tolower($0)
    sub(/^[a-z]+(\([^)]*\))?!?:[ ]*/,"",s)
    k=3
    if (s ~ /^(remove|delete|drop|uninstall)(d|s)?[ :]/ || tolower($0) ~ /^(remove|delete)(\(|:)/) k=4
    else if (tolower($0) ~ /^(fix|bugfix|hotfix|revert)(\(|!|:| |es |ed )/ || s ~ /^(fix|resolve|correct) /) k=2
    else if (tolower($0) ~ /^(feat|feature|add)(\(|!|:| |ed )/ || s ~ /^(add|introduce|support) /) k=1
    gsub(/\r/,""); gsub(/&/,"\\&amp;"); gsub(/</,"\\&lt;"); gsub(/>/,"\\&gt;")
    gsub(/\[/,"\\&#91;"); gsub(/\]/,"\\&#93;")
    a[k]=a[k] "- " $0 " (" hash ")\n"
}
END {
    split("Added Fixed Changed Removed",names," ")
    for(i=1;i<=4;i++) if (a[i]!="") printf "\n### %s\n\n%s",names[i],a[i]
    if (!NR) print "\nNo changes since the last release."
}' >> "$tmp"
echo "$end" >> "$tmp"
if [[ -s "$out" ]]; then
    if [[ $(head -n 1 "$out") == "$start" ]]; then
        grep -Fxq "$end" "$out" || { echo "Missing end marker." >&2; exit 1; }
        sed '1,/^<!-- generated:end -->$/d' "$out" >> "$tmp"
    else
        printf '\n' >> "$tmp"
        cat "$out" >> "$tmp"
    fi
fi
mv -- "$tmp" "$out"
