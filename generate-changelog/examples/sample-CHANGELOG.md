# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased] - 2026-12-08

### Added

- ⚠️ BREAKING: rewrite public API to v2
- user authentication with JWT tokens

### Fixed

- crash on empty result sets
- refresh tokens before expiry

### Changed

- quickstart guide for new users
- extract token verifier module
- cache permission lookups (3x faster)

### Removed

- legacy v1 endpoints
