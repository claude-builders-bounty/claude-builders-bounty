# Claude Code Pre-Tool-Use Safety Hook

This hook intercepts and blocks dangerous destructive bash commands before execution in Claude Code.

## Installation

```bash
mkdir -p ~/.claude/hooks && cp solution.py ~/.claude/hooks/pre-tool-use.py
```