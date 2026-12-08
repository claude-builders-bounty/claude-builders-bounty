# CLAUDE.md — Next.js 15 + SQLite SaaS

You are working in a **Next.js 15 App Router** SaaS built on **SQLite** (`better-sqlite3`
locally, Turso/libSQL in production). This file is the source of truth. Follow it
without asking for clarification unless something here is genuinely ambiguous.

## Non-negotiables

1. **Server Components by default.** Add `"use client"` only at the smallest leaf that
   needs state, effects, or browser APIs. Why: keeps the client bundle small and data
   fetching on the server.
2. **All SQL lives in `src/server/<domain>/repository.ts`.** Never import `db` into a
   component, server action, or route handler. Why: one place to change queries, one
   place to test them.
3. **Every external input is parsed with Zod at the boundary.** Server actions, route
   handlers, form data, env vars, webhooks. Why: TypeScript types vanish at runtime;
   Zod does not.
4. **Migrations are forward-only and immutable.** Never edit a migration that has run
   anywhere. Why: SQLite has no reliable down-migrations and teams run different states.
5. **No secrets in client components.** Anything prefixed `NEXT_PUBLIC_` is public.
   Why: it ships in the JS bundle.

## Stack & versions

- Next.js **15** (App Router, React Server Components)
- React **19**
- TypeScript **5.x**, `strict: true`, `noUncheckedIndexedAccess: true`
- SQLite via `better-sqlite3` (local/VPS) or `@libsql/client` (Turso/serverless)
- Tailwind CSS **4**
- Zod for validation
- `server-only` to mark server modules
- Vitest for unit tests, Playwright for e2e

Pin Node to the version in `.nvmrc` (currently Node 22 LTS). Why: `better-sqlite3`
native bindings are sensitive to Node ABI changes.

## Commands

```bash
pnpm dev              # start dev server
pnpm build            # production build
pnpm start            # run production build
pnpm lint             # eslint
pnpm typecheck        # tsc --noEmit
pnpm test             # vitest (unit)
pnpm test:e2e         # playwright
pnpm db:migrate       # apply pending SQL migrations
pnpm db:seed          # seed local data
pnpm db:reset         # drop local db, migrate, seed
```

Run `pnpm lint && pnpm typecheck && pnpm test` before saying a task is done.

## Folder structure

```
src/
  app/                 # routes only: layouts, pages, loading, error
    (auth)/            # route groups do not affect the URL
    (app)/
    api/               # route handlers (webhooks, third-party callbacks)
  components/
    ui/                # dumb, reusable primitives (Button, Input, Dialog)
    <feature>/         # feature-specific composed components
  server/
    db/
      client.ts        # singleton db connection
      migrate.ts       # migration runner
      migrations/      # 0001_init.sql, 0002_add_billing.sql ...
      schema.sql       # current schema snapshot (generated, read-only)
    <domain>/
      repository.ts    # all SQL for this domain
      service.ts       # business rules; calls repository
      actions.ts       # "use server" entry points; parse -> service
  lib/                 # framework-agnostic helpers (cn, dates, ids)
  env.ts               # Zod-validated environment
```

Rules:
- **Routes stay thin.** `page.tsx` fetches via a service and renders. No business logic.
- **`components/ui` never imports from `server/`.** Why: it must stay usable in client
  components.
- **No barrel `index.ts` files.** Why: they create import cycles and slow builds.

## Naming conventions

| Thing | Convention | Example |
|---|---|---|
| DB tables | `snake_case`, plural | `workspace_members` |
| DB columns | `snake_case` | `created_at` |
| TS types | `PascalCase` | `WorkspaceMember` |
| TS variables/functions | `camelCase` | `getWorkspaceMember` |
| Files (components) | `kebab-case.tsx` | `invite-member-dialog.tsx` |
| Files (server) | `kebab-case.ts` | `workspace-repository.ts` |
| Server actions | `verbNoun` | `createWorkspace`, `updateMemberRole` |
| Env vars | `SCREAMING_SNAKE` | `DATABASE_URL` |

Map `snake_case` → `camelCase` **only in the repository layer**. Why: the DB stays
portable and the app stays idiomatic TypeScript.

## SQL & migration conventions

- **IDs:** `TEXT PRIMARY KEY` containing a UUIDv7 (`lib/ids.ts`). Why: sortable,
  collision-safe, and portable if you move to Turso.
- **Timestamps:** `TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))`,
  always UTC ISO-8601. Why: human-readable, lexicographically sortable, no timezone bugs.
- **Booleans:** `INTEGER NOT NULL DEFAULT 0 CHECK (col IN (0,1))`. Why: SQLite has no
  native boolean; the CHECK stops `'false'` strings.
- **Enums:** `TEXT` with a `CHECK (col IN (...))`. Why: no lookup-table joins, still safe.
- **Foreign keys:** `PRAGMA foreign_keys = ON;` on every connection. Why: SQLite ships
  with it **off**, which silently allows orphans.
- **Money:** integer minor units (`amount_cents INTEGER`). Never floats. Why: `0.1 + 0.2`.
- **JSON:** `TEXT` column named `*_json`, validated with Zod on read/write. Why: SQLite
  has no JSON type; naming makes it obvious.
- **Indexes:** every foreign key and every column used in `WHERE`/`ORDER BY` on a hot
  path. Name them `idx_<table>_<cols>`.

Migration rules:
1. One logical change per file: `migrations/0007_add_invites.sql`.
2. Migrations are **append-only**; add a new file, never edit an old one.
3. Destructive changes (drop/rename) ship in **two** migrations: add+backfill, then
   remove in a later release. Why: old code must keep working during rollout.
4. `migrate.ts` wraps each file in a transaction and records it in `_migrations`.
5. `schema.sql` is regenerated after migrating; never hand-edit it.

```sql
-- migrations/0007_add_invites.sql
CREATE TABLE invites (
  id          TEXT PRIMARY KEY,
  workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  email       TEXT NOT NULL,
  role        TEXT NOT NULL CHECK (role IN ('owner','admin','member')),
  created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX idx_invites_workspace ON invites(workspace_id);
CREATE UNIQUE INDEX idx_invites_workspace_email ON invites(workspace_id, email);
```

## Data access patterns

```ts
// src/server/workspace/repository.ts
import "server-only";
import { db } from "@/server/db/client";

export type Workspace = { id: string; name: string; createdAt: string };

export function findWorkspaceById(id: string): Workspace | null {
  const row = db
    .prepare("SELECT id, name, created_at FROM workspaces WHERE id = ?")
    .get(id) as { id: string; name: string; created_at: string } | undefined;
  return row ? { id: row.id, name: row.name, createdAt: row.created_at } : null;
}
```

- Always use **parameterized** queries (`?`). Never interpolate strings into SQL.
  Why: SQL injection is the one bug that ends the company.
- Repositories return **domain objects**, not raw rows.
- Services own transactions; repositories do not open them.
- Wrap multi-statement writes in `db.transaction(() => { ... })()`.

## Server Actions vs Route Handlers

- **Server Actions** (`"use server"`) for form mutations from our own UI.
- **Route Handlers** (`app/api/**/route.ts`) for webhooks, third-party callbacks, and
  anything that needs a real HTTP verb/status.
- Every action/route starts with `const input = schema.parse(...)`, then calls a
  service, then `revalidatePath`/`redirect`.
- Never return raw DB rows from an action. Return a small `{ ok: true, data }` or
  `{ ok: false, error }`.

## Component patterns

- **Client components are leaves.** Put `"use client"` in `*-dialog.tsx`, `*-form.tsx`,
  not in `page.tsx`.
- **Data fetching** happens in Server Components via services. No `useEffect` fetching.
  Why: waterfalls and loading flicker.
- **Mutations** use `useActionState` (or `useTransition`) + a Server Action.
- **URL is state** for filters, tabs, and pagination (`searchParams`). Why: shareable,
  back-button-safe, no client state to sync.
- **`cn()`** from `lib/cn.ts` for conditional classes; no template-string class soup.
- **Accessibility:** every interactive element is a real `<button>`/`<a>`; label every
  input. Why: keyboard + screen readers are table stakes for SaaS.

## Auth & sessions

- Sessions are a **server-side table** (`sessions`) with an opaque token in an
  `httpOnly`, `secure`, `sameSite=lax` cookie. No JWTs in `localStorage`. Why: revocable
  and not XSS-readable.
- Hash passwords with `argon2id`. Why: bcrypt is fine; argon2id is the current default.
- Every authenticated service call takes the session/user id explicitly. No globals.
- Authorization is checked **in the service**, not in the component. Why: the UI is not
  a security boundary.

## Error handling

- Define `AppError` with a `code` and a safe `message` for users.
- Log the real error server-side; return only `code` + safe message to the client.
  Why: stack traces leak internals.
- Route-level `error.tsx` + `not-found.tsx` for every segment that can fail.
- Never swallow errors with an empty `catch {}`.

## Testing

- Unit-test repositories and services against an **in-memory SQLite** DB seeded per test.
- Test the Zod schemas (valid + invalid) alongside each action.
- Playwright covers the 3–5 critical journeys only; don't chase coverage.
- A bug fix ships with the test that would have caught it.

## What we don't do (and why)

| Avoid | Because |
|---|---|
| **Prisma** | Extra engine/binary, awkward on serverless + Turso; raw SQL is faster here. |
| **Redux / Zustand for server data** | RSC already owns server state; a client store duplicates it. |
| **`useEffect` data fetching** | Waterfalls, race conditions, no SSR. |
| **`any`** | It disables the only type safety we have at runtime boundaries. |
| **Barrel files (`index.ts`)** | Cycles, slow cold starts, unclear ownership. |
| **Editing applied migrations** | Environments drift; always add a new migration. |
| **Floats for money** | Binary rounding errors. Use integer cents. |
| **Secrets in `NEXT_PUBLIC_*`** | They are public by definition. |
| **Business logic in components** | Untestable and duplicated. Put it in services. |
| **Client-side authorization only** | The client can be bypassed. Enforce server-side. |
| **Raw SQL string interpolation** | Injection. Always bind parameters. |

## Definition of done

- [ ] `pnpm lint && pnpm typecheck && pnpm test` pass.
- [ ] New/changed DB shape has a new numbered migration + index(es).
- [ ] Inputs parsed with Zod; errors returned as `{ ok: false, error }`.
- [ ] No `any`, no `useEffect` fetching, no barrel files, no secrets client-side.
- [ ] Server Components by default; `"use client"` only on leaves.
- [ ] Loading and error states exist for new routes.
- [ ] A test covers the new repository/service logic.
