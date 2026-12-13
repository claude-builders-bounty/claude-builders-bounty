# CLAUDE.md

Context for an AI agent working in this repository. Read this before touching code.
Every rule below has a reason attached; a rule without one gets ignored the first
time it is inconvenient.

## Stack and versions

| Piece | Version | Why this and not the alternative |
|---|---|---|
| Next.js | 15 (App Router) | Server Components mean the database call can live in the page, so there is no API layer to keep in sync |
| React | 19 | Required by Next 15; `use client` is the boundary, not the default |
| SQLite | `better-sqlite3` | Synchronous driver: a `SELECT` returns rows, not a promise. In a server component that removes an entire class of "forgot to await" bugs |
| TypeScript | **5.9, pinned** — not 7 | Next 15 calls the TypeScript compiler API, which TypeScript 7's native compiler does not expose: installing 7 makes `next build` exit 1 with "TypeScript 7.0.2 is not supported by this version of Next.js". `strict: true` is the cheapest test suite you will ever own |
| Zod | 3 | Every value crossing a boundary (form, query string, env) is parsed, not asserted |

If Turso is used instead of a local file, everything below still holds except
the connection setup — see "Database" for the one place that changes.

## Commands

Pin the toolchain before anything else: `npm i -D typescript@5.9`. A fresh
`npm i -D typescript` today installs 7 and the build fails with a message about
the JavaScript compiler API — verified, not theoretical.

```bash
npm run dev         # http://localhost:3000
npm run build       # must pass before you claim anything works
npm run typecheck   # tsc --noEmit
npm test            # vitest
```

**Run `build`, not just `dev`.** `dev` compiles lazily and happily serves a page
that will fail in production because of a server/client boundary mistake. `build`
is the only command that proves the app actually compiles.

## Folder structure

```
app/
  layout.tsx              root layout; the only place <html> appears
  page.tsx                landing page (server component)
  (app)/                  authenticated area; the group keeps URLs clean
    layout.tsx            auth gate — redirects before any child renders
    dashboard/page.tsx
  api/
    webhooks/stripe/route.ts   the only route handler that writes money state
components/
  ui/                     dumb, reusable, no data fetching
  feature/                knows about one feature; may import from lib/
lib/
  db/
    index.ts              the ONE database handle
    schema.sql            the schema; migrations are derived from it
    migrations/           numbered .sql files, applied in order
  auth/                   session read/write, no UI
  env.ts                  Zod-parsed environment; import this, never process.env
db/                       local sqlite file (gitignored)
tests/                    vitest; mirrors the lib/ layout
```

**Rule: `lib/` never imports from `components/` or `app/`.** Dependencies point one
way only. When a helper in `lib/` needs to render something, it is not a helper,
it belongs in `components/feature/`.

## Database

`lib/db/index.ts` exports exactly one handle:

```ts
import Database from "better-sqlite3";
export const db = new Database(process.env.DATABASE_PATH ?? "db/app.sqlite");
db.pragma("journal_mode = WAL");
db.pragma("foreign_keys = ON");
```

Two pragmas, two reasons. WAL lets a read proceed while a write is in flight.
`foreign_keys` is **off by default in SQLite** — without it, an orphan row is
accepted silently and you find out weeks later.

With Turso, this file becomes the only one that changes:
`createClient({ url, authToken })` and every call site becomes `await`.

### Migration rules

1. **Migrations are append-only.** Never edit a migration that has run anywhere,
   not even to fix a typo. Add the next number.
2. **One concern per migration.** A migration that adds a table and backfills data
   cannot be rolled back independently.
3. **Every migration is reversible in principle** — if you cannot write the down
   statement, you do not understand the up statement yet.
4. **SQLite cannot drop or rename a column in place.** The pattern is: create
   `table_new`, `INSERT INTO table_new SELECT …`, drop the old, rename. Write all
   four statements or the data is gone.
5. **Timestamps are `TEXT`, ISO-8601, UTC.** SQLite has no date type, and
   `datetime('now')` returns local time in some builds — mixing the two produces
   rows that sort correctly and compare wrongly.
6. **No `DEFAULT` on a column you also write explicitly.** Two defaults, one row,
   silent surprise.

## Component patterns

- **Server component by default.** Add `"use client"` only when the file uses
  `useState`, `useEffect`, an event handler, or a browser API. The directive goes
  on line 1, above imports.
- **Data fetching belongs in the page, not in a component.** A component that
  fetches cannot be reused in a test without mocking the network.
- **One component per file, named after the file.** `UserCard.tsx` exports
  `UserCard`. Default exports make renaming a file a silent breaking change.
- **Props are an interface, not an inline type**, when there are more than two.
- **No `any`. Use `unknown` and parse it.** `any` disables the one tool that would
  have caught the bug.

## Naming

| Thing | Convention | Example |
|---|---|---|
| Files | kebab-case | `user-card.tsx` |
| Components | PascalCase | `UserCard` |
| Hooks | `use` prefix, camelCase | `useSubscription` |
| DB tables | snake_case, plural | `subscription_events` |
| DB columns | snake_case | `created_at` |
| Env vars | SCREAMING_SNAKE | `STRIPE_SECRET_KEY` |
| Server actions | verb + noun | `updateSubscription` |

**Booleans read as assertions**: `isActive`, `hasAccess`, `canRetry` — never
`active`, `access`, `flag`. `if (active)` is a sentence with the subject missing.

## What we don't do, and why

- **No `SELECT *`.** A column added later silently changes every response shape.
- **No business logic in a route handler.** Route handlers parse, delegate, respond.
  Anything else belongs in `lib/` where it can be tested without HTTP.
- **No `process.env` outside `lib/env.ts`.** One file parses the environment once, at
  startup, and fails loudly if a key is missing. Scattered reads fail at 3am in a
  request instead.
- **No client component for static content.** It ships JavaScript to render text
  that never changes.
- **No `useEffect` to fetch data that a server component could have fetched.** That
  is a waterfall the user pays for.
- **No migrations generated from a diff tool without reading the SQL.** SQLite's
  table-rebuild dance has dropped data for people who trusted the tool.
- **No mock database in tests when the real one is a file.** `new Database(":memory:")`
  is faster than your mock and does not drift from the schema.
- **`next-env.d.ts` is generated, never hand-written** — but a project whose
  `tsconfig.json` sets `types` explicitly must list `node`, `react`, `react-dom`,
  or every JSX element fails with `TS7026: no interface JSX.IntrinsicElements`.
  Verified by deleting the file's references.
- **No `console.log` in a merged file.** Use the logger; a`console.log` that reaches
  production is a data leak waiting for a request object.

## Before you say it works

1. `npm run typecheck` — clean.
2. `npm test` — run it, paste the output.
3. `npm run build` — this is the one that catches server/client mistakes.
4. If the change is visible in a browser, open it and click the thing.

"I could not run X because Y" is an acceptable answer. "It should work" is not.
