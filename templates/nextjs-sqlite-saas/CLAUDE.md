# CLAUDE.md — Next.js 15 + SQLite SaaS template

## Stack & versions
- Next.js 15 (App Router, React 19, Turbopack dev), TypeScript in strict mode, Node.js 20+.
- SQLite via ONE driver chosen by env: `better-sqlite3` (local dev) or `@libsql/client` (Turso, prod). Reason: better-sqlite3 is synchronous and blocks the event loop on big queries, so it never runs in prod-like environments; Turso/libsql is async and edge-friendly.
- Styling: Tailwind CSS v4 + shadcn/ui. Validation: `zod` on every external input. ORM/query layer: drizzle-kit for migrations; all runtime queries through prepared statements in `lib/db/`.

## Folder structure
```
app/
  (marketing)/        # public pages, no auth
  (app)/              # authenticated app — auth check lives in its layout.tsx
  api/                # route handlers — thin; all logic in lib/
lib/
  db/                 # the ONLY place that opens the DB (client + migrate runner)
  auth.ts             # session/user helpers
  services/           # one file per domain (billing.ts, items.ts, ...)
  errors.ts           # string error codes returned by the API envelope
components/
  ui/                 # shadcn primitives only — hand-edits here get overwritten
drizzle/              # generated migrations — never hand-edited
scripts/              # one-off node scripts
```
Reason: co-locating routes with their pages keeps the App Router mental model ("this folder is this feature"); keeping DB access in one module makes the driver swap a one-file change.

## Naming conventions
- Files kebab-case; components PascalCase; DB tables snake_case plural; env vars SCREAMING_SNAKE.
- API routes return a `{ data } | { error: { code, message } }` envelope; `code` is a constant from `lib/errors.ts`.
- Reason: a single envelope shape means client code has exactly one error path to handle, and error codes are greppable across server and client.

## SQL / migration conventions
- Every schema change is a numbered migration in `drizzle/` (`npm run db:generate`, review, `npm run db:migrate`). Reason: migrations are the only sanctioned way to change prod schema — hand-edits drift.
- Migrations are additive-first: add column nullable → backfill → then add constraint. Destructive drops require a backup step in the same PR.
- Every table has `id` (text UUID), `created_at`, `updated_at` (integer unix ms, set in app code, not DB triggers — triggers hide behavior).
- No raw string-concatenated SQL anywhere; prepared statements or the query builder only.

## Dev commands
- `npm run dev` — dev server
- `npm run db:generate` / `npm run db:migrate` / `npm run db:studio`
- `npm run lint` and `npm run typecheck` — both must pass before any PR
- `npm test` — vitest unit + route-handler tests

## Component patterns (patterns to follow)
- Server Components by default; `"use client"` only at the leaf. Data fetching happens in Server Components or route handlers, never in `useEffect`.
- Validate everything at the edge: route `params`/`searchParams`, request bodies, and env — with zod. Never trust the client.
- Auth is enforced in `app/(app)/layout.tsx` AND in every mutating route handler. Client-side redirects are UX, not security.
- Writes that move money use server actions with idempotency keys.

## What we don't do (and why) — anti-patterns
- No `any`, no `@ts-ignore` without a linked issue — strict mode exists to catch drift early.
- No secrets in client bundles — only `NEXT_PUBLIC_*` vars reach the browser.
- No new dependency for something the platform already does — propose it in the PR description first.
- No long-running transactions on better-sqlite3 — keep them short; on Turso use `batch()` for multi-writes.
- Next 15 gotcha: `params` and `searchParams` are async — always `await` them. Route handlers that use them are dynamic by default.

## Known pitfalls
- `better-sqlite3` is sync: big queries block the event loop — keep queries indexed and transactions short.
- Migrations run at boot in dev and at deploy in prod; never assume a migration "just ran".
- Don't mix drivers: pick better-sqlite3 XOR libsql via one env switch in `lib/db/index.ts`.

## Testing
- Route handlers and services are tested with vitest against a temp SQLite file per test file. E2E (Playwright) covers only the critical path: signup → pay → core action.
