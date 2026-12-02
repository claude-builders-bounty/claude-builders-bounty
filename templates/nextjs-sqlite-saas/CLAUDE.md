# CLAUDE.md

## Project

A Next.js 15 SaaS app (App Router, TypeScript) using SQLite through
Drizzle ORM and better-sqlite3 on a single server. Package manager: npm.
Node 20 or newer. **Read this file before you make any change.**

The runnable sample this template is written against lives in `sample/`.
Every rule below points at a real file there. If a rule has no file behind
it, it does not belong in this document.

## Commands

- `npm install` — install dependencies (only after `package.json` changes)
- `npm run dev` — dev server at http://localhost:3000
- `npm run build` — production build (must pass before you commit)
- `npm start` — serve the production build
- `npm run lint` / `npm run typecheck` — ESLint and `tsc --noEmit`
- `npm test` — Vitest unit tests; `npm test -- tests/db.test.ts` runs one file
- `npm run test:e2e` — Playwright specs against `npm run build && npm start`
- `npm run db:generate` — generate a SQL migration from `src/db/schema.ts`
- `npm run db:migrate` — apply pending migrations to `DATABASE_URL`
- `npm run db:studio` — open Drizzle Studio to inspect data locally
- `npm run smoke` — migrate a throwaway DB, then one full CRUD cycle

One package manager only. npm and pnpm scripts are identical, so picking
pnpm is fine — but never commit two lockfiles. Mixing managers is how a
build passes on your machine and fails in CI.

## Structure

- `src/app/` — App Router. Route groups are `(marketing)`, `(auth)`,
  `(dashboard)`. Sample: `sample/src/app/page.tsx`
- `src/app/api/` — route handlers, for webhooks and external clients
  **only**. Sample: `sample/src/app/api/organizations/route.ts`
- `src/app/**/actions.ts` — Server Actions for mutations. Validate every
  input with Zod. Sample: the `create` action in `sample/src/app/page.tsx`
- `src/components/` — shared UI. Use `"use client"` only where you need
  it (a form that needs local state, not a page that only renders data)
- `src/db/schema.ts` — the single source of truth for tables.
  Sample: `sample/src/db/schema.ts`
- `src/db/client.ts` — the singleton database connection. Import `db`
  from here only. Sample: `sample/src/db/client.ts`
- `src/db/migrations/` — generated SQL plus `meta/`. Committed,
  append-only. Sample: `sample/src/db/migrations/0000_tired_rogue.sql`
- `src/lib/` — server-only helpers (auth, billing, mail). Mark them with
  `import "server-only"`. Sample: `sample/src/lib/organizations.ts`
- `tests/` — Vitest unit tests (`*.test.ts`) and Playwright specs (`e2e/`)
- `scripts/` — one-off scripts. They never import `src/lib/` (see below)

## SQLite conventions

- Open the connection once in `src/db/client.ts`, and set these pragmas
  when it opens: `journal_mode = WAL`, `foreign_keys = ON`,
  `busy_timeout = 5000`, `synchronous = NORMAL`. WAL lets readers run
  while one writer writes; `foreign_keys` is off by default in SQLite,
  so without the pragma the references in `schema.ts` are decoration;
  `busy_timeout` turns a brief write lock into a retry instead of an
  error. Sample: `sample/src/db/client.ts`
- Database queries run only in server code: Server Components, Server
  Actions and route handlers. Never import `db` or `src/lib/` from a
  client component — `import "server-only"` turns that mistake into a
  build error instead of a leaked secret. Sample:
  `sample/src/lib/organizations.ts`
- **better-sqlite3 transactions are synchronous.** The `db.transaction`
  callback must not be `async` and must not `await`. An async callback
  throws `Transaction function cannot return a promise`. Use `.get()` /
  `.all()` inside the callback and keep the outer function `async` so
  callers can still `await` it. The test suite caught this exact bug
  once. Sample: `createUser` in `sample/src/lib/organizations.ts`
- Group writes that span more than one statement in `db.transaction(...)`.
  A missing org must fail the whole user creation, not half of it.
  Sample: `createUser` in `sample/src/lib/organizations.ts`
- Store money as integer cents and timestamps as integer Unix
  milliseconds. Never use floats: `$19.99` is `1999`, and `19.99 * 100`
  is not `1999` in floating point. Sample: `planPriceCents` and
  `createdAt` in `sample/src/db/schema.ts`
- Every tenant-owned table has `org_id` with an index. Every query
  filters by `org_id`. There is no unscoped "list all users" helper
  anywhere in this codebase — if you need one for an admin page, it is
  a deliberate, reviewed addition, not a default. Sample:
  `listUsersByOrg` in `sample/src/lib/organizations.ts`
- Use text IDs (`org_…`, `usr_…`). Do not expose autoincrement IDs in
  URLs: they are guessable and they leak how many rows you have.
  Sample: `newId` in `sample/src/lib/organizations.ts`
- The local database file is `./data/app.db`. It is gitignored, and so
  are its `-wal` and `-shm` files. Never commit a database file.
  Sample: `sample/.gitignore`
- Tests use an in-memory database (`:memory:`) and run migrations in
  `beforeAll`. No test ever touches `./data/app.db`. Sample:
  `sample/tests/db.test.ts`
- **Native module note:** better-sqlite3 needs a prebuilt binary for
  your Node version. v11 has none for Node 24 (its `node-gyp` rebuild
  also fails in sandboxes that block `chown`); use better-sqlite3 v12+
  on Node 24. Pin the version in `package.json` and note the pairing
  here when you upgrade Node. Sample: `sample/package.json`

## Migration workflow

1. Edit `src/db/schema.ts`.
2. Run `npm run db:generate`, then review the generated SQL by hand.
3. Run `npm run db:migrate`, then `npm test`.
4. Commit the schema change, the migration and the tests together.

Rules: a migration that has been applied is never edited — a fix is a
new migration. Never write `DROP TABLE` in a migration without a
backwards-compatible step first (add the new column, backfill, then drop
in a later release). Never run `db:generate` without reviewing the SQL:
Drizzle guesses, and a wrong guess applied to production is forever.

## Server and client rules

- Server Components are the default. They read the database directly.
  Sample: `sample/src/app/page.tsx`
- `"use client"` is opt-in, for interactivity only. A client component
  never imports `db`, `src/lib/`, or a Server Action's internals.
- Mutations from the browser go through Server Actions, never through a
  hand-rolled `fetch` POST to `/api`. Route handlers exist for webhooks
  and external clients. Sample: `sample/src/app/api/organizations/route.ts`
  (GET only, and it still requires `orgId`)
- Every mutation input is validated with Zod before any write, in
  `src/lib/`, not in the component. A validation failure is a rejected
  promise, never a half-written row. Sample: `createOrganizationSchema`
  in `sample/src/lib/organizations.ts`

## Auth and sessions

The sample ships **without** auth, deliberately: a copied auth snippet
is worse than no auth snippet. These rules apply the day you add it,
and the code goes in `src/lib/` behind `import "server-only"`:

- Sessions live in an `httpOnly`, `Secure`, `SameSite=Lax` cookie. Never
  in `localStorage` — anything in `localStorage` is readable by any
  script on the page, which is the whole of XSS.
- Never trust an `orgId` from the client. Look the session up, then
  derive the org from the session, then query with that `org_id`.
- Passwords are hashed with a slow, salted hash (Argon2id or bcrypt).
  Never store, log or return a password or a raw token.
- Every auth decision is a server-side check on every request, not a
  hidden button in the UI.

## Testing

- Unit tests cover every helper in `src/lib/` and every constraint in
  `schema.ts`: happy path, invalid input, missing foreign key, duplicate
  unique value. Sample: `sample/tests/lib.test.ts`,
  `sample/tests/db.test.ts` (7 tests, all passing)
- `server-only` throws when imported outside a Server Component, so
  tests alias it to an empty module. That alias lives in
  `vitest.config.ts` and in `tests/__mocks__/server-only.ts`, and in
  tests only — the real import stays live in the app.
- E2E specs run against the production build, never against `next dev`.
  A test that only passes in dev is not a test.
- `npm run build` and `npm test` both pass before a commit. A commit
  that breaks either is reverted first and discussed second.

## What we never do

- Never edit an applied migration. (It is already on someone's disk.)
- Never query without `org_id` on a tenant-owned table. (One missing
  filter is a cross-tenant data leak.)
- Never put a database call in a client component. (The bundle, and the
  secret, go to the browser.)
- Never store money as a float or an ID as an autoincrement integer in
  a URL. (Both fail silently and expensively.)
- Never `SELECT *` in a list query without a limit. (It is fine at 100
  rows and a pager-killer at 100,000.)
- Never commit `.env`, a database file, or a second lockfile.

## Quick-start verification (do this before you trust the template)

1. `cd sample && npm install && npm run db:migrate` — a database file
   appears and the migration applies with no errors.
2. `npm run smoke` — prints `CREATE / READ / UPDATE / DELETE` lines
   and ends with `SMOKE OK`.
3. `npm test && npm run typecheck && npm run build` — 7 tests pass,
   no type errors, and the production build serves `/` and
   `/api/organizations`. Verified 2026-12-02 on Node v24.22.1.

## better-sqlite3 (single server) vs Turso (edge)

The template above is written for better-sqlite3 on one server, which
is what the sample runs. The rules change if you move to Turso — decide
before you write code, not after:

| | better-sqlite3 (this template) | Turso / libSQL (edge) |
|---|---|---|
| Where the DB lives | One file on one server (`./data/app.db`) | Replicated SQLite, many read replicas |
| Driver | `better-sqlite3`, synchronous API | `@libsql/client`, async API |
| Transactions | Callback must be **synchronous** (see above) | Callback is `async`; sync assumptions break |
| Connection | One singleton per process (`src/db/client.ts`) | One client per request; no shared file handle |
| Writes | Single writer, WAL + `busy_timeout` covers it | Writes go to the primary only; replicas lag |
| Migrations | `drizzle-kit generate` + `db:migrate` on deploy | Same generator, but apply against the primary URL |
| `org_id` filtering, integer cents, text IDs | Unchanged | Unchanged — these rules are not driver-specific |
| What breaks on a move | — | Any code that assumes sync queries, a local file, or `better-sqlite3`-only pragmas (`synchronous`, `journal_mode` on a replica) |

If you expect more than one server, or reads from the edge, pick Turso
from the start and rewrite `src/db/client.ts` for `@libsql/client`:
`db.transaction` becomes async, the singleton becomes a per-request
client, and every test that opens `:memory:` needs a libSQL in-memory
equivalent. Do not "temporarily" run better-sqlite3 on two servers
behind a load balancer — the two files diverge silently and the first
you hear of it is lost writes.
