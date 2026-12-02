# CLAUDE.md

Opinionated guidance for Claude Code working in this **Next.js 15 (App Router) + SQLite** SaaS project.
Every rule below has a reason. Follow them without asking — they are the conventions this codebase runs on.

## Stack & Versions

- **Next.js 15** with the **App Router** (`app/` directory). Server Components by default.
- **React 19**, TypeScript **strict mode** (`"strict": true`). No `any` without a `// reason:` comment.
- **SQLite** via **better-sqlite3** (local/dev) or **Turso** (`@libsql/client`) in production. Both speak SQLite; keep SQL portable between them.
- **Drizzle ORM** for schema + typed queries (preferred) or raw `better-sqlite3` prepared statements. Pick one per module; never mix in the same file.
- **Tailwind CSS** for styling. No CSS-in-JS, no component libraries that ship their own runtime.
- **Zod** for all runtime validation at boundaries (API inputs, env vars, form data).
- **Vitest** for unit tests, **Playwright** for the few end-to-end flows that matter.

Why: a boring, typed, server-first stack minimizes client JS, keeps deploys simple, and makes the codebase legible to both humans and Claude Code.

## Folder Structure

```
app/
  (marketing)/          # public, cacheable pages
  (app)/                # authenticated product surface
    dashboard/page.tsx
    settings/page.tsx
  api/                  # route handlers; thin — delegate to lib/
    <resource>/route.ts
  layout.tsx
  globals.css
components/
  ui/                   # dumb, reusable primitives (Button, Input, Card)
  <feature>/            # feature-specific composed components
lib/
  db/
    schema.ts           # Drizzle table definitions — single source of truth
    client.ts           # singleton DB connection
    migrations/         # generated SQL, committed
  auth/                 # session helpers, guards
  <domain>/             # business logic per domain (billing, projects, ...)
  env.ts                # Zod-validated env export
server/                 # server-only code (never imported into client)
  actions/              # Server Actions
drizzle.config.ts
```

Rules:
- `lib/` holds pure logic and DB access. `app/` holds routing + presentation. `server/` is server-only and must never be imported from a Client Component.
- One domain per folder. If a folder has >15 files, it's a signal to split by sub-domain.
- Colocate tests next to source: `foo.ts` -> `foo.test.ts`.

## Naming Conventions

- **Files:** `kebab-case.ts` for modules, `PascalCase.tsx` for components.
- **DB tables:** `snake_case`, plural (`users`, `project_members`). **Columns:** `snake_case` (`created_at`, `user_id`).
- **TS variables/functions:** `camelCase`. **Types/interfaces:** `PascalCase`, no `I` prefix.
- **Server Actions:** verb-first, suffix `Action` (`createProjectAction`).
- **Route handlers:** REST nouns — `app/api/projects/[id]/route.ts`.
- **Env vars:** `SCREAMING_SNAKE_CASE`. Public ones **must** be prefixed `NEXT_PUBLIC_` and are treated as untrusted client data.

Why: consistent naming lets Claude Code (and grep) locate anything in one guess.

## SQL & Migration Conventions

- **Schema lives only in `lib/db/schema.ts`.** Never hand-write `CREATE TABLE` outside migrations.
- Generate migrations with `drizzle-kit generate`; **review and commit** the SQL. Never auto-apply in production.
- **Every migration is forward-only and idempotent-safe.** No destructive `DROP COLUMN` in the same release that stops reading it — two-step deploys.
- **Always parameterize.** Use prepared statements / Drizzle query builder. String-concatenated SQL is a bug, even in scripts.
- **Timestamps:** store as `INTEGER` unix-millis (`created_at`, `updated_at`). UTC everywhere; format in the UI only.
- **IDs:** `TEXT` UUIDv7 (sortable) or `INTEGER PRIMARY KEY AUTOINCREMENT` for internal-only tables. Never expose sequential PKs in URLs — use a public `slug`/UUID.
- **Foreign keys:** always declare them; enable `PRAGMA foreign_keys = ON;` on every connection.
- **Indexes:** add one for every column used in a `WHERE` or `JOIN` on a hot path. Name them `idx_<table>_<cols>`.
- **Soft deletes:** use `deleted_at INTEGER NULL`; filter in queries via a helper, not ad-hoc `WHERE deleted_at IS NULL` scattered everywhere.
- **Transactions:** wrap multi-statement writes in `db.transaction(...)`. better-sqlite3 is synchronous — keep transactions short, no `await` inside.

Why: SQLite is fast but easy to misuse; forward-only, parameterized, indexed migrations keep it safe and portable to Turso.

## Component Patterns

- **Server Components by default.** Add `"use client"` only for interactivity (state, effects, browser APIs) — and push it down to the smallest leaf.
- **Data fetching happens in Server Components** (direct DB/lib calls), not in `useEffect`. No client-side fetch waterfalls.
- **Mutations use Server Actions** (`"use server"`), validated with Zod, returning a typed result `{ ok: true, data } | { ok: false, error }`.
- **Props are typed and explicit.** No prop spreading of arbitrary objects into DOM nodes.
- **`components/ui/*` are presentational and stateless.** Feature logic stays in `components/<feature>/*` and `lib/`.
- **Loading & error states** are files, not conditionals: `loading.tsx`, `error.tsx`, `not-found.tsx` per route segment.
- **Forms:** progressive enhancement first — a real `<form action={serverAction}>` that works without JS, enhanced with `useFormStatus`/`useOptimistic` on top.

Why: server-first keeps secrets on the server, ships less JS, and makes the data flow obvious.

## Dev Commands

```bash
pnpm install            # install deps
pnpm dev                # Next dev server on :3000
pnpm build              # production build (must pass before PR)
pnpm lint               # ESLint + typecheck
pnpm test               # Vitest unit tests
pnpm test:e2e           # Playwright
pnpm db:generate        # generate a migration from schema.ts
pnpm db:migrate         # apply migrations locally
pnpm db:studio          # Drizzle Studio to inspect data
```

Run `pnpm lint && pnpm test && pnpm build` before declaring any task done.

## What We Don't Do (and why)

- **No `useEffect` data fetching.** Causes waterfalls, double-fetches, and loading flicker. Fetch in Server Components.
- **No `any` / no `as unknown as T` casts.** They hide real bugs; fix the type or add a `// reason:` comment.
- **No secrets in client code.** Anything `NEXT_PUBLIC_*` is public. Server secrets stay in `server/` and `lib/env.ts`.
- **No raw string-concatenated SQL.** Injection risk and breaks portability.
- **No `SELECT *`.** Select explicit columns; schema changes then fail loudly, not silently.
- **No global mutable singletons except the DB client.** State leaks across requests in serverless.
- **No client-side auth checks.** Authorization is enforced server-side in Server Actions and route handlers; the UI only reflects it.
- **No new runtime dependencies without a reason in the PR.** Every dep is attack surface and bundle weight.
- **No `console.log` in committed code.** Use the structured logger in `lib/log.ts`.
- **No mixing ORMs in one file.** Drizzle *or* raw better-sqlite3 per module.
- **No destructive migrations in a single step.** Two-step: stop reading, then drop.

## Testing

- Unit-test pure logic in `lib/` with Vitest. Target the rules in this file.
- E2E only for critical money/auth flows (signup, checkout, login).
- Every bug fix ships with a regression test that fails before the fix.

## Environment

- `lib/env.ts` parses `process.env` through a Zod schema at startup and exports a typed `env`. Import `env` — never read `process.env` directly elsewhere.
- Missing/invalid env -> fail fast at boot with a clear message.
