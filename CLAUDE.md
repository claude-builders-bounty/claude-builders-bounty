# CLAUDE.md — Next.js 15 + SQLite SaaS

> Opinionated, production-ready guide for Claude Code on a greenfield
> Next.js 15 (App Router) + SQLite SaaS project. Every rule has a reason.
> Paste this file at the repo root; Claude Code reads it automatically.

---

## Stack & versions

| Layer | Choice | Why |
|---|---|---|
| Framework | Next.js 15, App Router | Server Components by default; fewer client bundles |
| Runtime | Node 20 LTS | better-sqlite3 needs a matching ABI; 20 is the current LTS |
| DB | SQLite via better-sqlite3 | Synchronous, zero-config, fast; perfect for single-node SaaS |
| Migrations | node-pg-migrate-style SQL files (hand-rolled) | Explicit, reviewable, no ORM magic |
| Styling | Tailwind CSS v4 | Utility-first; no runtime CSS-in-JS cost |
| Validation | Zod | Schema-first; one source of truth for types + runtime checks |
| Auth | Lucia-style session tokens in SQLite | Keep it boring; JWTs add rotation pain without benefit here |
| Tests | Vitest + Playwright | Fast unit tests; real-browser e2e |
| Lint/Format | ESLint flat config + Prettier | One config, one formatter |

**Do not add** an ORM (Prisma/Drizzle), a state library (Redux/Zustand),
or a CSS framework beyond Tailwind until there is a measured need.

---

## Folder structure

```
app/
  (marketing)/          # public pages: landing, pricing, docs
    page.tsx
    layout.tsx
  (auth)/               # login, register, forgot-password
    login/page.tsx
  (app)/                # authenticated SaaS surface
    layout.tsx          # loads session, redirects if absent
    dashboard/page.tsx
    settings/page.tsx
  api/
    health/route.ts     # GET /api/health
components/
  ui/                   # primitives: Button, Input, Card, Dialog
  features/             # feature-scoped compositions
lib/
  db/
    index.ts            # singleton better-sqlite3 connection
    migrations/         # 001_init.sql, 002_add_x.sql, ...
    migrate.ts          # applies pending migrations in order
  auth/
    session.ts          # create/verify/delete session tokens
  validation/
    *.ts                # Zod schemas, one per resource
tests/
  unit/                 # Vitest, no DB
  e2e/                  # Playwright, real browser
```

**Reason:** App Router groups by route segment; features live under
`components/features` so a component's blast radius is obvious. `lib/db`
is the only place that touches SQLite.

---

## SQL / migration conventions

1. **One migration per change.** File name: `NNN_short_snake_case.sql`
   (`001_init.sql`, `002_add_subscriptions.sql`). Never edit a migration
   that has been applied anywhere — write a new one.
2. **Every migration is wrapped in a transaction.** SQLite DDL is
   transactional; use it.
3. **No `SELECT *` in application code.** List columns explicitly. Reason:
   schema drift breaks clients silently.
4. **Foreign keys ON.** `PRAGMA foreign_keys = ON;` at connection time,
   every time. SQLite ignores them otherwise.
5. **Timestamps:** `created_at`, `updated_at` as INTEGER unix millis, set
   by the app (not SQLite defaults) so tests can control time.
6. **Money:** INTEGER minor units (cents). Never REAL/float. Reason: float
   money is a bug factory.
7. **Enums:** TEXT with a CHECK constraint, not SQLite ENUM emulation.

Example migration:

```sql
-- 003_add_subscriptions.sql
CREATE TABLE subscriptions (
  id         TEXT PRIMARY KEY,          -- UUID v4, generated in app
  user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  plan       TEXT NOT NULL CHECK (plan IN ('free','pro','team')),
  amount_cents INTEGER NOT NULL CHECK (amount_cents >= 0),
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);
CREATE INDEX idx_subscriptions_user ON subscriptions(user_id);
```

---

## Component patterns

- **Server Components by default.** Add `"use client"` only when the
  component needs state, effects, or browser APIs. Reason: every client
  component ships JS to the browser.
- **Data fetching lives in Server Components or route handlers**, never in
  `useEffect`. Reason: `useEffect` fetching causes waterfalls and stale UI.
- **One Zod schema per resource**, imported by both the API route (runtime
  validation) and the client (types via `z.infer`). Reason: no drift between
  what the server accepts and what the client sends.
- **Forms:** server actions for mutations, Zod `safeParse` at the top,
  return `{ ok: true, data } | { ok: false, error }`. Reason: one shape
  everywhere; no try/catch spaghetti.
- **Styling:** Tailwind utilities inline. Extract a component only when the
  same class string appears 3+ times. Reason: premature abstraction costs
  more than duplication at this scale.

---

## Dev commands

```bash
npm run dev          # next dev
npm run build        # next build
npm run start        # next start
npm run db:migrate   # node lib/db/migrate.ts
npm run db:reset     # delete dev.sqlite, re-run all migrations
npm run test         # vitest run
npm run test:e2e     # playwright test
npm run lint         # eslint .
npm run typecheck    # tsc --noEmit
```

---

## Patterns to follow

- Validate at the boundary (route handler / server action), trust internal
  calls. Reason: validate once, at the edge.
- Return typed results (`{ ok, data | error }`) instead of throwing for
  expected failures. Reserve `throw` for truly exceptional states.
- Keep queries in `lib/db` functions named after the resource
  (`getUser`, `listSubscriptions`). Reason: grep-friendly, no inline SQL
  scattered across components.
- Every new table gets an index on its foreign key and on any column used
  in `WHERE` at launch scale. Reason: SQLite is fast, but full scans on
  hot paths still hurt.
- Log structured (JSON) from route handlers: `{ ts, level, msg, reqId }`.
  Reason: debuggable production without a framework.

---

## What we don't do (and why)

| Anti-pattern | Why not |
|---|---|
| ORM | Hides SQL; SQLite + better-sqlite3 is already simple. An ORM adds a layer without removing complexity. |
| `useEffect` data fetching | Waterfalls, stale closures, SSR mismatch. Server Components fetch instead. |
| `any` in TypeScript | Defeats the point of Zod-inferred types. Use `unknown` + narrow. |
| Client-side env secrets | `NEXT_PUBLIC_` is the only public prefix. Everything else stays server-side. |
| Floating-point money | Rounding errors are silent and costly. INTEGER cents, always. |
| Editing applied migrations | Breaks reproducibility. Write a new migration instead. |
| Global state stores | At SaaS scale, URL state + server state cover 95% of needs. Add a store only with a measured reason. |
| `SELECT *` | Schema drift breaks clients. List columns. |

---

## Testing bar

- **Unit (Vitest):** pure functions, Zod schemas, lib/db query builders
  (with an in-memory SQLite). No network, no filesystem.
- **E2E (Playwright):** one happy-path flow per authenticated surface
  (sign up → dashboard → settings), plus the health endpoint.
- A PR is not done until `npm run test && npm run test:e2e && npm run lint
  && npm run typecheck` all pass.

---

*This CLAUDE.md is opinionated on purpose. If you disagree with a rule,
change it here first — the file is the source of truth, not tribal knowledge.*
