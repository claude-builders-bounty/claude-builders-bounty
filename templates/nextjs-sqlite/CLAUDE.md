# CLAUDE.md — Next.js 15 + SQLite SaaS

> Opinionated template for a small SaaS built with Next.js 15 (App Router),
> TypeScript, Drizzle ORM, and SQLite. Copy to your project root as `CLAUDE.md`,
> then delete sections you do not use.

## Project overview

- **Product:** [one sentence — who it is for and what it does]
- **Stack:** Next.js 15 (App Router, RSC), TypeScript strict, Tailwind CSS,
  Drizzle ORM, SQLite (`better-sqlite3` locally, Turso/libSQL in prod), Zod,
  Vitest + Playwright.
- **Package manager:** pnpm only. Never commit `package-lock.json`/`yarn.lock`.
- **Node:** 20 LTS (`.nvmrc`).

## Commands

```bash
pnpm dev            # http://localhost:3000
pnpm build          # must pass before any PR
pnpm lint           # ESLint + Prettier
pnpm typecheck      # tsc --noEmit
pnpm test           # Vitest
pnpm test:e2e       # Playwright
pnpm db:generate    # new Drizzle migration from schema diff
pnpm db:migrate     # apply migrations
pnpm db:seed        # idempotent dev seed
pnpm db:studio      # Drizzle Studio
```

Run `pnpm lint && pnpm typecheck && pnpm test` before declaring a task done.

## Repository layout

```
src/
  app/            # routes only: page/layout/route/loading/error
    (marketing)/  # public pages
    (app)/        # authenticated shell
    api/          # webhooks, public API
  components/
    ui/           # dumb primitives, no data fetching
    features/     # feature components, data via props
  server/
    db/           # schema.ts, client.ts, migrations/, seed.ts
    actions/      # Server Actions, one file per feature
    services/     # business logic, pure and testable
    auth/         # session, hashing, guards
  lib/            # env.ts and framework-free helpers
tests/            # e2e specs and fixtures
```

## Architecture rules (do not break)

1. Server Components by default; `"use client"` only for interactivity, pushed
   as low in the tree as possible.
2. Data flows down; mutations go through Server Actions. Client components never
   import `src/server/**` except types and actions.
3. All DB access lives in `src/server/services/*`. Pages/actions call services;
   services call Drizzle. No raw SQL outside `src/server/db/` unless documented
   and parameterized.
4. Validate every boundary with Zod: action inputs, route bodies, search params,
   and `process.env` (via `src/lib/env.ts`).
5. Authorization is checked in the service layer, not just hidden in UI. Every
   tenant-data function takes `userId`/`orgId` and scopes queries by it.
6. No secrets in client code; only `NEXT_PUBLIC_*` reaches the browser.

## Database (SQLite + Drizzle)

- `src/server/db/schema.ts` is the source of truth. Change schema, run
  `pnpm db:generate`, review SQL, commit both together.
- Never edit an applied migration; add a new one.
- Enable WAL + foreign keys on every connection:

  ```ts
  db.pragma("journal_mode = WAL");
  db.pragma("foreign_keys = ON");
  ```

- Every table: `id` (text ULID/UUID), `created_at`, `updated_at` (epoch ms).
- Money is integer cents, never floats. Timestamps are epoch ms integers.
- Index foreign keys and hot `WHERE` columns.
- SQLite is single-writer: short write transactions, never hold one open across
  network I/O.
- Backups via `VACUUM INTO` snapshots or Turso PITR; test a restore pre-launch.

## Auth

- Cookie sessions (httpOnly, SameSite=Lax, Secure in prod), hashed at rest.
  No JWTs in localStorage.
- Argon2id passwords (or bcrypt ≥ 12); rate-limit login/reset per IP + account.
- `requireUser()` / `requireOrgMember(orgId)` guards at the top of every
  action and route handler.

## UI & styling

- Tailwind utilities only; tokens in config/CSS variables, no hard-coded hex.
- Visible focus states, accessible names, real `<label>`s, errors linked with
  `aria-describedby`.
- Loading and empty states ship with every list view, not as later polish.

## Error handling

- Expected failures return `{ ok: false, error }`; throw only for bugs/outages.
- API errors: `{ error: { code, message } }`, correct status, no leaked stacks.
- Structured logs (pino) with `requestId`/`userId`; never log secrets or bodies.

## Testing

- Unit-test services/helpers with in-memory SQLite migrated from the real
  schema; do not mock Drizzle.
- E2E only the money paths: signup, login, core flow, billing.
- Bug fixes ship with a regression test. Assert on visible text/roles, not
  whole-page snapshots.

## Environment variables

Validated in `src/lib/env.ts` (fail fast at boot); keep `.env.example` in sync.

| Variable | Required | Notes |
| --- | --- | --- |
| `DATABASE_URL` | yes | `file:./dev.db` local, libSQL URL in prod |
| `DATABASE_AUTH_TOKEN` | prod | Turso token |
| `SESSION_SECRET` | yes | ≥ 32 random chars |
| `APP_URL` | yes | canonical origin, no trailing slash |
| `STRIPE_SECRET_KEY` | billing | server only |
| `STRIPE_WEBHOOK_SECRET` | billing | verify signatures |

## Deployment

- One Node process + one SQLite file (Fly.io/Railway/VPS); scale vertically
  before adopting a client-server DB.
- Migrate on deploy before starting the release; keep migrations backward
  compatible (expand → migrate → contract).
- `GET /api/health` checks DB connectivity, no auth.

## Working agreements for Claude

- Edit existing files before creating abstractions; match surrounding style.
- Small reviewable diffs, one feature/fix per PR, no drive-by refactors.
- State assumptions in the PR description instead of silently guessing.
- Never commit `.env*` (except `.env.example`), `*.db`, or build output.
- Update this file when conventions change — stale instructions are bugs.

## Anti-patterns (reject in review)

- Client `useEffect` fetching where an RSC or Server Action would do.
- `any`, `@ts-ignore`, non-null assertions to silence the compiler.
- Business logic in `page.tsx`/`route.ts` instead of services.
- Unscoped tenant queries; client-only validation or authorization.
