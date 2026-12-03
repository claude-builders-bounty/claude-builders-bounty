# CLAUDE.md

Opinionated, production-ready instructions for a **Next.js 15 App Router + SQLite SaaS** project (SQLite via `better-sqlite3`, or Turso/libSQL where noted). Use this as-is on a greenfield project; adjust versions to match your `package.json`. **Every rule has a reason — no generic filler.**

> No hidden tooling. Use `pnpm` if `pnpm-lock.yaml` exists, else `npm`. When a rule conflicts with the actual repo, trust the repo and flag it.

---

## Stack & versions

| Layer | Choice | Why |
|---|---|---|
| Framework | **Next.js 15**, App Router, **React 19** | Server Components + streaming; no `pages/`. Next 15 makes `params`/`searchParams`/`cookies()`/`headers()` async. |
| Language | **TypeScript strict** (`noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, `noImplicitAny`) | Catch shape errors at compile time; `unknown` + narrowing over `any`. |
| Database | **SQLite** — `better-sqlite3` (single Node host, sync, file `data/app.db`, WAL, `foreign_keys=ON`, `busy_timeout`) or **Turso/libSQL** for serverless | Zero ops; SQL-first. No ORM magic on hot paths. **better-sqlite3 does not work on ephemeral/multi-instance serverless**; use Turso there. |
| Validation | **zod** at every boundary (env, route, action, DB row, form) | One source of truth; fail fast. |
| Styling | **Tailwind CSS v4** + shadcn-style `components/ui` | Fast, no runtime CSS-in-JS. |
| Forms | `react-hook-form` + `zodResolver`, `react-dom` `useActionState`/`useFormStatus` | Less re-render; server revalidation still required. |
| Package manager | **pnpm** (or npm) | Deterministic lockfile. |
| Testing | **Vitest** (unit, temp SQLite) + **Playwright** (e2e) | No network in unit tests. |
| Node | **LTS** (Node 20/22), pinned (`.nvmrc`) | `better-sqlite3` native build needs matching ABI; build toolchain on CI. |
| Auth | httpOnly session cookie + scrypt | No third-party auth assumed; nothing secret client-side. |

---

## Folder structure

```
app/                  App Router pages + route handlers; SERVER components by default
  (marketing)/        Public, no auth, no user data
  (app)/              Authenticated; gated by middleware + per-resource re-checks
  api/                Route handlers returning Response; zod-validated input; no GET mutations
components/
  ui/                 Presentational primitives; no data fetching/business logic
  forms/              Client forms; never fetch secrets; re-validate server-side
lib/                  Server-only (`import "server-only"`)
  db/                 better-sqlite3 client + parameterized prepared statements
  auth/               session cookie + scrypt; never log secrets
  billing/            idempotent webhook handling; verify signatures
  env/                zod env schema; fail fast at boot
  actions/            server actions (re-validate + re-authorize + revalidate)
sql/
  schema.sql          canonical schema
  migrations/NNNN_*.sql  numbered, append-only; never edit applied migrations
  seed.sql            dev/seed only; never run against prod
scripts/              migrate/seed (tsx); local-only destructive ops guarded
tests/                Vitest + Playwright; temp SQLite per test
middleware.ts         auth + security headers; edge-safe; no Node-only APIs
```

**Why:** App Router splits server/client at the boundary; `server-only` stops accidental secret/client leaks; grouping by feature keeps data access reviewable.

---

## SQL / migration conventions

- **Parameterized SQL only**; `better-sqlite3` prepared statements; never interpolate user input; no `SELECT *` in hot paths; `LIMIT`.
- `PRAGMA foreign_keys = ON`; `busy_timeout`; **WAL**; `BEGIN IMMEDIATE` + transaction for multi-statement writes; rollback on error.
- **Migrations**: append-only numbered files `sql/migrations/NNNN_*.sql`; `migrate` is **idempotent**; never edit an applied migration; add a new one. Schema change = new migration + updated `schema.sql`.
- **Money: integer cents** (or store `DECIMAL` string for large); never floats; currency stored; round at boundaries.
- `ON CONFLICT` upserts; `IS NULL` not `= NULL`; `COLLATE NOCASE` only when intended; index every foreign key + hot filter column.
- **No ORM** for critical paths; hand-written SQL in `lib/db`; shape rows with zod.
- **Reset** (`drop+migrate+seed`) is **local-only** and destructive; guard by env; never against prod.
- Turso/libSQL adapter swaps in for `better-sqlite3` when serverless; same SQL, transaction caveats differ.

**Why:** SQLite is single-writer; correctness + auditability beat magic; integer money avoids rounding loss.

---

## Component patterns

- **Server Components by default**; `"use client"` only for interactivity (events, state, effects, browser APIs); keep props serializable.
- **Data fetching in Server Components/server actions/route handlers**; no `useEffect` for primary data; `Suspense` + `loading.tsx`; no N+1 (batch/join; `LIMIT`).
- **Mutations** via server actions or `POST/PUT/PATCH/DELETE` route handlers; **re-validate + re-authorize server-side**; `revalidatePath`/`revalidateTag`; `redirect` (it throws; don't swallow); idempotency key.
- **Secrets** never in client; only `NEXT_PUBLIC_*` is bundled; no `NEXT_PUBLIC_*` secret.
- **Forms**: `react-hook-form` + `zodResolver`; `useActionState`/`useFormStatus`; disable while pending; field + form errors; no client-only trust.
- **AuthZ in every** server action, route handler, and data accessor; derive `user_id`/`organization_id` from session, never trust client.
- **Stable hydration**: no `Date.now()`/`Math.random()`/browser APIs in render; `useEffect`/server values; `suppressHydrationWarning` sparingly; `Image`/`Link`.

**Why:** correctness + security + performance; avoid hydration and cache pitfalls of Next 15.

---

## Common dev commands

```bash
pnpm install
pnpm dev
pnpm build                 # must pass typecheck + lint; no secrets
pnpm typecheck && pnpm lint && pnpm test && pnpm build
pnpm db:migrate            # idempotent
pnpm db:seed               # local only
pnpm db:reset              # DESTRUCTIVE local only
pnpm test / pnpm test:e2e
```

`.env` never committed; `.env.example` lists keys; `lib/env` validates + fails fast; never `NEXT_PUBLIC_*` a secret.

---

## Anti-patterns to avoid (and why)

- `pages/`, `getServerSideProps`, `getInitialProps` → use App Router; removed/unstable.
- `"use client"` on everything → kills RSC + ships JS; keep server default.
- `any`/`as` across trust boundaries → runtime crashes; `unknown` + zod.
- String-interpolated SQL / `SELECT *` → injection/perf; parameterized + explicit columns.
- Editing applied migrations → drift; append a new migration.
- Floats for money → rounding loss; integer cents.
- Mutations in GET / no re-auth in actions → security; re-validate + revalidate.
- Trusting client `user_id`/`organization_id` → IDOR; derive from session.
- `NEXT_PUBLIC_*` for secrets → bundled to client; keep server-only.
- Unverified billing webhooks / non-idempotent handlers → replay; verify + store event id.
- Sharing one `better-sqlite3` connection across async expecting parallelism → it's synchronous; one writer.
- `getServerSideProps`-style blocking without `Suspense` → slow TTFB; stream.
- Reading `params`/`searchParams` synchronously in Next 15 → it's a Promise; `await`.
- Running `db:reset` against prod / committing `.env` → data loss/leak.
- Hardcoding secrets or committing `data/app.db` → leak; env + ignore.
- `suppressHydrationWarning` as a crutch → hides real mismatches; fix source.
- `redirect()` inside `try/catch` swallowing → breaks; it throws.

---

## Patterns to follow

- AuthZ re-check per action/handler/data accessor.
- zod schema once, reused for form + server + DB shaping.
- Server action returns `{ ok, data, error }`; typed errors; no stack leaks.
- Revalidate after mutation; idempotency for external events.
- Migration + test for every schema change.
- Small, scoped PRs; conventional commits; no drive-by refactors.
- Secrets in env; `server-only`; `.env.example`.
- Integer cents + transactions.
- Keep this repo's tone **self-deprecating**: candid, admit rough edges, don't oversell; don't claim tests you didn't run or payment you didn't receive.
