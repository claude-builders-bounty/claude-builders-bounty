---
description: Generate a structured CHANGELOG.md from git history
---

Run the changelog generator from the repository root:

```bash
bash changelog.sh
```

Then read the updated `CHANGELOG.md`, verify the new section looks correct, and
summarize the changes to the user. If the user passed a tag or version, forward it:

- `--from <tag>` to start after a specific tag
- `--version <label>` to set the section heading
- `--output <file>` to write somewhere else
