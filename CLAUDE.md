# CLAUDE.md — Next.js 15 + SQLite SaaS

You are working on a production SaaS built with Next.js 15 App Router and SQLite.

## Stack & versions
- Next.js 15 (App Router, Server Components by default)
- React 19, TypeScript strict
- SQLite via better-sqlite3 (local) or Turso (libSQL) in prod
- Tailwind CSS + shadcn/ui
- Auth: Auth.js / Clerk
- Validation: Zod

## Folder structure
- `app/` — routes, layouts, server actions
- `components/` — reusable UI (server components by default)
- `lib/` — db client, auth, utils, zod schemas
- `db/` — schema, migrations, seed
- `tests/` — unit and e2e

## Naming conventions
- Files: kebab-case
- Components: PascalCase
- Server Actions: `action<Verb>`, always `"use server"` at top
- DB tables/columns: snake_case
- Zod schemas: `<Entity>Schema`

## Database & migrations
- Never edit existing migration files; always add a new migration.
- Use parameterized queries only. No string concatenation in SQL.
- Wrap multi-step writes in transactions.
- `better-sqlite3` is synchronous; do not call it in Edge runtime.
- For Turso, use libSQL client and keep queries async.

## Dev commands
- `pnpm dev` — start dev
- `pnpm build` — build
- `pnpm db:migrate` — run migrations
- `pnpm test` — tests
- `pnpm lint` — lint

## Patterns to follow
- Default to Server Components; add `"use client"` only for interactivity.
- All mutations go through Server Actions or route handlers, not client fetch directly.
- Validate all inputs with Zod at the boundary.
- Return typed results from actions; handle errors explicitly.
- Use `revalidatePath`/`revalidateTag` after mutations.

## Anti-patterns to avoid
- Do NOT use `any`; use `unknown` + narrowing.
- Do NOT put secrets in client components.
- Do NOT use ORM-heavy abstractions if raw parameterized SQL is simpler.
- Do NOT fetch in `useEffect` when a Server Component can fetch.
- Do NOT disable TypeScript strict or lint rules to make code pass.

## What we don't do (and why)
- No multi-database abstraction: we are SQLite/Turso only, keep it simple.
- No global state library unless necessary: prefer server state + URL state.
- No unvalidated form submissions: every input passes Zod.
