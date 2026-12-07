# Destructive Command Security Hook

Python PreToolUse hook for Claude Code.

## Installation

From the extracted directory:

    python3 install.py

## Testing

    python3 test_hook.py

## Features

- Blocks common destructive shell commands.
- Blocks destructive SQL operations.
- Logs timestamps, commands and project paths.
- Returns exit code 2 with an explanation.
- Preserves existing settings with a backup.

## Limitations

Pattern-based detection is not a complete security sandbox.
Complex shell syntax and SQL may bypass detection or cause
false positives. Logs may contain sensitive arguments.
Live Claude Code integration requires additional testing.
