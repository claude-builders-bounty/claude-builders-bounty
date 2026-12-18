# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.2.0] - 2026-12-18

### Added
- feat(api): add shortlink endpoint (`72c7865`)
- feat(ui): add dark-mode toggle (`a1b2c3d`) **BREAKING**

### Fixed
- fix: stop swallowing the 409 (`4e73b84`)
- fix(auth): handle expired token gracefully (`f5e4d3c`)

### Changed
- refactor: pull the retry loop out (`d01dc27`)
- docs: explain the rate-limit invariant (`c9b8a70`)

### Removed
- remove: drop the legacy poll cron (`a024584`)
