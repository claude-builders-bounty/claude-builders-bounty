# Structured Git Changelog Generator

A dependency-free Python tool for generating
Markdown changelogs from Git commit history.

## Usage

1. Extract the package.
2. Run:

    python3 changelog.py --repo /path/to/repository

Requires Python 3 and Git.

## Features

- Detects the latest reachable Git tag.
- Supports repositories without tags.
- Groups commits into Added, Fixed, Changed
  and Removed.
- Includes commit identifiers.
- Protects existing output against overwrite
  unless explicitly requested.

## Tests

    python3 test_changelog.py

## Limitations

Classification uses commit-message conventions.
Unconventional messages default to Changed.
