# CLAUDE.md — Next.js 15 + SQLite SaaS

This file is the contract for this repo. Read it before the first edit.
If a rule here is wrong for the task in front of you, change this file in the
same PR and say why — do not silently break it.

Scope: a multi-tenant SaaS web app — Next.js 15 App Router on the front,
SQLite (better-sqlite3) on the back, one Node process, one data file.
If the project is not that, stop and ask the human before applying this file.

---

## 1. Stack & versions

Pin these ranges. Upgrading a major is its own PR with the lockfile committed.

| Layer      | Choice                        | Why this one |
|------------|-------------------------------|--------------|
| Runtime    | Node 22 LTS (CI), >= 20.11    | Next 15 requires >= 18.18, but better-sqlite3 13 ships prebuilt binaries per Node ABI; 22 LTS is the ABI with the longest support window. |
| Framework  | `next` 15.5.x, App Router only | Server Components + Server Actions remove the need for a separate API layer in a small SaaS. Pages Router is not an option — two routers means two data-fetching models. |
| UI         | `react` / `react-dom` 19.x  | App Router on 15 targets React 19; running React 18 here produces peer warnings and disables `useActionState`. |
| Language   | `typescript` 5.9.x, `strict: true` | SQLite rows are untyped at runtime; the compiler is the only thing standing between a renamed column and a 500. |
| DB driver  | `better-sqlite3` 13.x       | Synchronous and prepared-statement-first. In a single-process app it is faster and simpler than an async driver that wraps the same file lock. |
| Validation | `zod` 4.x                    | Every value crossing the server boundary (action input, env var, query param) is parsed once, at the boundary, into a typed value. |
| Styling    | `tailwindcss` 4.x            | CSS-first config (no `tailwind.config.js`); one stylesheet, no runtime CSS-in-JS cost in Server Components. |
| Tests      | `node --test` + plain Node scripts | Nothing to configure, nothing to keep in sync with the bundler, runs offline. |

One driver, one ORM decision, one router. Two of anything = two sets of bugs.

### Why `typescript` 5.9 and not 7

`next build` does not bring its own type checker for this project: it loads
`next.config.ts` and reads the tsconfig through TypeScript's **JavaScript
compiler API** (`ts.sys`, `ts.createProgram`). TypeScript 7 is the native (Go)
compiler — its npm package is a thin wrapper that no longer exposes that API
(`typeof require('typescript').sys === 'undefined'`). The failure lands before
any of your code is read:

```
⨯ Failed to load next.config.ts, see more info here https://nextjs.org/docs/messages/next-config-error

> Build error occurred
[TypeError: Cannot read properties of undefined (reading 'fileExists')]
```

Exit code 1, with nothing in the config to fix. 5.9.x is the last line that
still ships the JS API Next 15 calls, which is why the range above is `5.9.x`.

That matters at install time too: `npm i -D typescript` in a package that does
not already depend on TypeScript resolves `latest` — currently 7.x — so the
command that looks the most versionless is the one that picks the wrong major.

```
npm i -D typescript@5.9     # what you want
npm i -D typescript         # today: 7.x, and `next build` exits 1
```

### `next-env.d.ts` and the `types` array

`next dev` / `next build` write `next-env.d.ts` (git-ignored) and `include`
keeps it in the program; that file is what pulls in `next` and
`next/image-types/global`, and `@types/react` usually arrives through the
`import` every component already has. The JSX intrinsics
(`JSX.IntrinsicElements`) live in `@types/react`, so they go missing exactly
when nothing in the program reaches it.

A `"types": [...]` array is not additive: it replaces the automatic `@types/*`
inclusion with precisely the packages you name. Name `node` alone and a `.tsx`
whose JSX imports nothing from React reports one error per element:

```
components/thing.tsx(4,10): error TS7026: JSX element implicitly has type 'any' because no interface 'JSX.IntrinsicElements' exists.
```

The default — no `types` key at all — is the correct one for this stack. If
some tool forces the key to exist, name all three:
`"types": ["node", "react", "react-dom"]`, and keep `next-env.d.ts` in
`include`.

---

## 2. Folder structure

```
app/                     Routes only. A file here is a URL or a URL's behaviour.
  layout.tsx             Root shell. Server component, never fetches domain data.
  page.tsx               Marketing/landing route.
  projects/
    page.tsx             Server component: reads via db/queries, renders.
    actions.ts           'use server' mutations for this segment.
    loading.tsx          Suspense fallback for the segment.
    error.tsx            Segment error boundary ('use client' is required by Next).
  api/health/route.ts    Liveness probe. The only route handler allowed to be this thin.
components/              Reusable UI. Presentational, no db import, no process.env.
db/
  client.ts              The single connection + pragmas. The only place better-sqlite3 is constructed.
  migrate.ts             Migration runner (checksummed, transactional).
  queries/               All SQL. One file per table/aggregate.
    projects.ts
lib/                     Pure functions + boundary parsing (env, ids, money, dates).
migrations/              NNNN_snake_case.sql, forward-only, applied in filename order.
scripts/                 Operator entry points (migrate, seed, reset) — runnable with plain node.
test/                    Tests and verification harnesses. Offline only.
data/                    SQLite files at runtime. Git-ignored. Never committed.
```

Rule: a route file may import from `db/queries`, `lib`, `components` —
`components` may never import from `db`, `app`, or `scripts`.
Why: it is the only dependency direction that keeps a component testable
without a database and keeps SQL out of the render path.

No `src/`. One top-level folder per concern is enough at this size, and `src/`
only adds a path segment that every import has to repeat.

---

## 3. Naming conventions

| Thing | Convention | Example | Why |
|---|---|---|---|
| Files/folders | kebab-case | `new-project-form.tsx` | Case-insensitive file systems (macOS/Windows) make PascalCase files collide; git sees a rename nobody meant. |
| Components | PascalCase export | `export function ProjectCard()` | Matches JSX usage exactly, so a grep for `<ProjectCard` finds the definition. |
| Functions/vars | camelCase | `listProjectsForUser` | One convention, no debate. |
| Hooks | `use*` | `useProjectFilter` | The linter and React DevTools both key off the prefix. |
| Server actions | verb + noun | `createProjectAction` | The `Action` suffix makes "this crosses the network" visible at the call site. |
| Tables | plural snake_case | `projects`, `project_members` | SQL reads as English; plural makes `FROM projects` unambiguous. |
| Columns | snake_case | `created_at` | SQLite is case-insensitive for identifiers; snake_case keeps queries portable. |
| FKs | `<singular>_id` | `user_id` | The referenced table is derivable from the column name. |
| Indexes | `idx_<table>_<cols>` | `idx_projects_user_id` | Error messages and `EXPLAIN QUERY PLAN` output stay readable. |
| Migrations | `NNNN_snake_case.sql` | `0002_projects_due_date.sql` | Zero-padded so lexical sort == apply order. |
| Public ids | UUIDv7 in `public_id` | `0192f3…` | Sequential ids leak volume and let an attacker enumerate tenants. |
| Enum values | lowercase snake_case | `'active'`, `'normal'` | See R19: they are stored as TEXT and read by humans in `sqlite3`. |
| Env vars | SCREAMING_SNAKE | `DATABASE_PATH` | Only `NEXT_PUBLIC_*` may be read by client code; the prefix is a security boundary. |

---

## 4. Dev commands

Every command below exists in `package.json` and runs offline.

| Command | What it does | When |
|---|---|---|
| `npm run dev` | Next dev server on :3000 | Normal development. |
| `npm run build` | Production build; fails on type errors | Before every PR. |
| `npm start` | Serve the built app | Reproducing prod-only behaviour. |
| `npm run typecheck` | `tsc --noEmit` | Always before `build` — faster feedback. |
| `npm run db:migrate` | Apply pending migrations | First run, after pulling new migrations, after editing one (it will refuse — see R3). |
| `npm run db:seed` | Insert demo rows (idempotent) | Local UI work. |
| `npm run db:reset` | Delete the data file and re-migrate | When the local DB is unrecoverable. Dev only. |
| `npm test` | `node --test` unit + integration tests on a temp DB | Before every PR. |
| `npm run verify` | Full harness: migrate → seed → query → pragma, constraint and checksum assertions | Before every PR; paste the output into the PR. |
| `npm run context:audit` | Checks this file against the repo: every path, script and pinned version it names | After touching `CLAUDE.md`, `package.json` or the folder layout. |

Never run `db:reset` against anything but a local file. It deletes
`DATABASE_PATH`; on a shared path that is data loss, not a reset.

---

## 5. SQL & migration rules

**R1 — One migration = one logical change.** A rename is not "add column,
copy, drop" in one file if another PR is adding the same column. Why: merges of
migration files are how prod and dev schemas drift.

**R2 — Forward-only.** No down-migrations. To undo, write a new migration.
Why: a down-migration that nobody tests is a data-loss script with a friendly
name.

**R3 — Never edit an applied migration.** `db/migrate.ts` stores a SHA-256 of
every applied file in `schema_migrations` and aborts with the version, name and
both hashes when a file changed. To fix a mistake, add `NNNN_fix_<thing>.sql`.
Why: an edited migration is applied on new machines and skipped on old ones —
the worst possible split-brain.

**R4 — The runner owns transactions; the file must not.** Do not put
`BEGIN`/`COMMIT`/`SAVEPOINT` in a `.sql` file. Why: SQLite does not nest
transactions; a stray `BEGIN` makes the runner fail halfway through a deploy.

**R5 — `PRAGMA foreign_keys = ON` on every connection.** Why: SQLite defaults it
to OFF per connection; without it every `REFERENCES` clause is decoration.

**R6 — `PRAGMA journal_mode = WAL` and `busy_timeout = 5000` on every
connection.** Why: WAL lets readers proceed during a write, and the timeout
turns the occasional write-lock into a 5 s wait instead of `SQLITE_BUSY`.

**R7 — Time is `INTEGER` epoch milliseconds, never TEXT, never `Date`.** Use
`created_at INTEGER NOT NULL DEFAULT (unixepoch('subsec') * 1000)`. Convert in
`lib/dates.ts` at the edges. Why: text timestamps sort wrong across time zones
and `Date` objects silently stringify to locale-dependent values.

**R8 — Money is `INTEGER` cents.** Never `REAL`. Why: `0.1 + 0.2` is not
`0.3`; a cent of drift per order is a reconciliation ticket per month.

**R9 — Booleans are `INTEGER NOT NULL DEFAULT 0 CHECK (x IN (0,1))`.** Why:
SQLite has no boolean type; the CHECK is what stops `x = 'true'` from being
inserted and then queried as false.

**R10 — Two ids per row: `id INTEGER PRIMARY KEY` and
`public_id TEXT NOT NULL UNIQUE`.** URLs, JSON and Server Actions carry
`public_id` only. Why: `id` is a storage detail; exposing it hands out your
row counts and a enumeration primitive.

**R11 — Every foreign key gets an explicit index.** `CREATE INDEX
idx_projects_user_id ON projects(user_id);` Why: SQLite does not index FK
columns automatically, so deleting a parent scans the child table.

**R12 — No ORM, no query builder.** Prepared statements via `db.prepare`, and
each statement is compiled once per process and cached in `db/queries`, never
re-prepared per request. Why: compilation is the expensive half, and a generated
ORM query is a SQL-injection surface nobody reviews.

**R13 — All SQL lives in `db/queries/*.ts`.** Pages, actions and route
handlers call functions; they never import `db` or write a string that looks
like SQL. Why: a single directory you can audit for injections and N+1s.

**R14 — Parameters only. No interpolation, ever.** `?` or named `@param`.
For a dynamic `IN (...)` build the placeholder list (`?,?,?`) and spread the
values. Why: the one interpolated query is the one that ships.

**R15 — Soft delete: `deleted_at INTEGER` + filter in the query module.** Add
a partial index `WHERE deleted_at IS NULL` for hot lists. Why: `DELETE` on a
row someone references turns a support ticket into an incident.

**R16 — Every list query has `LIMIT`, and pagination is keyset
(`WHERE id > ? ORDER BY id LIMIT ?`), not `OFFSET`.** Why: OFFSET is O(n) in
SQLite and skips rows when a write lands between pages.

**R17 — Multi-statement writes go in `db.transaction(fn)`.** Why: better-sqlite3
transactions are synchronous and roll back on throw; without one, a two-table
insert can half-apply.

**R18 — No `SELECT *` in app queries.** List the columns. Why: a schema
addition then cannot silently change the shape a component receives.

**R19 — An enumerable column is `TEXT` + `CHECK (col IN (...))`, values
lowercase snake_case.** Sort by ordinal with an explicit `CASE`
(`ORDER BY CASE priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END`),
never by the raw text. Why: TEXT is readable in every tool that opens the file,
and alphabetical order (`high, low, normal`) is never the order a human means.

**R20 — Every list query has a deterministic tiebreak: `ORDER BY <key> DESC,
id DESC`.** Why: keyset pagination (R16) silently duplicates or skips rows when
the sort key ties, and `updated_at` ties are common in a seeded database.

**R21 — Sort/filter options are a closed whitelist resolved in
`db/queries`, never a request value interpolated into SQL.** Parse the request
value with zod (`z.enum([...])`), map it to one cached prepared statement.
Why: it is the same injection surface as R14 with a friendlier face.

---

## 6. Component patterns

**C1 — Server Components are the default.** A file gets `'use client'` only
when it needs state, an effect, or a DOM event — and then that file is a leaf
that receives serializable props. Why: every client component ships to the
browser and loses direct DB access.

**C2 — Reads happen in the page, writes happen in `actions.ts`.** A page
imports `db/queries/*` and passes plain objects down; mutations are
`'use server'` functions in the segment's `actions.ts`. Why: it keeps one
obvious place to look when "the data is stale".

**C3 — A Server Component never fetches its own `/api/*` route.** Call the
query function directly. Why: an internal HTTP round-trip costs a socket, loses
type information, and fails when the origin is unreachable from itself.

**C4 — A Server Action validates with zod, then returns a discriminated
result.** `{ ok: true, data } | { ok: false, error: string }` — never a thrown
error for user input. Why: thrown errors in actions reach the nearest
`error.tsx` and lose the field-level message the form needs.

**C5 — After a successful mutation call `revalidatePath('/projects')`.** Why:
the page is cached per request; without revalidation the user submits and sees
the old list.

**C6 — Any page that reads SQLite is dynamic.** Add
`export const dynamic = 'force-dynamic'`, or read a cookie. Why: a statically
prerendered page queries the database at build time, bakes an empty result into
the build artifact, and serves it until the next deploy.

**C7 — Client components get props and callbacks only.** No `process.env`
(except `NEXT_PUBLIC_*`), no `fs`, no `db`, no `headers()`. Why: those
imports either fail the build or leak server values into the bundle.

**C8 — No `useEffect` for data loading.** Load in a Server Component, or use a
Server Action for user-triggered reloads. Why: effect-fetching gives you a
waterfall, a loading flicker and a double-fetch in dev — all avoidable.

**C9 — Components are named exports; pages/layouts are default exports.** Why:
Next requires `default` for route files; using it for components too would make
rename-refactors miss usages that import by name.

**C10 — Styling is Tailwind utility classes in the component, shared tokens in
`app/globals.css`.** No CSS-in-JS, no `styled-components`, no inline style
objects for anything but computed values. Why: Server Components cannot use
runtime-injecting CSS libraries.

**C11 — When a product decision is genuinely open, pick the smallest reversible
option, implement it, and write the assumption into the PR body.** Do not block
on a question whose answer does not change the data model: adding a column with
a default and one server action is reversible in a single PR, and the human
reviews it faster than they answer a design thread.
Why: this file exists to remove clarifying questions — the ones it cannot remove
(product intent) must still not stop the work.

---

## 7. Env & secrets

- `lib/env.ts` parses `process.env` with zod once, at module load, and exports a
  typed object. Anything else reading `process.env` is a bug.
  Why: a missing `DATABASE_PATH` should crash the boot with a message, not the
  first request with `ENOENT`.
- `DATABASE_PATH` defaults to `./data/app.db` **only** when
  `NODE_ENV !== 'production'`. In production it is required at boot.
  Why: a container that silently writes to an ephemeral path loses data on
  redeploy.
- The production check is skipped during `next build`
  (`NEXT_PHASE === 'phase-production-build'`), because the build imports every
  route module to collect its config and must not need a database.
  Why: without the exemption `npm run build` fails in CI with
  "DATABASE_PATH is required" while production would have been fine.
- Only `NEXT_PUBLIC_*` vars may be referenced from a file with `'use client'`.
  Why: everything else is inlined into the public bundle at build time.
- Never log a token, a cookie, or a full row. Log `public_id`.
  Why: logs outlive the incident.

---

## 8. Testing

- `npm test` runs `node --test`: unit tests for `lib/`, integration tests for
  `db/queries` against a temp database file created per run.
- `npm run verify` is the end-to-end harness: fresh DB → migrate → seed →
  query → constraint and pragma assertions, printing one line per check.
  Paste its output into the PR description.
- Tests must pass offline, with no network and no pre-existing `data/`.
  Why: a test that needs a network or a developer's DB file gets skipped, and a
  skipped test is a lie with a green checkmark.
- Every bug fix lands with the test that would have caught it.

---

## 9. Git & PR conventions

- Branch: `feat/<slug>`, `fix/<slug>`, `chore/<slug>`.
- Commit: conventional commits, imperative, <= 72 chars.
- One concern per PR. A schema change and a redesign are two PRs.
- The PR body includes: what changed, why, the `npm run verify` output, and
  anything the reviewer cannot see from the diff.
- Never commit: `data/*.db*`, `.next/`, `node_modules/`, `.env.local`.

---

## 10. What we don't do (and why)

| Not this | Instead | Why |
|---|---|---|
| Prisma / Drizzle / Knex | `db/queries/*.ts` with prepared statements | One data file, one process. An ORM adds a client, a codegen step, and a query planner nobody can read — and it cannot express SQLite's `ON CONFLICT` upsert cleanly. |
| A second SQLite driver (`node:sqlite`, `sql.js`, `sqlite3`) | `better-sqlite3` only | Two drivers in one process means two file locks and two sets of semantics for the same database. |
| `CREATE TABLE IF NOT EXISTS` / `ALTER TABLE` at boot | `npm run db:migrate` | Runtime schema sync hides drift until a query fails in prod; migrations are reviewable and ordered. |
| An API route for every page's data | Server Components + queries | A route handler per page doubles the surface (auth, validation, serialization) for no benefit inside one process. |
| `OFFSET` pagination | keyset pagination | See R16. |
| Storing dates as TEXT | epoch-ms INTEGER | See R7. |
| Client-side DB access or a browser SQLite build | Server Components / Actions | The whole file would be public. |
| `any`, `as unknown as`, `!` non-null assertions in app code | `unknown` + zod parse | These three are how a runtime `undefined` reaches a template and becomes a 500. |
| `process.env.X` read anywhere but `lib/env.ts` | `import { env }` | A missing var should fail at boot, once, loudly. |
| `console.log` in committed code | `lib/log.ts` (`log.info`/`log.error`, structured) | Logs are read by machines and by people who do not share your context; unstructured noise gets muted, and muted logs get missed. |
| `moment`/`dayjs` in the db layer | `lib/dates.ts` + `Intl` | Storage is an integer; formatting is a display concern with `Intl` built in. |
| `useEffect` data fetching | Server Component load | See C8. |
| Mutating `migrations/*.sql` after merge | new migration | See R3. |
| Exposing `id` in URLs/JSON | `public_id` | See R10. |
| Destructive SQL in migrations (`DROP TABLE`, `DELETE FROM` without `WHERE`) | explicit, reviewed, data-migrating PR | A migration runs once, on prod, unattended. |
| A test that hits the network | fixture/temp DB | See §8. |

---

## 11. Before you finish (checklist)

1. `npm run typecheck` — zero errors, no `@ts-expect-error`.
2. `npm test` — green.
3. `npm run verify` — paste the output in the PR.
4. `npm run context:audit` — this file still matches the repo.
5. `npm run build` — succeeds.
5. `git status` — no `data/`, no `.next/`, no `.env.local`.
6. Every rule above that this change could have broken: name it in the PR, or
   change this file in the same PR with a reason.
