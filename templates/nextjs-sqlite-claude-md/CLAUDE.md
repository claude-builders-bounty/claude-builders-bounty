# CLAUDE.md — Next.js 15 + SQLite SaaS

> Opinionated, production-ready conventions for a SaaS app built with
> **Next.js 15 (App Router)** and **SQLite via better-sqlite3**.
> Drop this file at the project root as-is: Claude Code reads it at the
> start of every session. The rules below are **decisions, not suggestions**.
> If a request conflicts with one, follow the rule and state the conflict
> explicitly — do not silently improvise.
>
> Works on a greenfield project with no modification: scaffold with
> `npx create-next-app@15`, paste this file, copy the reference files from
> `templates/nextjs-sqlite-claude-md/reference/` (see that folder's README).

---

## 1. Stack & versions

| Concern        | Choice                                   | Why |
| -------------- | ---------------------------------------- | --- |
| Framework      | **Next.js 15.x, App Router only**        | Two routing paradigms double the mental model; RSC is the default way to render. |
| Runtime        | **Node.js >= 20.11**                     | Next 15's floor; better-sqlite3 is a native module and needs real Node, never edge. |
| Language       | **TypeScript, `strict: true`**           | No `any` (§11). Type errors are caught at `npm run typecheck`, not in prod. |
| DB driver      | **better-sqlite3 ^13**                   | See "Why better-sqlite3" below. |
| ORM            | **none**                                 | All SQL lives in `lib/db/queries/` (§4). An ORM hides the one thing we must see: the query. |
| Validation     | **zod (v4+)**                            | TS types vanish at runtime; every external boundary is parsed (§9). |
| Tests          | **Vitest + Testing Library (jsdom)**     | Fast, ESM-native, one runner for DB-integration and component tests. |
| Styling        | **Tailwind CSS v4**                      | What `create-next-app` ships. No CSS-in-JS: runtime cost for zero benefit here. |
| Package manager| **npm**                                  | Preinstalled everywhere; one lockfile format, no mixing. |

### Why better-sqlite3 (and when to switch to Turso)

better-sqlite3's **synchronous** API fits a single-server SaaS with a local
file DB: no async plumbing through every layer, transactions are plain
functions, and a single-file DB makes backup and reset trivial
(`cp app.db backup.db`). The trade-off is that it **blocks the event loop**,
so queries must stay short — never run it in a hot loop or on the edge.
All SQL is isolated in `lib/db/queries/` precisely so that moving to Turso /
libSQL for multi-region replicas later is a one-folder surgery, not a rewrite.

---

## 2. Dev commands

```bash
npm run dev            # dev server on http://localhost:3000
npm run build          # production build — must pass before "done"
npm run start          # serve the production build
npm run typecheck      # tsc --noEmit
npm run lint           # eslint
npm test               # vitest run (CI mode)
npm run test:watch     # vitest watch
npm run db:migrate     # apply pending migrations (node scripts/migrate.mjs)
npm run db:reset       # delete the DB file, re-run all migrations + seed
```

Rules:

- A task is not done until `typecheck`, `lint` and `test` pass — the CI will
  run them anyway; running them locally first is cheaper for everyone.
  **Why:** broken builds in `main` block every other change.
- `db:migrate` is non-interactive and idempotent: safe to run in CI.
  **Why:** a migration that needs a human prompt stalls deploys.
- Never edit `package-lock.json` by hand; use `npm i <pkg>`.
  **Why:** hand-edited lockfiles drift and break `npm ci`.

---

## 3. Folder structure

```
app/                      # routing ONLY: page/layout/route/loading/error
  api/                    # route handlers for EXTERNAL clients only (§7)
    health/route.ts
  (marketing)/            # route groups = layout buckets, not URLs
    page.tsx
  dashboard/              # authenticated area
    page.tsx
    projects/
      page.tsx
      actions.ts          # server actions colocated with the feature (§7)
      schema.ts           # zod schemas for this feature (§9)
      project-card.tsx
components/
  ui/                     # dumb primitives: Button, Input, Dialog — no data, no DB
  feature/                # feature components; kebab-case files, PascalCase exports
lib/
  db/
    index.ts              # singleton better-sqlite3 connection (§6)
    env.ts                # zod-validated env, fails fast at import (§9)
    queries/              # ALL SQL lives here, one file per table
      users.ts
      projects.ts
  log.ts                  # tiny leveled logger (no console.log in commits, §11)
migrations/               # numbered .sql files (§5)
  0001_init.sql
scripts/
  migrate.mjs             # migration runner (§5)
  seed.mjs                # dev seed data
```

Rules:

- `app/` holds routing files and their feature-local components/actions/schemas.
  **Why:** routes are composition; keeping them thin makes them reviewable.
- **No SQL outside `lib/db/queries/`.** Queries are exported named functions;
  pages and actions call functions, never `db.prepare` directly.
  **Why:** one place to audit, swap the driver, and test.
- Tests are colocated: `foo.ts` → `foo.test.ts` next to it.
  **Why:** no mirror tree to maintain; deleting a file deletes its tests.
- `scripts/` is ops tooling run by humans/CI — never imported by app code.
  **Why:** keeps the app bundle free of Node-only tooling.

---

## 4. Naming conventions

- **Files:** `kebab-case.tsx` / `.ts` for everything except Next's reserved
  names (`page.tsx`, `layout.tsx`, `route.ts`, `loading.tsx`, `error.tsx`).
  **Why:** uniform filenames make imports and grep predictable.
- **Components:** named exports, PascalCase (`ProjectCard`), no default
  exports (§8). **Why:** renames propagate safely; imports are greppable.
- **Server actions:** verb-first camelCase (`createProject`, `revokeApiKey`).
  **Why:** the call site reads like an API call.
- **Database:** tables plural snake_case (`users`, `subscriptions`); columns
  snake_case; FKs `<table>_id` (`user_id`); indexes `idx_<table>_<col>`;
  junction tables plural of both sides (`memberships`, never `user_team`).
  **Why:** SQL conventions are universal; SQLite doesn't care but reviewers do.
- **Types/interfaces:** PascalCase. **Zod schemas:** suffix `Schema`
  (`createProjectSchema`). **Why:** an import named `createProjectSchema`
  says what it is without opening the file.
- No abbreviations except the established ones (`id`, `url`, `api`).
  **Why:** grep-ability beats typing speed.

---

## 5. SQL / migration conventions

- **One file per change:** `migrations/0042_add_billing_period.sql`,
  4-digit zero-padded sequence. **Why:** order lives in the filename; the
  runner sorts lexicographically and that is the whole scheduling logic.
- **Migrations are append-only.** Once a file is merged, it never changes —
  fix forward with a new migration. **Why:** CI and every teammate already
  applied the old one; editing history creates silent schema drift.
- The runner (`scripts/migrate.mjs`) tracks applied files in a
  `_migrations(name TEXT PRIMARY KEY, applied_at TEXT NOT NULL)` table and
  applies each pending file **inside one transaction**.
  **Why:** an atomic file means no half-applied schema after a crash.
- **Additive by default:** new tables, new columns with defaults, new
  indexes. Destructive changes (`DROP`, renames) need an explicit human
  decision — write the additive migration and flag the destructive step.
  **Why:** SQLite `ALTER TABLE` is limited and there is no easy rollback.
- Every connection sets:
  ```sql
  PRAGMA foreign_keys = ON;
  PRAGMA journal_mode = WAL;
  ```
  **Why:** SQLite enforces FKs only when asked; WAL lets readers run while
  a write is in flight.
- **Dates:** `TEXT`, ISO-8601 UTC (`2026-12-14T09:30:00.000Z`).
  **Why:** ISO strings sort lexicographically = chronologically, and the
  UTC suffix kills timezone ambiguity. SQLite has no date type; don't
  invent one.
- **IDs:** `TEXT` UUIDs generated with `crypto.randomUUID()` in app code.
  **Why:** no enumeration, no insert round-trip to get the PK, safe to put
  in URLs.
- **Money:** `INTEGER` cents, never `REAL`. **Why:** floats lie about money.
- **Prepared statements only:** `db.prepare(sql)`. No string interpolation
  into SQL; the only acceptable dynamic part is a table/column name chosen
  from a hard-coded literal whitelist. **Why:** injection is the classic
  SQLite-era bug; ban the pattern, not just the worst cases.

---

## 6. Data access patterns

- **Singleton connection**, cached on `globalThis`:
  ```ts
  // lib/db/index.ts (reference implementation ships with this template)
  const globalForDb = globalThis as unknown as { __db?: Database };
  export const db = globalForDb.__db ?? openDb();
  if (process.env.NODE_ENV !== "production") globalForDb.__db = db;
  ```
  **Why:** Next dev hot-reload re-imports modules; without the cache you
  leak a native DB handle per reload.
- **Node runtime only** anywhere the DB is imported — never
  `export const runtime = 'edge'`. **Why:** better-sqlite3 is a native
  binding; edge runtimes cannot load it, and the failure is confusing.
- **Every query is a named exported function returning a typed row:**
  ```ts
  export function getProjectById(id: string): ProjectRow | undefined {
    return db.prepare("SELECT * FROM projects WHERE id = ?").get(id);
  }
  ```
  **Why:** typed at the boundary, testable without HTTP, and RSCs can call
  it directly.
- **Transactions** are synchronous closures:
  `db.transaction(() => { ... })()`. **Why:** the sync API makes atomic
  multi-statement writes trivial — this is most of why better-sqlite3 fits.
- **Reads in Server Components call query functions directly.** Never
  `fetch("/api/...")` from an RSC. **Why:** a self-fetch adds a network hop,
  loses types, and breaks streaming.
- Row types (`ProjectRow`) live next to their query file.
  **Why:** schema and row type change together, in one PR.

---

## 7. Mutations: server actions vs route handlers

Explicit criterion — pick by **who calls it**:

| Caller | Use | Why |
| --- | --- | --- |
| A form or UI in this app | **Server action** (`actions.ts` colocated in the feature folder, `"use server"`) | Typed, colocated with the UI, works with plain `<form action={...}>` (progressive enhancement). |
| Webhooks (Stripe, GitHub), mobile/CLI clients, cron jobs, file streams, health checks | **Route handler** (`app/api/**/route.ts`) | These are non-HTML external clients; `api/` is the door for the outside world. |

Rules:

- Every server action parses its input with zod **as its first statement**
  and returns `ActionResult`, never throws for expected failures:
  ```ts
  export type ActionResult<T> =
    | { ok: true; data: T }
    | { ok: false; error: string };
  ```
  **Why:** forms render `error` without try/catch noise; unexpected errors
  still bubble to `error.tsx` — a typed union for the expected, exceptions
  for the unexpected.
- Route handlers contain **no business logic** — they delegate to `lib/`
  functions that the server actions share. **Why:** one implementation,
  two doors; logic in handlers gets copy-pasted into actions later.

---

## 8. Component patterns

- **Server Components by default.** Add `"use client"` only when the
  component needs event handlers, `useState`/`useEffect`, or browser APIs.
  **Why:** every client component is bundle weight and a serialization tax.
- **Push boundaries to the leaves:** pages stay RSC, fetch data, and pass
  plain props down to the smallest possible client component.
  **Why:** minimizes the client graph and keeps data-fetching testable.
- **Named exports only** (Next's reserved files excepted). No `export default`.
  **Why:** renaming a component updates every import; default exports hide it.
- Props typed as `interface FooProps` above the component. **Never
  `React.FC`.** **Why:** `FC` fights generics, `children` and prop inference.
- **Client components never import from `lib/db/`.** Data arrives as props
  or via a route handler. **Why:** a native module in the client bundle
  fails the build, but the rule keeps the intent honest before the build does.
- Forms use server actions with `useFormStatus` / `useActionState` for
  pending state. **Why:** the framework already tracks it; `useEffect`-based
  submit dance is a bug factory.

---

## 9. Validation, env & errors

- **Parse every external boundary with zod:** action args, `searchParams`,
  webhook payloads, request bodies. **Why:** TypeScript types are erased at
  runtime; anything crossing a boundary is untrusted until parsed.
- Schemas colocate with the feature (`schema.ts` next to `actions.ts`).
  **Why:** schema and consumer change together, in one review.
- Env vars are read **only** through `lib/env.ts`, validated with zod at
  import time; the process fails fast with the exact missing key.
  **Why:** a config error surfaces at boot with a clear message, not at the
  first request of the first deploy.
- `NEXT_PUBLIC_*` is public by definition — anything secret stays server-only.
  **Why:** it is inlined into the client bundle at build time.
- Expected failures return `{ ok: false, error }`; unexpected ones bubble
  to `error.tsx` and are logged with context via `lib/log.ts`.
  **Why:** silent `catch {}` is how bugs go to prod.

---

## 10. Testing

- **Vitest** for units and DB-integration; **Testing Library + jsdom** for
  component behavior. **Why:** one runner, no Jest/RTL version matrix.
- DB tests run against **`:memory:`**, applying the real migration files via
  the runner's exported `applyMigrations(db, dir)` helper.
  **Why:** tests execute production SQL against an isolated fast DB; a
  broken migration fails the suite, not just the next deploy.
- Colocation: `foo.test.ts` beside `foo.ts`. **Why:** tests die with their file.
- Test queries, actions, pure `lib/` functions and key UI interactions.
  **Don't** test framework glue or Next internals. **Why:** those are
  already tested by the framework; retesting them is wasted budget.

---

## 11. What we don't do (and why)

- **No ORM / query builder.** SQL is the product surface here; the driver's
  prepared statements are already fast. Abstractions hide the query — the
  one thing you must be able to read, `EXPLAIN` and optimize.
- **No `any`, no `@ts-ignore`.** If unavoidable, `@ts-expect-error` plus a
  one-line reason. **Why:** `any` deletes the typecheck for a whole subtree.
- **No Pages Router, no `getServerSideProps`.** App Router only.
  **Why:** two paradigms means two ways to do everything and double the bugs.
- **No `useEffect` for data fetching.** RSCs fetch on the server.
  **Why:** client fetching adds waterfalls, loading spinners and cache bugs.
- **No string-built SQL.** **Why:** injection (see §5).
- **No `REAL` for money, no local-time storage.** **Why:** see §5.
- **No editing applied migrations.** **Why:** fix forward (§5).
- **No `console.log` in committed code** — `lib/log.ts` with levels, or nothing.
  **Why:** logs must be filterable and removable in one grep.
- **No committed `.db` files** — the data dir is gitignored; the DB is state,
  code is repo. **Why:** binaries in git bloat history and leak data.
- **No new heavy dependency** without a one-line justification in the PR.
  **Why:** bundle size and supply-chain cost are paid by every user.
- **No barrel `index.ts` re-export trees.** Direct imports.
  **Why:** barrels hurt tree-shaking and hide import cycles.
- **No sync busy-work** (polling loops, big CSV parsing) on the request
  path. **Why:** better-sqlite3 is synchronous; anything slow blocks every
  other request on the same process.

---

## 12. Definition of done

Before saying a task is complete, all of this must hold:

- [ ] `npm run typecheck`, `npm run lint`, `npm test` pass
- [ ] `npm run build` succeeds
- [ ] `npm run db:reset` applies all migrations on a fresh DB and seed runs
- [ ] Every external input added in this task is zod-parsed
- [ ] No new `any`, no new warnings, no committed `.db` or `console.log`
