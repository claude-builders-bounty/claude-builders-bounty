# Git release notes
Candidate for https://github.com/claude-builders-bounty/claude-builders-bounty/issues/1

1. Copy changelog.sh into a full Git checkout with tags, Bash and Python 3.8+ installed.
2. Run bash changelog.sh from the checkout.
3. Review CHANGELOG.md before committing. Keep manual notes outside the git-notes markers.

The script uses the nearest reachable tag or all commits without a tag. Merge commits are skipped. Conventional prefixes and English verbs determine the category. Unrecognized subjects fall under Changed. Existing releases are preserved. Reconcile any manual Unreleased section with the generated one.

## Verification

Run `bash test.sh` from this directory to exercise the full Git path on a temporary repository. The suite covers untagged and tagged history, all four groups, manual notes, repeat runs, and an empty range.

Run `bash changelog.sh --preview history.json` to render the two public commits of [the bounty board](https://github.com/claude-builders-bounty/claude-builders-bounty/commits/1aeae2adc82d33f971fd7731644348dcdd24b5a6) retrieved via GitHub. SAMPLE.md is the resulting output. The preview reads a newest-first array of full hashes and messages, without writing files or applying tag filtering. This is a GitHub data test, not a network clone.
