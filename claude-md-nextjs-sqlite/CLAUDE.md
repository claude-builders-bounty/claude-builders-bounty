# CLAUDE.md — Next.js 15 + SQLite SaaS Template

Opinionated, production-ready `CLAUDE.md` for a SaaS built with **Next.js 15 (App Router)** and **SQLite** (better-sqlite3 for single-node, Turso/libSQL for edge/replicas), using **Drizzle ORM** and **TypeScript strict mode**.

## Commands

```bash
npm run dev            # Start dev server (http://localhost:3000)
npm run build          # Production build (must pass before PR merge)
npm run start          # Start production server
npm run lint           # ESLint (next/core-web-vitals)
npx tsc --noEmit       # Typecheck (CI blocks on errors)
npm run test           # Vitest unit + integration tests
npm run test:e2e       # Playwright smoke tests
npx drizzle-kit generate  # Generate SQL migration from schema changes
npx drizzle-kit migrate   # Apply pending migrations (dev)
```

## Project Structure

```
app/
  (marketing)/          # Public pages: landing, pricing, blog
  (auth)/               # sign-in, sign-up (shared auth layout)
  (dashboard)/          # Authenticated app shell
  api/                  # Route handlers ONLY for webhooks/external APIs
lib/
  db/
    schema.ts           # Drizzle schema (single source of truth)
    index.ts            # Singleton client (better-sqlite3 | @libsql/client)
    migrations/         # Generated SQL migrations (committed, immutable)
    repositories/       # Data-access functions, one file per table
  auth/                 # Session helpers, guards
  validation/           # Zod schemas shared by forms + API
components/
  ui/                   # Primitives (button, input, dialog)
  features/             # Feature-scoped composites
```

## Architecture Rules

- **Server Components by default.** Add `"use client"` only for interactivity (forms, modals, local state). Never fetch data in client components.
- **Route Handlers (`app/api/*/route.ts`) only for webhooks and third-party callbacks.** All internal mutations use **Server Actions** (`"use server"`), validated with Zod.
- **All DB access goes through `lib/db/repositories/`.** Pages and actions never import `db` directly — this keeps queries testable and auditable.
- **Env vars are validated at startup** in `lib/env.ts` with Zod; fail fast on missing `DATABASE_URL`, `AUTH_SECRET`.
- Multi-tenant data is scoped by `organization_id`; every repository query must filter by it (see Pitfalls).

## Database Rules (SQLite + Drizzle)

- **Never edit an applied migration.** Always `drizzle-kit generate` a new one, review the SQL, commit both schema and migration.
- Migrations run automatically in the deploy step; a failed migration blocks deploy.
- Enable `PRAGMA journal_mode = WAL;` and `PRAGMA foreign_keys = ON;` and `busy_timeout = 5000` at client init (see `lib/db/index.ts`).
- **SQLite has a single writer.** Wrap multi-statement writes in `db.transaction()`; keep transactions short; never do network calls inside a transaction.
- better-sqlite3 is **synchronous** — do not run heavy queries in the request path; batch or paginate.
- Use prepared statements (Drizzle does by default); never interpolate user input into raw SQL. If you must use `sql` template, parameterize.
- Turso: one `@libsql/client` instance per process (module-level singleton), never per-request.

## Naming Conventions

- Files/folders: `kebab-case` (`user-settings/page.tsx`). Components: `PascalCase` named exports.
- Hooks: `use-*.ts`. Server-only modules: suffix `.server.ts` where helpful.
- DB: tables `snake_case` plural (`organizations`, `api_keys`); columns `snake_case`; booleans `is_*`/`has_*`; timestamps `created_at`/`updated_at` (ISO strings or integer epoch — pick one, document in schema).
- Env vars: `UPPER_SNAKE_CASE`. Branches: `feat/`, `fix/`, `chore/`. Commits: Conventional Commits.

## Code Style

- TypeScript `strict: true`. No `any`; use `unknown` + narrowing. Prefer `interface` for object shapes, `type` for unions.
- Early returns; guard clauses before happy path. No nested ternaries.
- Errors: never swallow. Expected failures return typed results (`{ ok: false, error }`); unexpected ones throw and hit `error.tsx` boundaries.
- Validate ALL external input (form data, route params, webhooks) with Zod at the boundary.

## Testing Workflow

- Unit: pure logic in `lib/` (Vitest).
- Integration: repositories against a temp SQLite file (`:memory:` or tmpfile) with migrations applied — never mock Drizzle.
- E2E: Playwright covers sign-up → dashboard → billing smoke path.
- PR checklist: `lint`, `tsc --noEmit`, `npm run test`, `npm run build` all green.

## Common Pitfalls (Next.js 15 + SQLite specifics)

1. **`params` and `searchParams` are Promises in Next 15** — `await` them in pages/layouts/route handlers.
2. **better-sqlite3 cannot run in Edge runtime/middleware** — keep middleware edge-free or use Turso's HTTP driver there; set `serverExternalPackages: ['better-sqlite3']` in `next.config.ts`.
3. **Dynamic APIs (`cookies()`, `headers()`) make routes dynamic** — don't call them in components you expect to be static.
4. **Mutations must `revalidatePath()`/`revalidateTag()`** — SQLite changes are invisible to cached RSC output otherwise.
5. **Missing `organization_id` filter = data leak across tenants.** Add an ESLint/CI check or repository base-query helper that enforces tenant scoping.
6. **Don't trust `Date` in server code across deploys** — store UTC, convert at the edge of the UI.
7. **Long-running work (emails, exports) goes to a jobs table + worker**, not inline in a Server Action — SQLite locks block the whole app.
8. **Never expose DB file paths or Turso tokens** — secrets only via env, never committed.

## Git / PR Workflow

- Small, focused PRs; one feature or fix each. Reference issues (`Closes #N`).
- Schema changes ship with migration + repository tests in the same PR.
- No direct commits to `main`; squash-merge with a descriptive title.