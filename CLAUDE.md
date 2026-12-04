# CLAUDE.md

> Project context for Claude Code. Paste this file into the root of a
> greenfield **Next.js 15 (App Router) + SQLite** SaaS project. Every rule below
> is opinionated and has a reason — follow it, don't ask.

## Stack & versions (pinned)

- **Next.js 15** — App Router, React 19, **TypeScript strict**. No Pages Router.
- **SQLite** via **`better-sqlite3`** (synchronous, fast, zero-config). Do NOT
  reach for Prisma/Drizzle/ORM — we talk to SQLite directly through a thin
  repository layer. (If the project uses Turso, swap the driver to
  `@libsql/client` — the repository layer's shape stays identical.)
- **Zod** for all runtime validation (inputs, env, API responses).
- **Tailwind CSS** for styling. No CSS modules, no styled-components.
- **Node 20+**. No `node_modules` in version control; lockfile is `package.json`'s.

## Folder structure (do not deviate)

```
app/
  api/           # route handlers ONLY (app/api/<route>/route.ts)
  (routes)/      # server components + client components, grouped by feature
  layout.tsx     # root layout
  globals.css
lib/
  db/
    index.ts     # the ONLY place that opens the DB connection (singleton)
    migrations/  # numbered .sql files: 0001_init.sql, 0002_…
    migrate.ts   # applies migrations in order (idempotent)
  repo/          # repository functions: one file per table (users.ts, orders.ts)
  schemas/       # zod schemas (one per domain object)
  utils/         # pure helpers (no DB, no React)
middleware.ts    # auth guard / rewrites at the edge
```

Rules:
- **`app/`** = UI + HTTP surface. No business logic here — call `lib/repo`.
- **`lib/repo/*`** = the only code that touches SQL. One function per query.
- **`lib/db/index.ts`** is a **singleton**: `import { db } from "@/lib/db"` —
  never call `new Database()` anywhere else (prevents WAL file locks / conn leaks
  across hot reloads).

## SQL / migration conventions (non-negotiable)

1. **Migrations are forward-only, numbered, immutable.** Never edit a merged
   migration; add `00NN_description.sql`. `migrate.ts` applies them in
   lexicographic order and tracks applied versions in a `_migrations` table.
2. **No raw SQL in components or route handlers.** All queries live in
   `lib/repo/`. Route handlers call repo functions; repo returns typed objects.
3. **Always parameterize.** `db.prepare("… WHERE id = ?").run(id)`. String
   concatenation into SQL is a defect, not a shortcut.
4. **Wrappers:** `db.pragma("journal_mode = WAL")` set once in `db/index.ts`.
   Multi-statement writes use `db.transaction(() => { … })`.
5. **Indexes:** add an index for every column used in `WHERE`/`JOIN`/`ORDER BY`
   in the *same* migration that introduces the query.
6. **Schema naming:** `snake_case` tables + columns; TS types `PascalCase`.
   `user_id` → `userId` at the repo boundary.

## Dev commands

```bash
npm run dev          # next dev (Turbopack)
npm run migrate      # apply pending migrations (run after any schema change)
npm run test         # vitest run
npm run typecheck    # tsc --noEmit
npm run lint         # next lint
```

**Always** run `npm run migrate` after changing `lib/db/migrations/`, and
`typecheck` + `lint` before declaring work done.

## Patterns to follow

- **Route handlers return typed responses** and validate body/params with zod
  first: `const parsed = bodySchema.parse(await req.json())`.
- **Server Components by default**; add `"use client"` only when you need
  state/effects. Keep client components small and leaf-level.
- **Errors:** repo throws `Error` with a stable code; route handlers map known
  codes → `NextResponse.json({ error }, { status })`. No 500s from swallowed
  exceptions.
- **Env:** validated at boot in `lib/schemas/env.ts` (zod). Missing env → throw
  at startup, never a half-working runtime.
- **Auth:** a `middleware.ts` guard checks the session cookie; protected routes
  re-verify in the handler (middleware is not a security boundary).

## Anti-patterns to avoid

- ❌ Opening a second `Database()` connection outside `lib/db/index.ts`.
- ❌ ORM / query-builder abstraction over `better-sqlite3` (keep it explicit).
- ❌ Editing a merged migration instead of adding a new one.
- ❌ `any` in TS; `// @ts-ignore` without a comment explaining *why*.
- ❌ Business logic in `app/` components — move it to `lib/repo` / `lib/utils`.
- ❌ `await` in a server component data fetch that could be a sync repo call.
- ❌ Committing `*.db` / `*.sqlite` files; use `.gitignore`.
- ❌ Client-side validation as the only validation (server must re-validate).

## Definition of done

A change is complete when: `migrate` ran cleanly (if schema touched),
`typecheck` + `lint` + `test` are green, and the new behavior is reachable
through a real HTTP request (not just a unit stub).
