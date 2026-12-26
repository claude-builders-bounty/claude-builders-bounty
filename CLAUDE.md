# CLAUDE.md — Next.js 15 + SQLite SaaS Engineering Guide

This file is the authoritative context for Claude Code and engineers working in this repository. Follow every rule below without asking clarifying questions unless a requirement explicitly conflicts with these constraints.

---

## 1. Stack & Pinned Versions
- **Framework:** Next.js `15.x` (App Router only — `src/app/`)
- **Language:** TypeScript `5.x` (`strict: true`, `noUncheckedIndexedAccess: true`)
- **Database:** SQLite via `better-sqlite3` (local/single-node VPS) or `@libsql/client` (Turso edge/production)
- **Query / Schema Layer:** Drizzle ORM (`drizzle-orm` + `drizzle-kit`) — zero raw string-interpolated SQL
- **Auth & Sessions:** Stateless signed HTTP-only cookies or Auth.js v5 (`next-auth@5`) backed by SQLite `sessions` table
- **Validation:** `zod` for all Server Actions, Route Handlers, and `process.env` parsing (`src/lib/env.ts`)
- **Styling:** Tailwind CSS `v4` + `clsx` / `tailwind-merge` (`cn()` helper)
- **Testing:** `vitest` (unit/DB) + `@playwright/test` (critical auth/billing E2E flows)

---

## 2. Folder Structure
```text
src/
├── app/
│   ├── (marketing)/          # Public landing, pricing, legal pages (SSG/ISR)
│   ├── (auth)/               # /login, /signup, /verify
│   ├── (app)/                # Authenticated SaaS workspace (layout enforces session)
│   │   ├── dashboard/
│   │   └── settings/
│   ├── api/
│   │   ├── health/route.ts   # Liveness check (SELECT 1)
│   │   └── webhooks/         # Stripe/external webhooks (signature verified)
│   ├── layout.tsx
│   └── globals.css
├── components/
│   ├── ui/                   # Pure presentational primitives (Button, Input, Card)
│   └── features/             # Domain-coupled client/server components
├── db/
│   ├── index.ts              # Singleton SQLite/Turso client + PRAGMA setup
│   ├── schema.ts             # Single source of truth for Drizzle tables & relations
│   └── migrations/           # Generated SQL migrations (never hand-edited after apply)
├── actions/                  # Next.js Server Actions ("use server"), one file per domain
└── lib/
    ├── auth.ts               # Session helpers (requireUser(), getSession())
    ├── env.ts                # Zod-validated environment variables
    └── utils.ts              # Pure helpers (cn, formatCurrency, slugify)
```

---

## 3. Naming Conventions
- **Routes & Folders:** `kebab-case` (`src/app/(app)/billing-settings/page.tsx`)
- **React Components:** `PascalCase` filenames & exports (`PricingTable.tsx`)
- **Server Actions & Utilities:** `camelCase` (`src/actions/billing.ts` → `createCheckoutSession`)
- **Database Tables & Columns:** `snake_case` in SQLite (`created_at`, `organization_id`, `stripe_customer_id`); map cleanly in Drizzle `schema.ts`.
- **Timestamps:** Store Unix epoch integers (`integer("created_at", { mode: "timestamp" })`) or ISO-8601 UTC strings consistently—never mix local timezone strings.
- **IDs:** Use `crypto.randomUUID()` or `nanoid` text primary keys (`id: text("id").primaryKey()`) to avoid sequential ID enumeration (IDOR).

---

## 4. SQL & Migration Rules (Opinionated)
1. **WAL Mode Always On:** In `src/db/index.ts`, immediately execute:
   ```ts
   sqlite.pragma("journal_mode = WAL");
   sqlite.pragma("foreign_keys = ON");
   sqlite.pragma("busy_timeout = 5000");
   ```
   *Reason:* Prevents `SQLITE_BUSY` errors under concurrent Next.js Server Component reads and enforces foreign-key cascades.
2. **Never Edit Applied Migrations:** Always modify `src/db/schema.ts`, then run `npx drizzle-kit generate` and `npx drizzle-kit migrate`.
3. **Every Query Scoped by Tenant/User:** Multi-tenant queries MUST include `and(eq(table.id, id), eq(table.userId, user.id))` in the `WHERE` clause. Never fetch by `id` alone and check ownership in JS afterward.
4. **Transactions for Multi-Step Writes:** Wrap credit deductions, webhook idempotency inserts, and team invites in `db.transaction((tx) => { ... })`.
5. **Parameterized Queries Only:** Never build SQL with template literals (`sql.raw` is banned unless wrapping a compile-time constant).

---

## 5. Component & Server Action Patterns
- **Server Components by Default:** Keep pages and layouts as React Server Components (`async function Page()`). Only add `"use client"` to leaf interactive components (forms, modals, charts).
- **Zero Direct DB Calls in Client Components:** Client components call Server Actions in `src/actions/` or typed Route Handlers—never import `src/db` into a `"use client"` file.
- **Standard Server Action Shape:**
  1. Authenticate (`const user = await requireUser();`)
  2. Validate input (`const parsed = Schema.safeParse(raw);` — return `{ error }` on failure, never throw raw Zod errors to UI)
  3. Execute tenant-scoped DB write
  4. `revalidatePath(...)` and return `{ data }` or `{ error }`
- **Security Headers & Cookies:** Enforce `HttpOnly`, `SameSite=Lax`, `Secure` (in prod) on session cookies, and configure `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, and `Content-Security-Policy` in `next.config.ts`.

---

## 6. Dev Commands
```bash
npm run dev              # Start Next.js 15 dev server (Turbopack)
npm run build            # Production build + TypeScript check
npm run lint             # ESLint + Next.js core-web-vitals rules
npx tsc --noEmit         # Strict TypeScript verification
npx drizzle-kit generate # Generate SQL migration from src/db/schema.ts
npx drizzle-kit migrate  # Apply pending migrations to SQLite DB
npx drizzle-kit studio   # Inspect local SQLite tables in browser
npm test                 # Run Vitest unit & DB integration tests
```

---

## 7. What We Don't Do (and Why)
- **No `pages/` Router:** Mixing Pages Router and App Router fragments auth middleware and layouts.
- **No `auto-increment` Integer Primary Keys on Public Resources:** Exposes user counts and invites trivial IDOR enumeration (`/api/invoices/1042`).
- **No `dangerouslySetInnerHTML` or Unvalidated Redirects:** Prevents stored/reflected XSS and open-redirect phishing.
- **No Unbounded `SELECT *` in List Endpoints:** Always specify `.limit()` and explicit column projections so large blobs or secret fields never leak to client props.
- **No Secrets in `NEXT_PUBLIC_*`:** Only public URLs/keys belong in `NEXT_PUBLIC_*`; API keys and signing secrets stay server-only via `src/lib/env.ts`.
