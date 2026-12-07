# CLAUDE.md — Next.js 15 + SQLite SaaS

This file is the repo's operating manual. Claude Code reads it first; follow
it. Every rule carries its reason — when you disagree with a rule, raise it in
the PR instead of silently routing around it.

## Stack & versions

| Piece | Choice | Why |
| --- | --- | --- |
| Framework | Next.js **15.5**, App Router | The App Router is where Next ships its features; `pages/` is maintenance mode. One router, one mental model. |
| UI | React **19** | Required by Next 15.5. Server components + server actions are the data and mutation story — no extra state layer. |
| Language | TypeScript **5.9**, `strict: true` | Strict from day one; retrofitting it is a tax you pay on every future PR. |
| Database | SQLite via **better-sqlite3 13** | One file, zero ops, and a synchronous driver: no async plumbing for reads, and `db.transaction(() => ...)` makes atomicity trivial. The whole database is one grep-able, copy-able file. |
| Validation | **zod 4** | One validation library for env, forms, and action boundaries; input types are inferred, never hand-duplicated. |
| Styling | **Tailwind CSS 4** | No CSS-naming debates, no dead-CSS audits; styles live next to the markup they style. |
| Tests | **node:test** (built-in) | Zero test dependencies. Node ≥ 22.18 strips types natively, so tests import `.ts` directly — no build step, no ts-jest. |
| Linting | ESLint **9** (flat config) + eslint-config-next | Catches unused vars, a11y regressions, and Next-specific footguns before review does. |
| Runtime | Node **≥ 22.18**, pnpm | 22.18 is the floor where type stripping is on by default. pnpm for fast, disk-cheap installs. |

Majors are pinned on purpose; minors float. Bump a major only in its own PR,
never bundled with a feature.

**Why not an ORM (Prisma, Drizzle, Kysely)?** SQLite *is* the database, so SQL
is the abstraction. An ORM adds a second query language with its own leaks
(N+1 queries, codegen drift, migration black boxes) and buys connection
pooling and Postgres support you don't need yet. When you eventually need
Postgres, the hand-written SQL in `db/queries/` mostly survives the move —
ORM-generated SQL rarely does.

## Dev commands

| Command | What it does |
| --- | --- |
| `pnpm install` | Install dependencies (first run only). |
| `pnpm dev` | Dev server with Turbopack + HMR. |
| `pnpm build` | Production build. |
| `pnpm start` | Serve the production build. |
| `pnpm lint` | ESLint over the whole repo. |
| `pnpm typecheck` | `tsc --noEmit` — the compiler as a linter. |
| `pnpm test` | `node --test tests/*.test.ts`. |
| `pnpm db:migrate` | Apply pending `migrations/*.sql`; idempotent, safe on every deploy. |
| `pnpm db:seed` | Insert demo data; idempotent, safe to re-run. |

First run in a fresh clone:

```sh
pnpm install
cp .env.example .env
pnpm db:migrate
pnpm db:seed
pnpm dev
```

**Definition of done:** `pnpm lint && pnpm typecheck && pnpm test` all green
before a change is called done; `pnpm build` green before merge. Why: these
four commands catch the large majority of mistakes in seconds, and an agent
that skips them ships fiction.

## Folder structure

```
app/                     routes: pages, layouts, route handlers, server actions
  api/health/route.ts      machine-facing endpoints (health, webhooks, cron)
  dashboard/               a real feature slice: its page + its server actions
  globals.css              the single Tailwind entry point
  layout.tsx               root layout — the only place <html>/<body> live
  page.tsx                 landing page
components/              shared presentational components (typed props, no data)
  user-card.tsx
db/                      everything that touches SQLite
  connection.ts            opens the database, sets pragmas; the only getDb()
  migrate.ts               the migration runner — importable, tested
  queries/                 one file per table: SQL + row types + functions
    users.ts
    projects.ts
lib/                     app-wide helpers that are neither db nor UI
  env.ts                   zod-validated process.env — the only env reader
migrations/              NNNN_slug.sql — one file per schema change, append-only
  0001_init.sql
  0002_sessions.sql
scripts/                 thin CLIs over db/ and lib/ (migrate, seed)
tests/                   node:test files, one per subject
  migrate.test.ts
  queries.test.ts
public/                  static assets, served as-is
data/                    the SQLite file — gitignored; state, not source
```

**Where new code goes** — when in doubt, let the import graph decide:

- New table → new `migrations/NNNN_*.sql` **and** `db/queries/<table>.ts`.
- New page → `app/<route>/page.tsx`, a server component.
- New form or mutation → server action in `app/<route>/actions.ts`.
- New webhook or external endpoint → `app/api/<name>/route.ts`.
- New shared UI → `components/<kebab-name>.tsx`.
- New env var → `lib/env.ts` **and** `.env.example`, in the same PR.

**Two import styles, on purpose:** code the bundler runs (`app/`,
`components/`) imports through the `@/` alias. Code Node runs directly
(`db/`, `lib/`, `scripts/`, `tests/`) uses relative imports with explicit
`.ts` extensions — Node's type stripper ignores `tsconfig.json` `paths`, so
`@/...` would not resolve there. Mixing them up produces an error at runtime,
not at build time, which is exactly why it's a rule.

## Naming conventions

- **Files and directories:** kebab-case (`user-card.tsx`). Why: shells, URLs,
  and imports all agree, and case-sensitivity bugs die across
  macOS/Linux/CI.
- **Components:** PascalCase exports, one per file — `user-card.tsx` exports
  `UserCard`. Why: the export name is the grep target; the file name stays
  shell-friendly.
- **Tables:** plural snake_case (`users`, `projects`). **Columns:**
  snake_case. **Foreign keys:** `<table>_id`. **Indexes:**
  `idx_<table>_<col>`. Why: SQL is the lingua franca of this repo; boring,
  consistent names make queries readable without IntelliSense.
- **Migrations:** `NNNN_slug.sql` — four-digit zero-padded, strictly
  increasing, slug names the change (`0002_sessions.sql`). Why: filename
  order *is* execution order; gaps, renumbering, or renames break that
  guarantee.
- **Query functions:** verb-first — `listUsers`, `getUserByEmail`,
  `createUser`, `updateUser`, `deleteUser`. Why: the name tells you the SQL
  shape before you open the file.
- **Env vars:** `SCREAMING_SNAKE_CASE`. Why: shell convention, unambiguous at
  call sites.
- **Tests:** `tests/<subject>.test.ts`, mirroring the module under test.
  Why: one place to look, one glob to run.

## SQL & migration conventions

- **Migrations are forward-only.** One file per change, named
  `NNNN_slug.sql`. Never edit an applied migration — a deployed database has
  already run it, so editing it lies to every fresh clone. A fix is a new
  migration, never an edit.
- **No down migrations.** Why: nobody tests them, so they rot; a corrective
  migration (or a restored dump) is honest about what actually happened.
- The runner (`db/migrate.ts`) applies pending files in filename order, each
  inside one transaction, recording names in `_migrations`. Re-running is a
  no-op — safe on every deploy, with no lockfiles or leader election.
- **All SQL lives in `db/queries/`, one file per table.** No SQL in pages,
  components, or actions. Why: one place to grep, review, and add indexes.
- **Parameterize everything** (`WHERE email = ?`). Never interpolate values
  into SQL strings. Why: injection-proof, and the statement cache works.
- **`RETURNING` over insert-then-select**: one round trip, one atomic
  snapshot of the row you just wrote.
- **Explicit column lists, never `SELECT *`.** Why: a schema change shouldn't
  silently change row shape under a typed function.
- **Timestamps are `TEXT NOT NULL DEFAULT (datetime('now'))`** — ISO-8601 UTC.
  Why: sortable, human-readable in any SQL client, and the few extra bytes
  per row buy debugging sanity.
- **Row types are declared in the same file as their queries.** Why: no
  codegen step to forget, so types and SQL cannot drift apart.
- **Pragmas are set once, in `db/connection.ts`**: `journal_mode = WAL`,
  `foreign_keys = ON`, `busy_timeout = 5000`. Why: they are per-connection
  settings, and `foreign_keys` defaults to OFF — the classic SQLite footgun.
- **Every query function takes an optional `db` handle**, defaulting to the
  shared connection: `listUsers(db = getDb())`. Why: tests inject `:memory:`,
  the app uses the file, and nothing needs mocking.

## Component patterns

- **Server components by default.** Add `"use client"` only when a component
  needs state, effects, event handlers, or browser APIs. Why: every client
  component ships JavaScript and gives up streaming and caching.
- **Data flows down.** Pages and route handlers call `db/queries/*` and pass
  typed props to presentational components. `components/` never imports
  `db/` or `lib/env.ts` for data — a type-only import of a row type is the
  one exception. Why: presentational components stay trivially testable and
  cacheable.
- **Mutations are server actions** (`"use server"`) in `app/<route>/actions.ts`:
  zod-parse at the top, call exactly one query, then `revalidatePath` the
  affected route. Why: form posts need no API layer to keep in sync.
- **`app/api/*/route.ts` is for machines** — webhooks, cron, health checks,
  external clients — not for the app's own UI. Why: the UI already talks to
  the database directly; a JSON layer in between is ceremony.
- **Pages that read the database export `const dynamic = "force-dynamic"`**
  until caching is a deliberate decision. Why: a prerendered page is a frozen
  snapshot of a live file, and stale snapshots are this stack's default
  failure mode.
- **Revalidate the path you changed**, not the whole site. Why: precision
  keeps other pages' caches alive and makes the UX predictable.
- **Presentational components take typed props and return markup** — see
  `components/user-card.tsx` for the shape. Why: one obvious template for
  the smallest unit of reuse.

## Environment & config

- **`lib/env.ts` is the only file that reads `process.env`**, and zod parses
  it at boot. Why: a missing variable fails at startup with a readable
  message, not at 3am inside a request handler.
- **`.env.example` is the contract; `.env` is private.** A PR that adds a
  variable updates both. Why: the example file is what the next clone — and
  the next agent — reads.
- **`DATABASE_PATH` defaults to `./data/app.db`**, and `data/` is gitignored.
  Why: the database is state, not source — created by `pnpm db:migrate`,
  never committed.

## Testing

- **node:test + `node:assert/strict`**, files in `tests/<subject>.test.ts`,
  run with `pnpm test`. Why: zero dependencies, native `.ts` support, and a
  runner that is part of Node — nothing to configure, upgrade, or pay for.
- **Database tests build a `:memory:` database and run the real migrations.**
  Never mock the database. Why: SQLite is fast enough to be real, and a mock
  only tests the mock.
- **Test queries, migrations, and actions** — not markup, until a component
  earns it. Why: the data layer is where bugs hide in this stack.
- **`scripts/` are thin CLIs** over `db/` and `lib/` functions; tests import
  the functions, never spawn the subprocess. Why: faster, and the CLI cannot
  drift from the logic it wraps.

## What we don't do (and why)

- **No ORM or query builder.** SQL is the abstraction — see Stack & versions.
- **No `pages/` router, no `getServerSideProps`/`getStaticProps`.** One
  router; legacy files would teach every new contributor the wrong one.
- **No fetching our own API from the client for first paint.** Server
  components read the database directly; a fetch round-trip to ourselves is
  latency with no benefit.
- **No default exports** — except Next's reserved files (`page.tsx`,
  `layout.tsx`, `route.ts`), which require them. Why: named exports grep,
  refactor, and tree-shake cleanly.
- **No barrel files** (`index.ts` re-exporting a folder). Why: they hide the
  dependency graph, slow builds, and invite circular imports.
- **No `SELECT *`, no string-built SQL, no `any`.** Each one defers a
  decision to runtime that should have been made at compile time.
- **No editing applied migrations, no down migrations.** Append-only
  history; see SQL & migration conventions.
- **No `process.env` reads outside `lib/env.ts`.** Unvalidated env is a
  landmine schedule.
- **No new runtime dependency without a sentence justifying it in the PR.**
  Why: every dep is supply chain and bundle weight; this stack is
  deliberately small.
- **No CSS-in-JS, no UI kit** until the design genuinely needs one. Why:
  Tailwind covers most SaaS UI at zero runtime cost.
- **No global client-state library** (Redux, Zustand, Jotai) until two
  components truly share mutable client state. Why: server state is the
  default state here.
- **No mocking SQLite in tests.** Real `:memory:` databases, real
  migrations.
- **No `console.log` outside `scripts/`.** CLIs talk to humans; the app talks
  to users.

## The Turso swap (when you outgrow the file)

Turso (libSQL) is the same SQL with a network attached. Swap when deployment
forces it — serverless platforms with no writable disk, readers in several
regions, or more than one writer process.

- **What changes:** `db/connection.ts` only — `@libsql/client` replaces
  `better-sqlite3`, and query functions become `async` (the client is
  async-only). Mechanical, one PR.
- **What doesn't change:** every `.sql` file, the migration runner, the
  folder layout, the naming rules, the tests' structure.
- **Why the swap is cheap:** SQL is the abstraction. This is the payoff of
  running without an ORM.
- **Don't swap early.** A local file beats a network round trip on latency
  and on simplicity. Move when the platform says so, not before.
