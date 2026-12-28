# Example output

Produced by:

```bash
./scripts/changelog.sh --from v1.2.0 --to v1.3.0 --version 1.3.0
```

for a history containing `feat(auth): add passkey login`,
`fix(api): return 404 for unknown slugs`, `docs: document env vars`,
`refactor(db)!: rename users table to accounts`, and one non-conventional
commit. Commit hashes below are illustrative.

---

## [1.3.0] - 2026-12-28

### Breaking Changes

- **db:** rename users table to accounts ([a1b2c3d](https://github.com/example/app/commit/a1b2c3d))

### Added

- **auth:** add passkey login ([b2c3d4e](https://github.com/example/app/commit/b2c3d4e))

### Fixed

- **api:** return 404 for unknown slugs ([c3d4e5f](https://github.com/example/app/commit/c3d4e5f))

### Documentation

- document env vars ([d4e5f6a](https://github.com/example/app/commit/d4e5f6a))

### Other

- tidy up the landing page copy (e5f6a7b)
