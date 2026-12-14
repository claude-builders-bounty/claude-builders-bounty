# Reference implementation — Next.js 15 + SQLite SaaS

This folder contains the small set of files every project following
[`CLAUDE.md`](../CLAUDE.md) needs on day one. They are **production-usable
as-is**: copy them into a greenfield project and the documented dev
commands work immediately.

## What to copy, and where

| Source (this folder)         | Destination in your project | Purpose |
| ---------------------------- | --------------------------- | ------- |
| `../CLAUDE.md`               | `CLAUDE.md` (project root)  | Conventions Claude Code reads every session |
| `lib/db/index.ts`            | `lib/db/index.ts`           | Singleton better-sqlite3 connection (§6) |
| `lib/env.ts`                 | `lib/env.ts`                | Zod-validated env, fails fast at boot (§9) |
| `lib/queries/projects.ts`    | `lib/queries/projects.ts`   | Example query module — adapt or delete (§6) |
| `scripts/migrate.mjs`        | `scripts/migrate.mjs`       | Migration runner (§5) |
| `scripts/migrate.d.mts`      | `scripts/migrate.d.mts`     | Types for the runner, so `typecheck` passes |
| `scripts/seed.mjs`           | `scripts/seed.mjs`          | Idempotent dev seed |
| `migrations/0001_init.sql`   | `migrations/0001_init.sql`  | Example base schema — replace with your own |
| `tests/migrate.test.ts`      | `tests/migrate.test.ts`     | Proves the runner works on `:memory:` (§10) |

## Dependencies

```bash
npm i better-sqlite3 zod
npm i -D vitest @types/better-sqlite3 "@types/node@^22"
```

## package.json scripts to add

```json
{
  "db:migrate": "node scripts/migrate.mjs",
  "db:reset": "node scripts/migrate.mjs --reset",
  "db:seed": "node scripts/seed.mjs",
  "typecheck": "tsc --noEmit",
  "test": "vitest run",
  "test:watch": "vitest"
}
```

`@types/node@^22` is required because Vitest 5 peers on Node types >= 22 while
`create-next-app` still ships `@types/node@20` — without the bump, `npm i`
fails with ERESOLVE.

Also add `data/` (or your `DATABASE_PATH` directory) to `.gitignore`:
the DB is state, code is repo (CLAUDE.md §11).

## One-command bootstrap

`bootstrap.ps1` (Windows) and `bootstrap.sh` (macOS/Linux) do all of the
above automatically: they run `create-next-app@15`, install the deps, copy
every file, wire the scripts, then run `db:migrate`, `typecheck` and the
test suite so you see green immediately.

```powershell
.\bootstrap.ps1 -ProjectName my-saas -TargetDir .
```

```bash
./bootstrap.sh my-saas
```

## Design notes

- `migrate.mjs` is plain ESM JavaScript (no build step): `node scripts/migrate.mjs`
  just works, in CI and locally. `migrate.d.mts` gives TypeScript the types.
- It exports `applyMigrations(db, dir)` so tests run the **real** SQL against
  `:memory:` — a broken migration fails the suite, not the next deploy.
- `0001_init.sql` is a minimal SaaS-shaped example (users, projects). Replace
  it with your domain; the conventions in CLAUDE.md §5 are what matter.
