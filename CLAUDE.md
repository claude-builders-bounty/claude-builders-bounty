# CLAUDE.md — Next.js 15 (App Router) + SQLite SaaS Template

> Copy this file to the root of a greenfield Next.js 15 + SQLite project.
> It is the whole contract: stack, structure, database rules, and the things
> we never do. Every rule has a reason — if a rule has no reason, delete it.

## 1. Stack & versions

| Layer | Choice | Why |
|---|---|---|
| Framework | Next.js **15** (App Router) | App Router is the only supported router; Pages Router is legacy and will not be added. |
| Language | TypeScript **strict** (`"strict": true`) | Catches `null`/`undefined` at compile time, where fixing costs minutes instead of production incidents. |
| Database | SQLite via **better-sqlite3** (local dev + small prod) or **Turso** (hosted) | One file, zero server to operate, ACID transactions. Turso is the same SQLite engine over HTTP, so code does not change. |
| Styling | Tailwind CSS | Utility classes keep style next to markup; no separate CSS files to drift out of sync. |
| Auth | NextAuth/Auth.js (or none until needed) | Do not build auth from scratch — password hashing, sessions, and OAuth edge cases are already solved. |
| Validation | Zod | One schema validates API input, forms, and env vars — never validate the same shape twice in different ways. |

**Version rule:** pin exact versions in `package.json` (no `^` on `next`, `better-sqlite3`, or `zod`).
Reason: a minor bump in the DB driver once changed a return type and broke
production silently. `npm install` must reproduce the exact tree that was tested.

**Do not add:** a separate Express/Fastify server, Prisma, Drizzle, or an ORM.
Reason: SQLite + better-sqlite3 is already the simplest possible data layer.
An ORM adds a query language, a migration system, and a code generator to
learn — for one file of data, that cost buys nothing.

## 2. Folder structure

```
.
├── CLAUDE.md
├── db/
│   ├── migrations/          # 001_create_users.sql, 002_add_posts.sql — never edited after merge
│   ├── seed.ts              # dev-only seed data, never runs in production
│   └── app.db               # gitignored; created by `npm run db:migrate`
├── src/
│   ├── app/                 # routes only: page.tsx, route.ts, layout.tsx
│   │   ├── api/             # one folder per resource: api/notes/route.ts
│   │   └── notes/
│   ├── components/          # presentational only; no fetch, no db import
│   ├── lib/
│   │   ├── db.ts            # the ONLY file that imports better-sqlite3
│   │   ├── env.ts           # the ONLY file that reads process.env
│   │   └── errors.ts        # AppError + error codes
│   └── features/
│       └── notes/
│           ├── schema.ts    # Zod schemas for this feature
│           ├── queries.ts   # all SQL for this feature (prepared statements)
│           └── actions.ts   # server actions for this feature
└── scripts/
    └── check-rules.py       # validates the rules in this file (run in CI)
```

**Rules:**

1. **Routes are thin.** A `page.tsx` fetches data and renders. A `route.ts`
   validates input, calls one function in `features/`, returns JSON.
   Reason: business logic hidden inside a route cannot be reused or tested.
2. **Components never touch the database or `fetch`.**
   Reason: a component that fetches cannot be rendered in a test, a story, or
   a different page without dragging its data source along.
3. **All SQL lives in `features/*/queries.ts`, and `db.ts` is the only file
   that imports `better-sqlite3`.**
   Reason: one place to audit every query. If SQL is scattered, a bad query
   hides until a user finds it.
4. **One feature = one folder under `src/features/`.** Never create
   `src/utils/`, `src/helpers/`, or `src/common/`.
   Reason: "utils" folders become junk drawers where unrelated code goes to
   die. If code is shared by two features, it belongs in `src/lib/` with a
   clear name, or it is not really shared yet.

## 3. Naming conventions

| Thing | Convention | Example |
|---|---|---|
| Files & folders | kebab-case | `user-settings.tsx`, `notes/queries.ts` |
| React components | PascalCase | `NoteCard`, `CreateNoteForm` |
| Functions & variables | camelCase | `getNoteById`, `isPublished` |
| DB tables | plural snake_case | `notes`, `users`, `note_tags` |
| DB columns | snake_case | `created_at`, `user_id` |
| API routes | plural resource nouns | `/api/notes`, `/api/notes/[id]` |
| Env vars | SCREAMING_SNAKE, prefixed | `DATABASE_PATH`, `APP_URL` |

**Reason:** a reader should know what a name is (table? component? env var?)
without opening the file. Inconsistent naming is a tax paid on every read.

## 4. Database & migration rules

These are the strictest rules in this file. SQLite forgives nothing: a bad
migration corrupts the one file that holds all data, and there is no DBA to
call.

1. **Migrations are append-only.** Once a migration is merged, never edit it.
   Fix a mistake with a new migration.
   Reason: two environments that ran different versions of `001_...sql` have
   different schemas with the same migration number. That is unrecoverable
   by inspection.
2. **Migration files are named `NNN_descriptive_name.sql`, numbered
   sequentially from `001`, no gaps.**
   Reason: order is the schema. A gap means someone deleted history.
3. **Every migration runs inside one transaction.**
   Reason: a half-applied migration leaves a table created but its index
   missing. SQLite supports DDL in transactions — use it.
4. **Never use `DROP TABLE`, `DROP COLUMN`, or `TRUNCATE` in a migration.**
   SQLite cannot drop a column without rebuilding the table, and a `DROP`
   in a migration is data loss with no undo.
   Reason: if data must go, write a migration that copies the table, drops
   the copy's source only after verification, and keep a backup.
5. **All queries use prepared statements with `?` placeholders. Never
   interpolate values into SQL strings.**
   Reason: string interpolation is SQL injection. This is not negotiable and
   is checked by `scripts/check-rules.py` in CI.
6. **Every table has `id INTEGER PRIMARY KEY AUTOINCREMENT` and
   `created_at TEXT NOT NULL DEFAULT (datetime('now'))`.**
   Reason: `id` gives every row a stable handle for URLs and foreign keys;
   `created_at` answers "when did this break?" without a separate audit log.
7. **Foreign keys are ON (`PRAGMA foreign_keys = ON`) on every connection,
   set in `db.ts`.**
   Reason: SQLite disables foreign keys by default. Without this pragma, a
   deleted user leaves orphaned rows that no query expects.
8. **Use WAL mode (`PRAGMA journal_mode = WAL`).**
   Reason: the default rollback journal locks the whole database on write.
   WAL lets reads continue while a write happens — required the moment two
   requests overlap.
9. **Seed data only in `db/seed.ts`, only for development, never in a
   migration.**
   Reason: production must never contain test users. Seed data in a migration
   runs everywhere the migration runs.
10. **Back up before migrating in production: copy `app.db` to
    `app.db.<timestamp>.bak` first.**
    Reason: a backup is the only rollback SQLite offers.

## 5. Dev commands

```bash
npm install          # install exact pinned versions
npm run dev          # Next.js dev server on http://localhost:3000
npm run db:migrate   # apply pending migrations in db/migrations/
npm run db:seed      # dev-only seed data (never in production)
npm run build        # production build — must pass before every PR
npm run check        # scripts/check-rules.py — validates this file's rules
npm test             # unit tests (Vitest), if present
```

**Rule:** `npm run build` and `npm run check` must pass before a PR is opened.
Reason: CI runs the same two commands. A PR that fails them wastes a review
cycle.

## 6. Component patterns

1. **Server Components by default.** Add `"use client"` only when the
   component needs state, effects, or browser APIs.
   Reason: server components ship zero JavaScript for that part of the page.
   Client components are the expensive exception, not the default.
2. **Fetch data in the page, pass it down as props. Never fetch in a child
   component.**
   Reason: one fetch per page means one place to handle loading and errors,
   and no waterfall of nested requests.
3. **Forms use Server Actions (`actions.ts`) + Zod validation, not API
   routes.**
   Reason: a form posting to its own server action needs no fetch code, no
   CORS, and no separate error mapping. API routes are for non-browser
   clients.
4. **Every user-facing error is an `AppError` with a code
   (`NOT_FOUND`, `VALIDATION_FAILED`, `UNAUTHORIZED`) and a message written
   for the user, not the developer.**
   Reason: stack traces and SQL errors must never reach the browser. A code
   lets the frontend decide what to show; a message lets the user decide
   what to do.

## 7. API patterns

1. **One resource, one route file.** `GET /api/notes` lists, `POST /api/notes`
   creates, `GET/PATCH/DELETE /api/notes/[id]` operate on one item.
   Reason: REST-shaped routes are predictable. A new developer guesses the
   URL correctly the first time.
2. **Validate every input with Zod before touching the database.**
   Reason: the database is the last line of defence, not the first. Invalid
   input rejected at the edge never becomes a corrupt row.
3. **Return proper status codes:** `200` ok, `201` created, `400` bad input,
   `401` not logged in, `404` not found, `500` server error — and nothing
   else without a comment explaining why.
   Reason: a client cannot distinguish "not found" from "server broke" if
   everything is `200` with an error body.
4. **Never return more rows than asked for.** Default page size is 20, max 100.
   Reason: `SELECT * FROM notes` without a limit is a denial-of-service
   against your own database the day the table grows.

## 8. Anti-patterns — do not do these

| Anti-pattern | Why not |
|---|---|
| `any` in TypeScript | Disables the compiler for that value. Use `unknown` + a Zod parse, or a real type. |
| `db.exec(\`...${value}...\`)` | SQL injection. See rule 5 in §4. |
| `console.log` in production code | Logs are not observability. Use structured logging or remove it. |
| Storing secrets in code or in `CLAUDE.md` | Secrets live in `.env.local` (gitignored) and are read only via `lib/env.ts`. |
| `process.env.X` outside `lib/env.ts` | One file validates env at startup; scattered reads fail late, in production, at 2am. |
| `SELECT *` | Breaks the day a column is added. List the columns you need. |
| Client component for static content | Ships JavaScript the user never needed. |
| New dependency without a reason in the PR | Every dependency is code you now maintain. The PR description must say why. |
| Editing a merged migration | See rule 1 in §4. |

## 9. What we don't do (and why)

- **We don't use an ORM.** SQLite + prepared statements is less code, fewer
  surprises, and every query is visible. (See §1.)
- **We don't run a separate API server.** Next.js Route Handlers are the API.
  One process, one deploy, one log stream.
- **We don't do multi-region or read replicas.** SQLite is one file. If the
  product outgrows one file, that is a deliberate, planned migration to
  Postgres — not an accident discovered at 3am.
- **We don't add a CMS, admin panel, or analytics in v1.** Ship the core
  feature first. Admin tools are built when a real person asks for one.
- **We don't write tests for the sake of coverage numbers.** Test the paths
  that lose money or data: migrations, money math, auth checks. A test that
  asserts a button renders is not one of those.

## 10. How to use this file with Claude Code

1. Paste this file as `CLAUDE.md` in the project root.
2. Run `npm run db:migrate`, then `npm run dev`.
3. Ask Claude to build a feature, e.g. *"Add a `tags` feature following
   sections 2, 4 and 6"* — it should create `src/features/tags/`, a
   migration `003_...sql`, Zod schemas, and a server action, without asking
   clarifying questions about structure, naming, or SQL style. If it asks,
   the missing rule belongs in this file — add it, don't answer in chat.
