# Project conventions

Next.js 15 App Router on one Node process, one SQLite file on disk, one VPS.
These are the rules for this repo, not suggestions.

## What this project is

A multi-tenant SaaS. An organisation (tenant) signs up, invites its people, and
manages its own records; every row a user can see belongs to their tenant. The
first shipped feature is invoicing, so the examples below use invoices — the
rules apply to every table.

Billing is not built yet. When it is: Stripe Checkout plus a webhook; no card
form and no card data in this app. Users sign in with email + password
(Auth.js Credentials) and a session cookie. Sign-up creates the tenant and its
first owner in one transaction; email verification and password reset are not
built yet.

## Stack (pinned — do not swap without asking)

| Package | Pin | Why |
|---|---|---|
| `next` | 15.5.29 | 16 is current; this template stays on 15 until the App Router + better-sqlite3 path is re-tested on 16. App Router and RSC only. |
| `react` / `react-dom` | 19.1.0 | The pair `create-next-app@15.5` writes; RSC and `useActionState` need 19. |
| `typescript` | 5.9.3 | Strict mode. TS 7 is out but `eslint-config-next@15` is not tested against it. |
| `better-sqlite3` | 12.11.1 | Synchronous driver with no async ORM in between; 12.x keeps Node 20 support. |
| `next-auth` | 5.0.0-beta.32 | Auth.js v5 with the Credentials provider. v4 docs describe a different API — do not mix them. |
| `tailwindcss` | 4.3.5 | v4 is CSS-first (`@import "tailwindcss"`), with `@tailwindcss/postcss` 4.3.5 and no `tailwind.config.ts`. |
| `vitest` | 3.2.7 | Unit tests. 3.x keeps Node 20; 4 and 5 require Node 22. |
| `@playwright/test` | 1.65.2 | One Chromium happy path; no cross-browser matrix. |
| `zod` | 4.6.7 | One schema library for forms, env and route input. |
| `pnpm` | 11.28.5 | `packageManager` in `package.json`; the lockfile is committed. |

Node 20+ (22 LTS recommended), 64-bit. ESLint 9 with `eslint-config-next@15.5.29`
handles lint; the lockfile is the source of truth for transitive pins.

## Commands

```bash
pnpm install
pnpm dev          # http://localhost:3000 — Turbopack
pnpm build        # production build; must pass before a PR
pnpm start        # run the production build
pnpm lint         # eslint
pnpm typecheck    # tsc --noEmit
pnpm test         # vitest run
pnpm test:e2e     # playwright, chromium
pnpm db:migrate   # apply migrations/*.sql in order
pnpm db:seed      # local fixtures
pnpm db:reset     # delete .data/dev.db, migrate, seed — dev only
```

`db:reset` asserts the resolved `DATABASE_PATH` starts with `.data/` before it
deletes anything; do not add a bypass.

## Local dev hygiene

Node 20+ (22 LTS). Commit `.env.example` with every key the app reads and no
values; `.env.local` stays untracked. `.gitignore` has `.data/` and `*.db`.
Because a fresh clone must not need the previous owner's database or a guess at
which variables exist.

## Where things live

```
app/
  layout.tsx
  page.tsx
  sign-in/page.tsx
  invoices/
    page.tsx              server component: fetch, then render
    actions.ts            server actions for this route only
  api/
    health/route.ts       route handlers: parse, authorize, call lib/
auth.ts                   Auth.js providers, callbacks, session shape
lib/
  db/
    client.ts             the one better-sqlite3 handle + pragmas
    migrate.ts            reads migrations/*.sql, records schema_migrations
    seed.ts
    queries/              all SQL; one file per table
      invoices.ts
  auth/                   session helpers; the only place that calls cookies()
  env.ts                  zod-validated process.env, exported as `env`
  result.ts               Result<T, E> and helpers
components/               client components; "use client" only when needed
migrations/
  0001_create_invoices.sql
tests/
  fixtures.ts
  unit/invoices.test.ts
  e2e/sign-in.spec.ts
.data/                    SQLite files (dev.db) — gitignored, never commit
```

Root config is limited to `next.config.ts`, `tsconfig.json`,
`postcss.config.mjs`, `eslint.config.mjs`, `package.json`.

## Data rules

1. **`id TEXT PRIMARY KEY` holds a 128-bit random id.** App code uses
   `crypto.randomUUID()` (canonical UUID); rows inserted directly in SQL default
   to `lower(hex(randomblob(16)))`. Ids are opaque — never parse them.
   Because sequential ids leak row counts and invite enumeration across tenants.
2. **Every table is `STRICT` and has `created_at` / `updated_at` as ISO-8601 UTC
   text**, defaulting to `(strftime('%Y-%m-%dT%H:%M:%fZ','now'))`.
   Because non-STRICT SQLite happily stores `'banana'` in an INTEGER column, and
   local-time strings sort wrong twice a year.
3. **Migrations live in `migrations/NNNN_short_description.sql` and are
   append-only.** Never edit a migration that has run anywhere; add the next
   number. Because dev and prod must reach the same schema by replaying files in
   order.
4. **`pnpm db:migrate` is `lib/db/migrate.ts`:** read `migrations/*.sql` sorted by
   filename, run each unapplied file and its `schema_migrations` insert inside one
   transaction, skip names already recorded. Because no ORM owns this schema; a
   tiny runner is auditable in one sitting.
5. **No SQL outside `lib/db/queries/`.** Components, actions and route handlers
   call query helpers. Because a column rename should break one file, not ten.
6. **SQLite pragmas are set once in `lib/db/client.ts`:** `journal_mode = WAL`,
   `foreign_keys = ON`, `busy_timeout = 5000`. Because SQLite ships foreign keys
   off, and the rollback journal blocks readers behind a writer.
7. **Any write touching two tables goes through `db.transaction()`.**
   Because a crash between statements otherwise leaves a half-written pair.
8. **List columns explicitly; never `SELECT *`.** Because `*` changes shape when
   a column is added and drags blobs into memory that nobody reads.
9. **Every read of tenant data filters by `tenant_id` from the session.**
   Because there is no row-level security; one missing WHERE is a cross-tenant
   leak.

### Migration example

```sql
-- migrations/0001_create_invoices.sql
-- 0000_create_tenants.sql has already run; migrations only append.
CREATE TABLE invoices (
  id           TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
  tenant_id    TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
  number       TEXT NOT NULL,
  amount_cents INTEGER NOT NULL CHECK (amount_cents >= 0),
  status       TEXT NOT NULL DEFAULT 'draft'
               CHECK (status IN ('draft', 'sent', 'paid', 'void')),
  created_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  updated_at   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
) STRICT;

CREATE INDEX idx_invoices_tenant_status ON invoices (tenant_id, status);
CREATE UNIQUE INDEX uniq_invoices_tenant_number ON invoices (tenant_id, number);
```

`schema_migrations(name TEXT PRIMARY KEY, applied_at TEXT NOT NULL)` is created by
the runner. `updated_at` is set by the query helper on every UPDATE — no triggers.

## Conventions

- TypeScript `strict`; no `any`, no `as unknown as`. Because every cast moves a
  runtime error one layer away from the bug.
- Server Components fetch; client components take props; no `useEffect` data
  fetching. Because the database is only on the server, and client JS is the
  slowest part of the page.
- Mutations go through Server Actions or route handlers, never `fetch()` from a
  client component to this app's own API. Because that adds a hop, a second auth
  surface, and a second copy of the validation.
- Dates are ISO-8601 UTC strings; format them in the component that renders them.
  Because lexicographic order then equals chronological order, and DST never
  enters the database.
- Money is integer cents; never floats. Because `0.1 + 0.2 !== 0.3`, and rounding
  belongs in one formatter, not in every query.
- Errors use `Result<T, E>` from `lib/result.ts` —
  `{ ok: true; value: T } | { ok: false; error: E }`; only route handlers
  translate a `Result` into an HTTP status. Because thrown errors crossing the
  RSC/action boundary are replaced with a generic message in production.
- Env comes from `env` in `lib/env.ts`; never read `process.env` elsewhere.
  `DATABASE_PATH` defaults to `.data/dev.db` there. Because a missing variable
  then fails once at startup with its name, instead of as `undefined` in the
  tenth query.
- Every Server Action and route handler re-checks the session and derives
  `tenant_id` from it; never trust `tenant_id` from `FormData` or a query string.
  Because those handlers are public endpoints — the page-level guard does not run
  for them.
- No barrel files. Because they create import cycles and make the bundle graph
  unreadable to save one line in an import.

## Naming

- Files are `kebab-case.ts`; React components are `PascalCase.tsx`; route folders
  are the URL path. Because case-insensitive checkouts (macOS, Windows) otherwise
  produce two files that collide on CI.
- `migrations/NNNN_short_description.sql` is the one exception: numeric prefix for
  replay order, then `snake_case`. Because migrations must sort by order, not
  alphabetically by topic.
- DB: tables `snake_case_plural` (`invoices`, `line_items`); columns
  `snake_case`; foreign keys `<table_singular>_id`; indexes `idx_<table>_<cols>`;
  unique constraints `uniq_<table>_<cols>`. Because guessing between `invoiceId`
  and `invoice_id` costs a schema read every single time.
- TypeScript: exported types `PascalCase` (no `I` prefix); booleans `is/has/can`;
  query helpers `verbNoun` (`listInvoices`, `getInvoice`, `createInvoice`).
  Because the name should state the return shape and the side effect before you
  open the file.
- Server Actions live in `app/<route>/actions.ts` and are named
  `verbNounAction`. Because co-location keeps the action next to its form, and
  the suffix separates it from the query helper in an import list.
- Env vars are `SCREAMING_SNAKE`; browser-visible ones start with
  `NEXT_PUBLIC_`. Because that prefix is the only thing that inlines a value into
  the client bundle — a secret without it is a secret on the client.
- CSS is Tailwind utilities; extract a component after the third repetition.
  Because a custom class name is one more thing to name, and this app has few
  bespoke visuals.

## Component patterns

- One async server component per page owns the fetching and passes plain,
  serialisable data down. Client islands are leaves with `"use client"` and
  receive props only. Because client components ship JS and cannot read SQLite.
- Loading uses `loading.tsx` / `<Suspense>`; failures use `error.tsx`. Because a
  route-level boundary keeps one broken query from blanking the whole app.
- Forms. `action={serverAction}` throws away the return value, so a returned
  `Result` never reaches the page. Two shapes only: on success the action calls
  `revalidatePath()` or `redirect()` and returns nothing; when validation errors
  must render, the action returns `FormState` and a client wrapper reads it with
  `useActionState`.

  ```tsx
  'use client';
  import { useActionState } from 'react';
  import { createInvoice, type FormState } from './actions';

  export function InvoiceForm() {
    const [state, formAction, pending] = useActionState<FormState, FormData>(
      createInvoice, { ok: true },
    );
    return (
      <form action={formAction}>
        {/* inputs; render state.fieldErrors?.[name] next to each one */}
        <button disabled={pending}>Save</button>
      </form>
    );
  }
  ```

  Because React only surfaces an action's return value through
  `useActionState`; giving the action to `action={...}` discards it.
- Lists are server-rendered with the row id as `key`; client-side sort or filter
  only when the whole set is already in memory (under ~200 rows). Because an
  index key makes React reuse the wrong row after a delete.
- Navigation uses `<Link>`; a mutation ends in `redirect()` from
  `next/navigation`, not `router.push()` in an effect. Because the server must
  finish the write before the next page reads it.

## Next.js + SQLite gotchas

- **The native module must stay external.** In `next.config.ts`:

  ```ts
  const nextConfig = { serverExternalPackages: ['better-sqlite3'] };
  ```

  Because the bundler otherwise traces a `.node` binary and the build dies with
  "Could not locate the bindings file". The old
  `experimental.serverComponentsExternalPackages` key does nothing on 15.
- **One handle across HMR.** Cache the connection on `globalThis` in
  `lib/db/client.ts`, or every dev edit opens another handle until `SQLITE_BUSY`:

  ```ts
  declare global {
    // eslint-disable-next-line no-var -- one handle per process
    var __db: Database.Database | undefined;
  }
  export const db = globalThis.__db ?? openDatabase();
  if (process.env.NODE_ENV !== 'production') globalThis.__db = db;
  ```

  Because HMR re-evaluates modules but not the process.
- **A static prerender has no database.** Any page or GET route handler that
  reads SQLite must opt out: `export const dynamic = 'force-dynamic'` on the
  segment, or `await connection()` from `next/server` (or `unstable_noStore()`)
  before the first query. Because `next build` runs on a machine without
  `.data/dev.db` and would otherwise bake build-time rows into a static page.
- **Actions are public endpoints.** Re-check the session and tenant ownership at
  the top of every action, even when the page rendering the form is guarded.
  Because an action is a POST URL anyone can call; the page's redirect never runs.
- **Node runtime only.** Never add `export const runtime = 'edge'` to anything
  that imports `lib/db`. Because better-sqlite3 is a native addon that needs
  `fs`, and the edge runtime has neither.
- **Keep write transactions synchronous and short.** Never `await` a fetch or an
  email inside `db.transaction()`. Because SQLite has one writer, and a
  transaction held over network I/O blocks every other write.

## Testing

- A bug fix starts with a failing test named after the issue. Because a fix
  without a test is a fix that returns.
- Every new query helper gets a happy path and a wrong-tenant case. Because
  tenant isolation is the one guarantee SQLite cannot enforce.
- Unit tests use `:memory:` and run the real `migrations/*.sql` first. Because
  the test then exercises the DDL that ships, not a hand-written copy.
- Fixtures live in `tests/fixtures.ts`; unit tests never touch the network.
  Because a test that needs Wi-Fi fails in CI for the wrong reason.
- One Playwright path: sign in → create an invoice → see it listed. Because e2e
  proves the wiring; branches belong in unit tests.

## What we don't do (and why)

- **No ORM.** `better-sqlite3` is synchronous and the query helpers are a few
  dozen lines per table; an async ORM hides the one call that must stay under
  50 ms.
- **No `useEffect` data fetching and no DB access from the browser.** The file
  never leaves the server, and the client bundle stays small.
- **No `SELECT *` and no raw SQL outside `lib/db/queries`.** A column rename
  should fail in one place, not ten.
- **No floats for money and no local-time dates.** Integer cents and ISO-8601
  UTC; conversion happens where the value is rendered.
- **No `db:reset` outside `.data/`, no long transactions, no SQLite calls inside
  a streaming response.** SQLite has one writer, and a held cursor delays every
  other request.
- **No serverless hosting with an ephemeral filesystem.** The database is a file
  that must survive a deploy; one VPS with a mounted volume is the target.
- **No barrel files and no premature abstractions.** Three similar lines beat a
  generic "manager" module nobody can trace.

## Definition of done

`pnpm lint && pnpm typecheck && pnpm test && pnpm build` pass locally. A schema
change includes its migration in the same PR. The PR description states the
user-visible change in one sentence.

## Customise this file

These are the only supported variations. Edit these paragraphs; keep the rules.

- **Auth provider.** This file assumes Auth.js v5 Credentials (email + password,
  hashed with argon2id). Adding GitHub or Google is a provider entry in
  `auth.ts`; keep `lib/auth/` the only reader of the session cookie.
- **Single-tenant.** If every user owns only their own rows, replace `tenant_id`
  with `user_id` everywhere and keep the rule that every read filters by the
  session's owner.
- **Postgres or MySQL.** Replace `lib/db/client.ts` and every helper in
  `lib/db/queries/`; delete the SQLite pragmas and the gotchas section; keep the
  query-helper boundary, migration ordering and explicit column lists.
- **An ORM.** This template has none on purpose. If you adopt one, delete the
  no-ORM rule and let the ORM own migrations; do not run both systems.
- **Tailwind v3.** v4 is CSS-first and has no config file. On v3, pin 3.4 and add
  `tailwind.config.ts`; the utility-first rule is unchanged.
- **npm or yarn.** Replace the `pnpm` commands and remove `packageManager` from
  `package.json`; everything else stands.
