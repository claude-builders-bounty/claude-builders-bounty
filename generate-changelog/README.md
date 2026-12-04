# Generate a changelog

1. Install Git and Python 3.8+ and open a terminal inside your project checkout.
2. Run `bash /path/to/generate-changelog/changelog.sh` or `python /path/to/generate-changelog/changelog.py`.
3. Review the inferred categories in `CHANGELOG.md` at the checkout root.

The generator groups non-merge commit subjects since the latest reachable tag. With no reachable tag it uses all local history. Use a full clone for complete results. SAMPLE.md shows output from pallets/click after tag 8.5.1.
