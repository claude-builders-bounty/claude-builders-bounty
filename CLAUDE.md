# CLAUDE.md — Greenfield SaaS (Next.js 15 + TypeScript + SQLite / Turso)

Opinionated engineering specification for AI coding agents and engineers. Drop into a greenfield repository and use as-is without modification. **Core principle: tenant isolation, local/prod SQLite parity, and predictable failure modes override speed.**

---

## 1. Stack & Versions

| Layer | Choice & Minimum Version | Why |
|---|---|---|
| Runtime & Pkg Mgr | Node.js `>=22.14` LTS, `pnpm >=9` | Native `node:crypto` scrypt, strict lockfiles, zero phantom dependencies |
| Framework | Next.js `>=15.2.3` (App Router, `next.config.ts`) | Patches CVE-2025-29927 middleware bypass; stable React 19 & Turbopack dev |
| UI & Styling | React `19.x`, Tailwind CSS `v4`, `clsx` + `tailwind-merge` | Native `useActionState` forms, zero-runtime CSS, conflict-free class merging |
| Language | TypeScript `>=5.8` (`strict`, `noUncheckedIndexedAccess`, `verbatimModuleSyntax`) | Catches unsafe indexing at compile time and strips type imports cleanly from client bundles |
| Local DB Driver | `better-sqlite3 >=11.x` | Zero-latency synchronous local SQLite file + fast `:memory:` test DBs |
| Prod DB Driver | `@libsql/client >=0.14` (Turso) | Serverless/HTTP-safe libSQL in production without native binary or ephemeral disk failures |
| SQL Layer | Raw parameterized SQL behind `src/server/db/client.ts` | Eliminates ORM sync/async type split between `better-sqlite3` and Turso; full SQLite control |
| Validation & IDs | `zod >=3.24`, `ulid >=2.3` | Runtime boundary validation + K-sortable prefixed IDs (`org_...`, `usr_...`) |
| Auth | DB-backed opaque sessions (`node:crypto` + SQLite) | Works offline locally and on Turso; instant revocation; zero third-party auth lock-in |
| Testing & Lint | Vitest `>=3`, Playwright `>=1.50`, ESLint 9 + Prettier | Real-SQLite integration tests, real browser E2E, deterministic formatting |

---

## 2. Dev Commands

```bash
pnpm dev                # Next.js 15 dev server (Turbopack) against local ./data/app.db
pnpm build              # Production build (verifies RSC/Client boundaries & server-only imports)
pnpm typecheck          # tsc --noEmit across src/, scripts/, db/, and e2e/
pnpm lint               # ESLint 9 flat config + Next.js rules (zero warnings allowed)
pnpm test               # Vitest unit + :memory: SQLite integration suite (runs real migrations)
pnpm test:e2e           # Playwright E2E suite against isolated ./data/test-e2e.db
pnpm db:migrate         # Apply pending db/migrations/*.sql with SHA-256 checksum checks
pnpm db:seed            # Run idempotent db/seed.ts (aborts if NODE_ENV=production or Turso URL)
pnpm db:reset           # Delete local ./data/app.db* files, re-migrate, and re-seed (dev only)
pnpm db:backup          # Snapshot local SQLite safely via VACUUM INTO ./backups/app-<ts>.db
```

- **Run `pnpm typecheck && pnpm lint && pnpm test` before finishing any task** — catches cross-layer type, lint, and SQL regressions before review.
- **Run `pnpm build` after touching routes, `next.config.ts`, or `'use client'` boundaries** — `tsc` alone does not enforce Next.js `server-only` or RSC serialization rules.
- **Never run `pnpm db:seed` or `pnpm db:reset` against `libsql://` URLs** — both scripts refuse remote URLs to prevent accidental production data destruction.

---

## 3. Folder Structure

```text
.
├── db/
│   ├── migrations/              # Forward-only numbered SQL: 0001_init.sql
│   └── seed.ts                  # Idempotent dev fixtures (2 tenants + users for isolation tests)
├── scripts/
│   ├── migrate.ts               # Migration runner (applies pending SQL + verifies SHA-256)
│   └── backup-sqlite.ts         # Safe local VACUUM INTO backup script
├── src/
│   ├── app/
│   │   ├── (marketing)/         # Public static/SSR routes (landing, pricing)
│   │   ├── (auth)/              # Unauthenticated auth routes (login, signup)
│   │   ├── (app)/               # Authenticated SaaS workspace (layout checks session UX)
│   │   ├── api/                 # Route Handlers ONLY (webhooks, health, OAuth, external API)
│   │   ├── layout.tsx           # Root HTML shell, fonts, metadata
│   │   ├── error.tsx            # Route-segment error boundary ('use client')
│   │   └── global-error.tsx     # Root fallback error boundary ('use client')
│   ├── components/ui/           # Stateless design-system primitives (Button, Input, Dialog)
│   ├── features/<domain>/       # Vertical feature slice (e.g., projects, members, billing)
│   │   ├── actions.ts           # 'use server' mutations (auth -> Zod -> repo -> revalidate)
│   │   ├── queries.ts           # Cached RSC reads (DAL -> repo -> DTO mapping)
│   │   ├── repo.ts              # Parameterized SQL; every method takes TenantContext first
│   │   ├── schemas.ts           # Client-safe Zod schemas + public DTO types
│   │   ├── components/          # Domain Server Components + leaf Client Components
│   │   └── __tests__/           # Colocated Vitest unit + :memory: SQLite integration tests
│   ├── lib/                     # Pure client-safe utilities: cn.ts, ids.ts, result.ts
│   └── server/                  # Strictly server-only (`import 'server-only'` on line 1)
│       ├── auth/{dal.ts,session.ts}
│       ├── db/{client.ts,types.ts}
│       ├── env.ts               # Zod-validated env loader (fails fast on boot)
│       ├── errors.ts            # AppError hierarchy + error-to-ActionResult mapper
│       └── logger.ts            # Structured JSON logger with secret redaction
├── e2e/                         # Playwright E2E specs
├── next.config.ts               # serverExternalPackages: ['better-sqlite3'] + security headers
└── .env.example                 # Documented template of every env var
```

**Architectural boundary rules:**
- **Vertical slices over horizontal layers** — keep `actions.ts`, `queries.ts`, `repo.ts`, `schemas.ts`, and `components/` under `src/features/<domain>/` so features stay cohesive and cleanly deletable.
- **Features never import another feature's `repo.ts`** — cross-feature reads go through the other feature's `queries.ts` so tenant checks and DTO filtering are never bypassed.
- **`src/components/ui/` never imports from `features/` or `server/`** — keeps UI primitives pure, reusable, and free of circular dependencies.
- **Every file in `src/server/` and every `repo.ts` starts with `import 'server-only'`** — makes accidental Client Component imports fail at build time instead of leaking secrets or native bindings.
- **No barrel `index.ts` re-export files** — direct imports eliminate circular dependencies, preserve tree-shaking, and keep Turbopack HMR fast.

---

## 4. Naming Conventions

| Target | Convention | Example | Why |
|---|---|---|---|
| Non-component TS files | `kebab-case.ts` | `backup-sqlite.ts`, `rate-limit.ts` | Matches URLs and prevents macOS/Linux case-sensitivity bugs in CI |
| React components | `PascalCase.tsx` | `ProjectCard.tsx`, `CreateProjectForm.tsx` | Matches JSX symbol names for instant searchability |
| Server Actions | `verbNounAction` in `actions.ts` | `createProjectAction`, `archiveProjectAction` | Visually flags network RPC mutations at every call site |
| RSC query helpers | `get*` / `list*` in `queries.ts` | `listProjects`, `getProjectById` | Clearly separates side-effect-free reads from mutations |
| DB tables & columns | `snake_case`, plural tables | `projects`, `tenant_id`, `created_at` | Standard SQL convention; zero quoting friction in `sqlite3`/Turso CLI |
| Primary keys | Prefixed ULID (`TEXT`) | `org_01J...`, `usr_01J...`, `prj_01J...` | K-sortable, hides row counts, prevents swapping `org_` and `usr_` IDs |
| Indexes & constraints | `idx_<table>_<cols>` / `uq_<table>_<cols>` | `idx_projects_tenant_created` | Self-documenting in `EXPLAIN QUERY PLAN` and migration diffs |
| Migrations | `NNNN_snake_description.sql` | `0003_add_project_status.sql` | Lexicographical sort guarantees deterministic apply order |
| Error codes | `SCREAMING_SNAKE_CASE` union | `'NOT_FOUND'`, `'CONFLICT'`, `'RATE_LIMITED'` | Exhaustive `switch` handling on clients without brittle string matching |
| Env vars | `SCREAMING_SNAKE_CASE` | `DATABASE_URL`, `NEXT_PUBLIC_APP_URL` | `NEXT_PUBLIC_` explicitly separates browser-exposed values from secrets |

---

## 5. SQL & Migration Conventions

### Dual-Driver Async Adapter (`better-sqlite3` Local / Turso Production)
- **Only `src/server/db/client.ts` may import `better-sqlite3` or `@libsql/client`** — `better-sqlite3` is synchronous while `@libsql/client` is async; wrapping both behind one async `DbClient` prevents code that works locally from breaking on Turso:
  ```ts
  export type SqlArg = string | number | Uint8Array | null;
  export interface SqlStatement { sql: string; args?: readonly SqlArg[] }
  export interface DbClient {
    query<T>(sql: string, args?: readonly SqlArg[]): Promise<T[]>;
    queryOne<T>(sql: string, args?: readonly SqlArg[]): Promise<T | null>;
    execute(sql: string, args?: readonly SqlArg[]): Promise<{ rowsAffected: number }>;
    batch(stmts: readonly SqlStatement[]): Promise<void>; // atomic write transaction
  }
  ```
- **Attach the local `better-sqlite3` instance to `globalThis.__db` when `NODE_ENV !== 'production'`** — Next.js HMR re-evaluates modules; a global singleton prevents leaked file handles and `SQLITE_BUSY` errors.
- **Use `db.batch(stmts)` for all atomic multi-statement writes** — `better-sqlite3`'s `.transaction()` throws on `async` callbacks, and interactive remote transactions stall Turso; `db.batch()` maps to `db.transaction(...).immediate()` locally and `client.batch(stmts, 'write')` on Turso with identical `BEGIN IMMEDIATE` write-lock safety.
- **Use optimistic concurrency (`WHERE id = ? AND tenant_id = ? AND version = ?`) for read-then-write flows** — avoids long-held interactive write locks that block SQLite's single writer.
- **Use positional `?` placeholders only (never string interpolation or named `:param` objects)** — eliminates SQL injection and avoids parameter-key prefix differences between `better-sqlite3` and `@libsql/client`.

### Schema Design Rules
- **Declare every table `STRICT`** — SQLite's dynamic typing silently stores `'abc'` in an `INTEGER` column; `STRICT` (supported by SQLite 3.37+ and Turso/libSQL) enforces `INTEGER`, `REAL`, `TEXT`, `BLOB` on write.
- **Never use `INTEGER PRIMARY KEY AUTOINCREMENT`** — adds `sqlite_sequence` write overhead, leaks tenant growth, and invites ID enumeration; use prefixed ULID `TEXT PRIMARY KEY`.
- **Store timestamps as `TEXT` ISO-8601 UTC (`2026-01-15T12:00:00.000Z`), booleans as `INTEGER CHECK (col IN (0, 1))`, and money as `INTEGER` minor units (cents)** — `STRICT` tables forbid `BOOLEAN`/`DATETIME`; ISO-8601 UTC sorts chronologically; integer cents prevent float rounding errors.
- **Canonical tenant-scoped table template** — ensures strict typing, cascading tenant cleanup, auditing, and indexed queries on every new table:
  ```sql
  CREATE TABLE projects (
    id TEXT PRIMARY KEY,                                               -- prj_<ULID>
    tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'archived')),
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,                                          -- ISO-8601 UTC
    updated_at TEXT NOT NULL
  ) STRICT;
  CREATE INDEX idx_projects_tenant_created ON projects (tenant_id, created_at DESC);
  ```
- **Never write `SELECT *`** — enumerate columns explicitly so newly added internal/sensitive columns are never leaked into responses.

### Migration Rules
- **Migrations are forward-only numbered `.sql` files in `db/migrations/`** — never edit an applied file; `scripts/migrate.ts` stores `(id, filename, sha256, applied_at)` in `_migrations` and aborts on checksum mismatch to stop environment drift.
- **No `down` migrations in production** — destructive rollbacks lose user data; recover with a forward migration or PITR/snapshot restore.
- **Use expand-and-contract for breaking schema changes** — (1) add nullable column/table, (2) deploy dual-write + backfill, (3) drop old column in a subsequent release so rolling deploys never fail mid-cutover.
- **Use SQLite's 12-step table rebuild when changing column types or constraints** — SQLite `ALTER TABLE` cannot alter constraints in place; run `PRAGMA foreign_keys = OFF` *outside* the transaction (SQLite silently ignores toggles mid-transaction), then inside `BEGIN ... COMMIT` create the new table, copy rows, drop old, rename, recreate indexes, and verify `PRAGMA foreign_key_check`, followed by `PRAGMA foreign_keys = ON`.
- **Every migration must apply cleanly to a blank `:memory:` DB** — guarantees CI tests and greenfield checkouts always reproduce production schema identically.

---

## 6. Auth & Multi-Tenancy Rules

- **Enforce auth in the Data Access Layer (`src/server/auth/dal.ts`), NEVER in `middleware.ts` alone** — CVE-2025-29927 proved middleware can be bypassed, and Server Actions / Route Handlers are directly callable HTTP endpoints; restrict `middleware.ts` to optimistic UX redirects.
- **Wrap `requireSession()`, `requireTenant()`, and `requireRole(minRole)` in React `cache()`** — deduplicates DB session queries within a single RSC request while guaranteeing zero-trust checks at every entry point.
- **Standardize `TenantContext` and role hierarchy (`owner > admin > member`)** — keeps RBAC checks explicit and compiler-verified across every feature:
  ```ts
  export type Role = 'owner' | 'admin' | 'member';
  export interface TenantContext { tenantId: string; userId: string; role: Role }
  ```
- **Store only the SHA-256 hash of opaque 256-bit session tokens in SQLite (`sessions.token_hash`)** — a read-only DB leak cannot hijack live sessions; set cookies `HttpOnly; Secure; SameSite=Lax; Path=/` and rotate session IDs on login or privilege change.
- **Hash passwords with `node:crypto` `scrypt` (random 16-byte salt per user + `crypto.timingSafeEqual`)** — memory-hard password hashing with zero extra native C++ dependencies.
- **SQLite has no Row-Level Security (RLS): every tenant query MUST filter `WHERE tenant_id = ?`** — even on primary-key lookups (`WHERE id = ? AND tenant_id = ?`), enforcing tenant isolation structurally in SQL.
- **Pass `ctx: TenantContext` as the first parameter to every `repo.ts` and `queries.ts` function** — makes missing tenant scoping a TypeScript error; NEVER read `tenantId` from `formData`, JSON body, URL params, or client props (prevents IDOR).
- **Return `404 Not Found` (never `403 Forbidden`) when an ID belongs to another tenant** — `403` reveals that a foreign tenant's record exists and enables ID enumeration.

---

## 7. Server Actions vs Route Handlers Decision Rule

| Use Case | Mechanism | Why |
|---|---|---|
| Authenticated in-app form submits & mutations | **Server Action** (`actions.ts`) | Native `useActionState`, progressive enhancement, `revalidateTag`/`revalidatePath`, typed `ActionResult<T>` |
| Initial page / component data reads | **Server Component** (`queries.ts`) | Zero client waterfall, `<Suspense>` streaming, no redundant POST round-trip |
| Third-party webhooks (Stripe, Resend, GitHub) | **Route Handler** (`app/api/**/route.ts`) | Needs raw request bytes for HMAC verification and standard HTTP status codes |
| Public/external REST API, OAuth callbacks, file downloads, `/api/health` | **Route Handler** (`app/api/**/route.ts`) | Needs standard `GET`/`POST` methods, custom headers (`Content-Disposition`), and non-React callers |
| Client-driven filtering, sorting, or pagination | **URL `searchParams` -> RSC** (or `GET` Route Handler) | Server Actions always send uncacheable sequential `POST` requests |

**Mandatory endpoint rules:**
- **Never use a Server Action for data fetching (`GET` semantics)** — Server Actions execute as queued uncacheable `POST` requests and cannot parallelize reads.
- **Every Server Action MUST execute in strict order**: (1) `const ctx = await requireTenant()` (+ `requireRole`), (2) `schema.safeParse(rawInput)`, (3) call `repo.ts` with `ctx`, (4) `revalidateTag` / `revalidatePath`, (5) return `ActionResult<T>` — ensures unauthenticated or invalid payloads never reach SQL.
- **Export `export const runtime = 'nodejs'` on Route Handlers touching SQLite** — blocks accidental Edge runtime execution that crashes native `better-sqlite3`.
- **Configure `experimental.serverActions.allowedOrigins` when behind a reverse proxy** — preserves Next.js built-in CSRF `Origin`/`Host` validation without breaking proxied domains.

---

## 8. Component Patterns

- **Server Components by default; place `'use client'` only on leaf interactive components** — minimizes client JS bundles and prevents server logic from leaking into browser chunks.
- **Always `await params`, `await searchParams`, `await cookies()`, and `await headers()`** — Next.js 15 made dynamic request APIs asynchronous; omitting `await` breaks types and runtime.
- **Map DB rows to explicit DTOs in `queries.ts` before passing props to Client Components** — Next.js serializes RSC props into HTML; passing raw rows leaks internal fields (`password_hash`, `stripe_customer_id`).
- **Use React 19 `useActionState` + `useFormStatus` for forms** — replaces manual `useState` pending flags, renders field-level Zod errors cleanly, and supports progressive enhancement.
- **Wrap slow async RSCs in `<Suspense fallback={<Skeleton />}>` and add route `loading.tsx`** — streams page chrome immediately instead of stalling TTFB on the slowest query.
- **Keep filter, sort, tab, and pagination state in URL `searchParams`, not `useState`** — produces shareable URLs and server-rendered data without `useEffect` fetch waterfalls.
- **Merge Tailwind classes via `cn()` (`src/lib/cn.ts`)** — resolves conflicting utility classes deterministically across UI primitives.

---

## 9. Error Handling

- **Return discriminated `ActionResult<T>` from every Server Action; never throw expected domain errors** — Next.js strips thrown error messages in production; typed unions let forms display exact `code`, `message`, and `fieldErrors`:
  ```ts
  export type ActionResult<T = void> =
    | { ok: true; data: T }
    | { ok: false; error: { code: ErrorCode; message: string; fieldErrors?: Record<string, string[]> } };
  ```
- **Call `unstable_rethrow(err)` (`next/navigation`) first inside any `catch` block, or keep `redirect()` / `notFound()` outside `try/catch`** — Next.js implements navigation control flow by throwing internal errors; broad `catch` blocks silently break redirects and 404s.
- **Throw typed `AppError` subclasses (`NotFoundError`, `ConflictError`, `ForbiddenError`, `ValidationError`) in `server/` and map them once at the Action / Route Handler boundary** — keeps domain code transport-agnostic while blocking raw `SqliteError` strings and stack traces from reaching clients.
- **Translate `SQLITE_CONSTRAINT_UNIQUE` to `409 CONFLICT` with a safe user message** — handles concurrent insert races cleanly without exposing table or index names.
- **Add `error.tsx` per route group and `global-error.tsx` at root** — isolates unexpected render crashes with a retry action and request ID instead of blank screens.
- **Log unexpected server errors as structured JSON (`src/server/logger.ts`) with `{ requestId, tenantId, userId, code, err }`** — speeds up production debugging while redacting `authorization`, `cookie`, `password`, and `token` fields.

---

## 10. Performance (WAL Mode, Indexes & Caching)

### Mandatory Local SQLite PRAGMAs (`src/server/db/client.ts`)

| PRAGMA | Value | Why |
|---|---|---|
| `journal_mode` | `WAL` | Allows concurrent readers while a writer commits instead of blocking readers |
| `synchronous` | `NORMAL` | Crash-safe in WAL mode while skipping per-commit `fsync` (5–10x faster writes) |
| `busy_timeout` | `5000` | Waits up to 5s on transient write lock contention instead of immediate `SQLITE_BUSY` |
| `foreign_keys` | `ON` | Defaults to OFF per SQLite connection; mandatory for referential integrity |
| `cache_size` | `-64000` | Allocates 64 MB in-memory page cache (negative = KiB) to slash disk reads |
| `temp_store` | `MEMORY` | Keeps temp B-trees and sorts in RAM instead of temporary disk files |

*(Turso manages WAL/durability server-side; `client.ts` applies file PRAGMAs on local `better-sqlite3` and ensures `foreign_keys = ON` in both modes.)*

### Indexes, Concurrency & Next.js 15 Caching
- **Lead every composite index with `tenant_id`** (e.g., `(tenant_id, status, created_at DESC)`) — every query filters by `tenant_id`, guaranteeing index range scans instead of full table scans.
- **Index every foreign key column** — SQLite never auto-indexes FKs; missing FK indexes trigger full scans during `ON DELETE CASCADE` and joins.
- **Use keyset (cursor) pagination (`WHERE tenant_id = ? AND id < ? ORDER BY id DESC LIMIT ?`) instead of `OFFSET`** — `OFFSET` scans and discards skipped rows; ULID cursors remain `O(log N)`.
- **Never hold a SQLite transaction/write lock across external HTTP calls (Stripe, email, webhooks)** — SQLite is single-writer; write a `pending` row (or outbox row), call the external API, then update status so one slow network call cannot stall the entire app.
- **Keep read transactions short in WAL mode and inspect hot queries with `EXPLAIN QUERY PLAN`** — long-lived reads prevent WAL checkpointing (unbounded `.db-wal` growth), and `EXPLAIN QUERY PLAN` catches accidental `SCAN <table>` regressions early.
- **Next.js 15 `fetch()` and `GET` Route Handlers are uncached (`no-store`) by default** — opt in explicitly via `unstable_cache` + `revalidateTag(\`tenant:${ctx.tenantId}:${entity}\`)`, ALWAYS scope cache keys/tags with `tenantId` (prevents cross-tenant cache poisoning), and NEVER call `cookies()`/`headers()` inside `unstable_cache` (Next.js throws at runtime; read `ctx` outside and pass primitives in).

---

## 11. Testing

| Layer | Tool & Target | Scope & Rule | Why |
|---|---|---|---|
| Unit | Vitest (`*.test.ts`) | Zod schemas, domain logic, error mappers, ID helpers | Millisecond feedback on pure logic |
| Integration | Vitest + `:memory:` `better-sqlite3` | Every `repo.ts`, `actions.ts`, and migration | Tests **real SQL + real migrations + real FK/STRICT constraints** in <10ms; never mock SQL |
| Tenant Isolation | Vitest (mandatory per feature) | Seed Tenant A & B; assert B gets `null`/`404` on A's IDs for read, update, delete | Automatically catches any missed `AND tenant_id = ?` predicate |
| E2E | Playwright (`e2e/*.spec.ts`) | Auth, onboarding, billing webhook, top 3 user journeys | Verifies real RSC hydration, cookies, redirects, and DB persistence end-to-end |

- **Spin up a fresh `:memory:` DB running all `db/migrations/*.sql` per test suite/case** — guarantees test isolation and continuously verifies greenfield migration replay.
- **Never mock `src/server/db/client.ts` in repository tests** — mocked DB layers pass invalid SQL, missing indexes, `STRICT` violations, and broken cascades.
- **Use `vi.useFakeTimers()` or injected clocks for TTL/expiry tests** — prevents timezone and clock-skew flakiness in CI.
- **Run Playwright against an isolated temp DB (`DATABASE_URL=file:./data/test-e2e.db`)** — prevents E2E runs from wiping developer state.

---

## 12. Environment Variables

Parse all env vars once at boot in `src/server/env.ts` with Zod and **never access `process.env` directly outside `env.ts`** — fail-fast startup catches missing secrets before traffic hits broken routes.

| Variable | Scope | Local (`better-sqlite3`) | Production (Turso) | Why |
|---|---|---|---|---|
| `DATABASE_URL` | Server | `file:./data/app.db` | `libsql://<db>-<org>.turso.io` | Single URL switches local vs Turso driver in `client.ts` |
| `TURSO_AUTH_TOKEN` | Server | *(omit locally)* | Required when `DATABASE_URL` is `libsql://` | Authenticates remote Turso read/write requests |
| `SESSION_SECRET` | Server | 32+ byte random hex | Host secret manager (32+ bytes) | Signs/HMACs session cookies & CSRF tokens |
| `APP_URL` | Server | `http://localhost:3000` | Production HTTPS origin (required) | Builds trusted OAuth, email, and webhook callback URLs |
| `NEXT_PUBLIC_APP_URL` | Public | `http://localhost:3000` | Production HTTPS origin (required) | Browser-safe canonical origin for client links |
| `LOG_LEVEL` | Server | `debug` | `info` | Keeps dev verbose without flooding prod log ingestion |
| `STRIPE_SECRET_KEY` / `STRIPE_WEBHOOK_SECRET` | Server | Optional until billing enabled (`sk_test_...`) | Required once billing enabled (`sk_live_...`) | Keeps Day-1 greenfield boot unblocked; enforces keys when billing ships |

- **Commit `.env.example` with safe local defaults; gitignore `.env*` (except `.env.example`)** — enables one-command local setup without risking leaked production credentials.
- **Never prefix secrets with `NEXT_PUBLIC_`** — Next.js inlines `NEXT_PUBLIC_*` values verbatim into public client JS bundles.

---

## 13. Deployment & SQLite Backup

- **Set `serverExternalPackages: ['better-sqlite3']` in `next.config.ts`** — native `.node` binaries fail Webpack/Turbopack bundling unless explicitly externalized.
- **Production default: Turso (`@libsql/client`) on stateless/serverless hosts (Vercel, Fly, Cloud Run)** — serverless containers have ephemeral filesystems that erase local SQLite files on cold starts.
- **Single-VPS / Docker self-hosting path**: mount `./data/` on a local persistent SSD volume (NEVER NFS/EFS — network POSIX locks corrupt SQLite) and run **Litestream** streaming WAL frames continuously to S3/R2 for sub-second RPO without stalling writers.
- **Release order: snapshot/backup -> `pnpm db:migrate` -> roll out new app version** — ensures new code never queries unmigrated columns while preserving an instant recovery point.
- **NEVER back up a live WAL-mode SQLite file with `cp` or `tar`** — copying `.db` out of sync with `-wal`/`-shm` silently corrupts backups; always use `pnpm db:backup` (`VACUUM INTO`), SQLite Online Backup API, or Litestream.
- **Turso production backups**: enable Turso Point-in-Time Recovery (PITR) AND schedule a daily logical dump (`turso db shell <db> .dump | gzip`) to independent S3/R2 storage — protects against both accidental `DELETE` and single-vendor lockouts.
- **Run a monthly automated restore drill** — restore the latest backup into a temp SQLite file and assert `PRAGMA integrity_check;` returns `ok`; an untested backup cannot be trusted during an outage.

---

## 14. Security Checklist

- [ ] **DAL auth at every entry point** — `requireTenant()` executes inside every RSC query, Server Action, and Route Handler (never middleware-only; mitigates CVE-2025-29927).
- [ ] **100% parameterized SQL (`?`) + `WHERE tenant_id = ?`** — prevents SQL injection and cross-tenant data exposure.
- [ ] **Webhook HMAC verification + idempotency** — verify signatures over raw bytes with `crypto.timingSafeEqual` (blocks timing forgery) and insert `event_id` into `webhook_events(id PRIMARY KEY)` (prevents replay and double-billing).
- [ ] **Rate limiting on auth, password reset, and public write routes** — blocks credential stuffing and SQLite write-lock exhaustion.
- [ ] **Security headers in `next.config.ts`** — enforce `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, HSTS, and strict CSP to mitigate XSS and clickjacking.
- [ ] **Strict input & upload bounds** — set Zod `.max()` string limits, Server Action `bodySizeLimit`, and explicit MIME/size checks to prevent memory DoS.
- [ ] **Zero secret leaks in logs, errors, or RSC props** — redact credentials in `logger.ts`, map DB rows to DTOs, and verify `import 'server-only'` on all server files.

---

## 15. What We Don't Do (and Why)

| Anti-Pattern | What We Do Instead | Why |
|---|---|---|
| Prisma / TypeORM / Drizzle across dual drivers | Raw SQL + `src/server/db/client.ts` | Avoids `better-sqlite3` sync vs Turso async type divergence, query-engine bloat, and SQLite dialect leaks |
| `'use client'` on `page.tsx` or `layout.tsx` | Server Components + leaf `'use client'` | Prevents shipping server trees to browsers and eliminates client fetch waterfalls |
| Auth checks only in `middleware.ts` | DAL `requireTenant()` on every entry point | Middleware can be bypassed (CVE-2025-29927) and never guards direct DAL/Action calls |
| `useEffect` + `fetch('/api/...')` for initial reads | Async Server Components + `<Suspense>` | Eliminates double round-trips, loading spinners, and redundant API routes |
| `db.transaction(async ...)` on `better-sqlite3` | `db.batch(stmts)` + optimistic `version` checks | `better-sqlite3` rejects async callbacks, and remote interactive locks stall Turso |
| External HTTP calls inside SQLite write locks | Write `pending`/outbox -> call API -> update | Single-writer SQLite blocks every concurrent write if a lock waits on network I/O |
| `SELECT *` or passing DB rows to Client Components | Explicit columns + DTO mapping | Stops sensitive columns from leaking into serialized RSC HTML payloads |
| `INTEGER PRIMARY KEY AUTOINCREMENT` | Prefixed ULID `TEXT PRIMARY KEY` | Avoids `sqlite_sequence` writes, hides tenant volume, prevents ID-type mixups |
| Mocking SQL/DB in repository tests | Real `:memory:` SQLite + real migrations | Mocks pass broken SQL, missing FK indexes, and `STRICT` type bugs |
| `cp app.db backup.db` on live WAL DB | `VACUUM INTO` / Litestream / Turso PITR | Raw `cp` misses `-wal`/`-shm` frames and silently produces corrupt backups |
| Barrel `index.ts` re-export files | Direct file imports | Prevents circular imports, preserves tree-shaking, and keeps Turbopack fast |
| `as any`, `@ts-ignore`, or empty `catch {}` | Zod parsing + `AppError` + `unstable_rethrow` | Silenced types/catches mask data corruption and swallow Next.js redirects |

---

## 16. Common Tasks Playbook

### A. Add a Database Table & Migration
1. Create `db/migrations/NNNN_add_<table_name>.sql` using `STRICT`, prefixed ULID `id TEXT PRIMARY KEY`, `tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE`, `created_at`/`updated_at`, and tenant-first composite indexes — enforces type safety, cascades, and index scans from day one.
2. Run `pnpm db:migrate && pnpm test` — verifies the migration applies cleanly on both local SQLite and a fresh `:memory:` DB.
3. Update `db/seed.ts` idempotently (`INSERT OR IGNORE`) if fixtures are needed — keeps `pnpm db:reset` reproducible.

### B. Add a Multi-Tenant Feature (`src/features/<domain>/`)
1. Define Zod input schemas and public DTO types in `schemas.ts` — creates one shared contract for Server Actions and Client forms.
2. Implement parameterized SQL in `repo.ts` (`import 'server-only'`) taking `ctx: TenantContext` first and filtering `WHERE tenant_id = ?` on every query — enforces isolation in TypeScript and SQL.
3. Add cached read helpers in `queries.ts` calling `requireTenant()` and mapping rows to DTOs — centralizes auth and strips internal fields.
4. Add `'use server'` mutations in `actions.ts` (`requireTenant()` -> Zod -> `repo` -> `revalidateTag` -> `ActionResult<T>`) — guarantees uniform auth, validation, cache invalidation, and error typing.
5. Add `__tests__/<domain>.test.ts` on `:memory:` SQLite including a **cross-tenant isolation test** proving Tenant B gets `null`/`404` on Tenant A's records — catches missing `tenant_id` predicates automatically.

### C. Add a Page (`src/app/(app)/<route>/page.tsx`)
1. Create an async Server Component `page.tsx`, `await params` and `await searchParams`, and load data via `src/features/<domain>/queries.ts` — keeps reads server-side and Next.js 15 compliant.
2. Add `loading.tsx` (skeleton) and `error.tsx` (`'use client'` fallback) beside `page.tsx` — delivers streaming UX and isolated fault tolerance.
3. Put interactive controls in `src/features/<domain>/components/*Form.tsx` (`'use client'`) using `useActionState` — keeps the page shell lightweight while surfacing typed field errors.

---

## 17. Definition of Done (AI Agents)

Before reporting any task complete, verify every item — **no exceptions**:

- [ ] **Verification suite passes**: `pnpm typecheck`, `pnpm lint`, `pnpm test`, and `pnpm build` exit `0` — proves strict types, RSC boundaries, and real-SQLite behavior hold.
- [ ] **Tenant isolation proven**: every new query/mutation calls `requireTenant()`, filters `WHERE tenant_id = ?`, returns `404` on cross-tenant miss, and passes a cross-tenant test — eliminates IDOR and cross-tenant leaks.
- [ ] **Driver parity preserved**: zero direct `better-sqlite3` or `@libsql/client` imports outside `src/server/db/client.ts`, positional `?` params only, atomic writes via `db.batch()` — guarantees Turso production parity.
- [ ] **Schema & env in sync**: DB changes live in a new forward-only `db/migrations/*.sql` file (`STRICT` + tenant-first indexes); new env vars are registered in `src/server/env.ts` and `.env.example` — prevents broken deploys.
- [ ] **No unapproved risk**: never add runtime dependencies, weaken auth/CSP rules, or drop/edit applied migrations without explicit human approval — protects supply chain, security posture, and production data.
- [ ] **Disciplined diff**: touch only files required by the task, leave zero `any`/`@ts-ignore`/secrets/dead code, and report exact commands run — keeps review fast and verifiable.
