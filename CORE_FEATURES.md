# AI Agent Tool Suite - Core Features & API Documentation

Welcome to the AI Agent Tool Suite backend and core feature modules.

## Features Included
1. **Automated Changelog Generator**: Parses git commit history and generates formatted markdown changelogs (`shared/changelog_generator.py`).
2. **Persistent Prefix Caching**: Multi-turn agent persistent caching for faster retrieval and lower token costs (`shared/persistent_prefix_cache.py`).
3. **Enterprise UI & Checkout Integration**: Fully responsive Tailwind CSS SaaS landing page (`shared/web/index.html`) with payment integration (`shared/web/checkout.html`).

## API Quickstart
```python
from shared.changelog_generator import run_git_log
logs = run_git_log()
print(logs)
```
