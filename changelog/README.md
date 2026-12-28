# Git changelog generator

1. Install Git and Bash with standard Unix utilities (Git Bash on Windows).
2. Copy changelog.sh to the root of a Git repository with its tags and history.
3. Run bash changelog.sh and review CHANGELOG.md.

The script groups subjects after the nearest reachable tag, or all commits in an untagged full clone. Feature, fix and removal prefixes map to Added, Fixed and Removed. Other subjects default to Changed. Classification is heuristic. Only the leading generated block is refreshed. Keep hand-written notes after its end marker. Commit subjects will appear in the output, so review them before publishing.

Run python -m unittest discover -s changelog -v with Python 3.10+ for regression tests. SAMPLE.md shows output from https://github.com/pallets/click at fb0a8e1a6283e5267478120a6cc0a01909fff3b0 after tag 8.5.1.
