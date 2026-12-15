# Reference files

The [bootstrap scripts](../README.md) copy these directories intact into a
new Next.js 15 App Router project (TypeScript, Tailwind, ESLint, no `src/`).
For manual setup on Node 24.x copy `../CLAUDE.md` to the app root and
preserve the following paths.

| Path in reference and app | Purpose |
| --- | --- |
| `lib/env.ts` | Zod validation and absolute DB path |
| `lib/db/index.ts` | Server connection, requires a migrated file |
| `lib/db/queries/projects.ts` | Queries bound to the current verified session |
| `scripts/cli-env.mjs` | Next env loading for Node scripts |
| `scripts/migrate.mjs` and `scripts/migrate.d.mts` | Migration runner and its TypeScript declaration |
| `scripts/seed.mjs` | Atomic local demo seed |
| `migrations/0001_init.sql` | User and project tables |
| `tests/migrate.test.ts` | Real SQL and query integration tests |

## Manual setup

From the app root, install the runtime and development dependencies:

```sh
npm install better-sqlite3@13 zod@4 "@next/env@15"
npm install -D vitest@5 "@types/better-sqlite3@9" "@types/node@24"
```

Merge these entries into `package.json`, retaining the scaffold's existing scripts:

```json
{
  "type": "module",
  "engines": { "node": "24.x" },
  "scripts": {
    "db:migrate": "node scripts/migrate.mjs",
    "db:seed": "node scripts/seed.mjs",
    "typecheck": "tsc --noEmit",
    "test": "vitest run",
    "test:watch": "vitest"
  }
}
```

Ignore `data/`, `*.db`, `*.db-*` and any other local DB location in Git.
Run `npm run db:migrate`, optionally `npm run db:seed "--" --demo`,
then `npm run typecheck`, `npm test`, `npm run lint` and `npm run build`.
Quoting the separator preserves it when using npm.ps1.

## Operating boundaries

- Run from the app root. CLI commands use `@next/env` and Node 24's
  TypeScript support to import the same `lib/env.ts` as the app.
  Development is the CLI default. Set `NODE_ENV=production` explicitly
  for production migrations to select the same env files as Next.
- The demo seed only runs in development with `--demo` against an existing
  regular file directly under `data/` named with letters, digits, underscores
  or hyphens and the `.db` extension. Repeat runs leave existing IDs alone.
  There is no reset command. Use temporary databases for migration checks.
- `projectsForSession` expects a verified server session from your auth layer.
  It scopes SQL to that user and does not authenticate the caller. Never
  construct its session argument from request data.
