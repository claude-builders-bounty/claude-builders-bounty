# Changelog

## Unreleased — 2026-12-13

Changes since release-2026-12-09a.

### Added

- No changes.

### Fixed

- No changes.

### Changed

- pay-mcp: when a Bond v2 quote fails and the seller URL already ends in /quote, /open or /deliver, the refusal names the base URL to pass (no extra request, no URL rewrite) (`3511a5cc86`)
- bond-repro workflow: optional context input (default 16384) sets OLLAMA\_CONTEXT\_LENGTH for the local model, validated as 2048..131072 (`e824406f7d`)
- pay-mcp wallet\_status: a failed or malformed token balance read shows unavailable instead of 0; several accounts of one mint are added up (`f125bde0a3`)
- Run both Bond v2 buyer outcomes with a local Qwen agent and the Vercel AI SDK (#33) (`9d280a9f50`)
- docs: guide to each 402 finding of the check and how to fix it; Bond extension references return a level with every verify result (`d793cfa2cb`)
- docs: llms.txt at the repository root pointing agents to the check, the MCP setup steps and the guides (`e30c2f52db`)
- check402: the check command as one file with no dependencies, built into out/npm/check402 and staged by the release workflow (`4ee76d897a`)
- check402 0.1.1: note input\_required\_missing when the 402 input schema marks a query input as required and the request lacks it but still got a 402 (a buyer paying it may sign and get an error instead of the data). Note only, no extra request; fixes and exit codes unchanged. README: read-only scope line instead of the review line (`c86ef98087`)
- docs: three ways for a seller to check an x402 endpoint (CLI before deploy, Index host page with a recheck button, CI on every deploy) (`30622d5898`)
- docs: seller check guide uses the one-file @agent402-dev/check402 (starts in seconds; same rules and exit codes as pay-server check) (`ba7670e9e1`)

### Removed

- No changes.
