# CLAUDE.md — Next.js 15 + SQLite SaaS

## Stack & versions

- **Next.js 15** (App Router, React 19, Server Components by default)
- **TypeScript** (strict mode, no `any`)
- **SQLite** via `better-sqlite3` (dev) or Turso/libsql (prod)
- **Tailwind CSS v4** + shadcn/ui
- **Auth**: Auth.js v5 (JWT sessions, no DB sessions)
- **Validation**: Zod on every boundary (forms, API, DB rows)
- **Testing**: Vitest + Testing Library, Playwright for E2E
- **Package manager**: pnpm

## Folder structure

```
app/                  # App Router: routes, layouts, server actions
  (auth)/             # route group: login, register
  (dashboard)/        # authenticated area
  api/                # route handlers (webhooks, cron)
components/           # React components (ui/ = shadcn primitives)
lib/                  # shared utilities
  db.ts               # single SQLite connection + helpers
  auth.ts             # Auth.js config
  validators/         # Zod schemas
migrations/           # numbered SQL migration files
scripts/              # one-off scripts (seed, etc.)
```

## SQL / migration conventions

- **One migration per change.** Files named `NNNN_description.sql` (e.g. `0003_add_users_table.sql`).
- **Never edit a shipped migration.** Add a new one.
- **Always wrap DDL in a transaction** (`BEGIN; ... COMMIT;`).
- **Use `INTEGER PRIMARY KEY`** for IDs (rowid alias), never UUIDs in SQLite.
- **Store timestamps as ISO-8601 text** (`datetime('now')`), not Unix epochs.
- **Foreign keys**: define them, and run `PRAGMA foreign_keys = ON;` on every connection.
- **Indexes**: add an index for every foreign key and every column used in `WHERE`/`ORDER BY`.
- **No ORM.** Write raw SQL. Parameterize everything (`db.prepare(...).run(...)`). Never string-interpolate.

## Component patterns

- **Server Components by default.** Add `"use client"` only when you need state, effects, or browser APIs.
- **Server Actions** for mutations; validate with Zod first, then write to DB.
- **Forms**: use `react-hook-form` + Zod resolver, submit via server action.
- **Loading/error states**: use `loading.tsx` and `error.tsx` per route segment.
- **No prop drilling beyond 2 levels** — use context or server fetch.

## Dev commands

```bash
pnpm dev              # dev server (Turbopack)
pnpm build            # production build
pnpm lint             # eslint
pnpm typecheck        # tsc --noEmit
pnpm test             # vitest
pnpm test:e2e         # playwright
pnpm db:migrate       # run pending migrations
pnpm db:seed          # seed dev data
```

## What we don't do (and why)

- **No ORM.** ORMs hide SQL and fight SQLite's strengths. Raw SQL is testable and fast.
- **No client-side data fetching for initial render.** Server Components fetch on the server; fewer waterfalls.
- **No `useEffect` for data loading.** Use server components or SWR/React Query only for client mutations.
- **No `any`.** TypeScript strict mode; use `unknown` + narrowing.
- **No global state library.** React context + server state is enough for SaaS.
- **No CSS-in-JS.** Tailwind only.
- **No storing secrets in client bundles.** Server-only env vars (`DATABASE_URL` without `NEXT_PUBLIC_`).

## Where to start

- Auth: read `lib/auth.ts`, then `app/(auth)/login/page.tsx`.
- DB: read `lib/db.ts`, then `migrations/0001_init.sql`.
- A feature: read the route's `page.tsx`, then its server action, then the Zod schema.
- Adding a table: create a new migration, update `lib/db.ts` helpers, add Zod schema.

## Build-and-diagnostic workflow

Always run `pnpm build` and `pnpm typecheck` after changes. Include test output in PR notes.
