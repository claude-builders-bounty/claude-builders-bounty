<!--
Example review — psf/requests#6667
"Avoid reloading root certificates to improve concurrent performance"
(agubelu; merged 2024-05-15; 1 file, +28/-18)

Provenance: PR metadata and the full unified diff were fetched from the
GitHub API on 2026-12-08. The review itself was hand-written by the
finishing agent (Hermes) following the exact output contract in
agents/pr-reviewer.md — the `claude` CLI and ANTHROPIC_API_KEY were not
available in the build environment. The claude-review CLI is verified
end-to-end by test.sh using its deterministic heuristic backend.
-->

# Review: psf/requests#6667 — Avoid reloading root certificates to improve concurrent performance

## Summary of changes

This PR builds one SSL context with the default CA bundle preloaded at import time (`_preloaded_ssl_context` in `src/requests/adapters.py`) and reuses it for every `verify=True` connection, avoiding urllib3's per-connection `load_verify_locations()` call — the stated goal is faster concurrent HTTPS. It also reworks `verify` handling: a string `verify` now routes to `ca_certs` (file) or `ca_cert_dir` (directory) in `_urllib3_request_context()`, and `cert_verify()` sets `conn.cert_reqs` up front and loads a custom bundle only when one is given. Small, single-file change (+28/-18).

## Identified risks

- Import-time side effect: `_preloaded_ssl_context` is constructed and `load_verify_locations()` runs when `requests.adapters` is imported, so a missing or unreadable CA bundle now raises `OSError` at `import requests` time instead of failing lazily on the first HTTPS request.
- Dual certificate configuration: a connection can now receive both `ssl_context` (via pool kwargs) and `conn.ca_certs`/`conn.ca_cert_dir` (set in `cert_verify()`); the author flags in the description that the latter may be redundant, and precedence between the two depends on the installed urllib3 version.
- No tests accompany the change: the performance claim rests on an ad-hoc benchmark in the description, and the new `verify=<directory>` (`ca_cert_dir`) branch has no regression coverage.

## Improvement suggestions

- Make the preloaded context lazy (build it once on first use behind a cached factory) so import cost — and the new import-time failure mode — don't affect callers who never open an HTTPS connection.
- Follow up on the author's own note: move all cert-path handling into `_urllib3_request_context()` and drop the per-connection assignments in `cert_verify()`, leaving a single source of truth for `verify`.
- Add a small parametrized test over `_urllib3_request_context()` covering the three `verify` shapes (`True`, file path, directory path) to lock in the routing.

## Confidence score: Medium