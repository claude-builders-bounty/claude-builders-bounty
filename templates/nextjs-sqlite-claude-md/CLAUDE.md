# Next.js 15 + SQLite SaaS

Build for one Node server with a persistent local disk. The starter includes
users and projects. It has no login provider. Keep private routes closed
until you can verify a session on the server.

## Stack & versions

| Choice | Reason |
| --- | --- |
| Next.js 15 App Router, React 19 | Server Components read data directly. Server Actions handle browser forms. |
| Node 24.x, npm, TypeScript 5 strict | Match the native driver and test runner. Commit package-lock.json so npm ci reproduces installs. |
| SQLite via better-sqlite3 13 | Short synchronous transactions suit one local writer. Use the Node runtime wherever the driver loads. |
| Zod 4 | TypeScript cannot validate network data or environment variables at runtime. |
| Tailwind 4, Vitest 5 | Reuse the scaffold's styles and run the actual migration SQL in tests. |

## Defaults for new features

- Start with the smallest end-to-end feature. State reversible assumptions
  in the plan so reviewers can change them. Keep third-party services and
  optional business rules out of scope until the product requires them.
- Use a server-only `getSession(): Promise<{ userId: string } | null>` in
  `lib/auth/session.ts`. Until a provider is configured, return null, deny
  private requests and inject test sessions only in tests. Feature work
  can proceed without choosing a vendor or exposing demo accounts.
- For billing, start with internal drafts in USD cents. Use a unique
  per-user sequence for display numbers and UUIDs for references. Defer
  tax, discounts, issuing documents and collecting payment to separate
  requirements because they depend on the merchant and jurisdiction.
- Preserve financial history. Restrict deletion of referenced users and
  archive records instead of cascading through the billing tables.

## Commands

Run from the app root. Bootstrap installs dependencies, migrates, seeds and
runs the typecheck and tests. On a fresh clone start with `npm ci`.

```sh
npm run db:migrate         # apply pending files to DATABASE_PATH
npm run db:seed "--" --demo  # optional local demo rows, safe to repeat
npm run dev                # http://localhost:3000
npm run test:watch         # interactive Vitest
npm run typecheck          # tsc --noEmit
npm run lint               # ESLint
npm test                   # Vitest, once
npm run build              # Next production build
```

Before handing off, run typecheck, lint, test and build. Exercise schema
changes on a fresh temporary database and on a copy of the previous schema.
Never reset a working database to verify a change.

## Folder structure & naming

```text
app/                       routes, layouts and route-specific UI
  dashboard/projects/      page.tsx, actions.ts, schema.ts and feature UI
  api/                     route.ts for external HTTP interfaces
components/ui/             shared presentational primitives
lib/                       shared domain logic
  env.ts                   validated server configuration
  db/index.ts              connection reused across dev hot reloads
  db/queries/projects.ts   typed, session-scoped project operations
migrations/                ordered schema changes
scripts/                   CLI entry points for migrations and demo data
tests/                     cross-module integration tests
```

- Use kebab-case filenames and Next's reserved route names so routes remain discoverable.
- Use named PascalCase exports for components and types. Keep default exports
  for Next entry points that require them. Name actions verb-first (`createProject`)
  and schemas `*Schema` to distinguish validation from execution.
- Colocate feature logic and unit tests (`schema.test.ts`) with their route.
  Promote shared logic into `lib/` when another caller needs it.
- Keep application SQL in `lib/db/queries/`, one module per main table, so
  ownership checks are easy to audit. Connection pragmas, migrations,
  CLI tooling and test fixtures may use SQL directly.

## SQL / migration conventions

1. Append `migrations/NNNN_verb_object.sql`, e.g. `0002_add_invoices.sql`.
   Use the next unused four-digit number above the current maximum. Never
   edit or rename applied files. The ledger records names, not content.
2. Prefer additive changes (tables, indexes, nullable columns or safe defaults)
   so old readers keep working. Get approval for destructive changes and
   plan a backfill and cutover before removing old fields.
3. Use plural snake_case tables, semantic junction names (`memberships`),
   snake_case columns and `idx_<table>_<column>` indexes on foreign keys.
   Use `id TEXT PRIMARY KEY NOT NULL` with `crypto.randomUUID()` because
   SQLite permits null in some primary keys. Link owners with
   `user_id TEXT NOT NULL REFERENCES users(id)` to survive email changes.
4. Store money as integer minor units with currency for exact arithmetic.
   Write timestamps as UTC ISO strings (`new Date().toISOString()`) so text order matches time.
5. The runner checks `_migrations` inside an IMMEDIATE transaction per file,
   executes the SQL, then records the name atomically. Omit transaction
   control from SQL files. Use one deploy migrator. On `SQLITE_BUSY` after
   the five-second wait, resolve contention and rerun the migration command.
6. Enable foreign keys and WAL on every file connection to enforce relations
   and allow readers during writes. Keep `db.transaction(fn)` callbacks short
   and synchronous. Network calls inside them hold locks or escape atomicity.
7. For live backups, `await db.backup(destination)` to a fresh path and
   test a restore. Copying just the main file can omit committed WAL frames.

## Data access & authorization

- Authenticate every private page, action and handler on each request.
  Derive `userId` from a verified server session. Never trust an owner
  from form fields, JSON or URL parameters. Check permissions before writes.
- Pass that session to `projectsForSession(session)`. Scope lists, lookups,
  updates and deletes by `user_id` in SQL. Take ownership for inserts from
  the session. Treat an inaccessible row like a missing row to avoid leaks.
- Bind values with prepared statements. If sorting is dynamic, map allowed
  keys to literal SQL fragments. Bound parameters cannot represent identifiers.
- Type the bind tuple and result row. For example, inside a session-scoped
  query with `db`, `ProjectRow` and the verified `userId` in scope:

```ts
const projects: ProjectRow[] = db.prepare<[string], ProjectRow>(
  "SELECT id, name, user_id, created_at FROM projects WHERE user_id = ?",
).all(userId);
```

## Component patterns

- Keep pages as Server Components. Call query functions directly to avoid
  an HTTP round trip. A DB read alone can be prerendered. Set
  `export const dynamic = "force-dynamic"` on private or live DB pages
  and do the session check before querying. Never share cached private results.
- In Next 15 await `params`, page `searchParams`, `cookies()` and `headers()`
  before reading values. Validate route and query inputs with Zod.
- Put `"use client"` on interactive leaves for state, events and browser APIs.
  Pass minimal serializable props so secrets and native dependencies stay
  server-side. Never import DB or environment modules into client code.
- For first-party UI mutations, colocate `"use server"` actions in `actions.ts`.
  Authenticate, parse allowed fields with Zod, authorize, write, then call
  `revalidatePath` for affected pages after commit to refresh stale views.
- A direct `<form action={save}>` expects `save(data: FormData): Promise<void>`.
  For inline validation, export a server action with signature
  `save(previous: State, data: FormData): Promise<State>` and use this client pattern:

```tsx
"use client";
import { useActionState } from "react";
import { save } from "./actions";

type State = { error: string | null };
export function ProjectForm() {
  const [state, submit, pending] = useActionState<State, FormData>(save, { error: null });
  return <form action={submit}>
    <input name="name" required />
    <button disabled={pending}>Save</button>
    <p role="alert">{state.error}</p>
  </form>;
}
```

- Use Route Handlers for webhooks, external clients or streams that need HTTP
  semantics. Delegate to the same domain functions as actions. Rate-limit
  expensive public operations before doing work. Verify Stripe signatures on
  the raw body with the endpoint secret before trusting or parsing events.
  Validate payloads and deduplicate event IDs to make retries safe.

## Configuration & tests

- Read server config via `lib/env.ts`. Next loads env files automatically.
  CLI scripts use `@next/env` first. Set `DATABASE_PATH` in `.env.local`
  (default `./data/app.db`), resolved from the app root. Use the same
  `NODE_ENV` for CLI and app. Keep secrets out of `NEXT_PUBLIC_*` and logs.
- Return safe validation errors as state. Let unexpected failures reach
  the route error boundary and record redacted diagnostics server-side.
- Run `applyMigrations` against `:memory:` with the real SQL. Check essential
  tables, ledger order, idempotency, rollback and constraint codes. Exercise
  actual queries with two owners to catch cross-account access.
- Test actions with invalid and unauthorized input. For the first DOM tests
  add `@testing-library/react`, `@testing-library/dom` and `jsdom` as dev
  dependencies and select the jsdom environment for those files.

## What we don't do (and why)

- No ORM or query builder. Keep the SQL and its owner predicates visible.
- No Pages Router or initial data fetching in effects. One server read path
  avoids duplicate loading and authorization logic.
- No `any` or `@ts-ignore` to conceal a mismatched query or action signature.
- No committed databases, WAL files or local env files. They can contain private data.
- No ephemeral or shared network disk for this SQLite setup. A move to remote
  storage requires revisiting async callers, transactions and migration tooling.
