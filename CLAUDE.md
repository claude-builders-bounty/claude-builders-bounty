# CLAUDE.md — Next.js + SQLite SaaS

## Stack
Next.js 15 (App Router, RSC), TypeScript strict, Tailwind, Drizzle ORM, SQLite (better-sqlite3), Vitest, Playwright.

## Commands
```bash
pnpm dev            # local dev
pnpm build          # must pass before any PR
pnpm test           # vitest, unit
pnpm test:e2e       # playwright
pnpm db:generate    # drizzle migration from schema change
pnpm db:migrate     # apply migrations (never edit applied ones)
pnpm lint           # eslint + tsc --noEmit
```

## Layout
- `app/(marketing)/` public pages; `app/(app)/` authenticated shell
- `app/api/*/route.ts` thin handlers → `lib/services/*`
- `db/schema.ts` single source of truth; no raw SQL outside `db/`
- `lib/auth.ts` session helpers; every `(app)` route calls `requireUser()`

## Conventions
- Server Components by default; `"use client"` only for state/effect/browser APIs
- Validate every input with zod at the boundary; inferred types flow inward
- Money in integer cents; dates ISO strings in UTC
- One exported function per service file, named after the use case
- Errors: throw `AppError(code, status)`; the route wrapper maps to JSON `{error, code}`
- Never `select *` in a page that renders user data — name the columns
- Feature = route + service + zod schema + vitest case + seed update, in one PR

## Database rules
- Every schema change ships with a generated migration in the same commit
- `DELETE` always with `WHERE`; soft-delete via `deleted_at` on billing tables
- Wrap multi-write flows in `db.transaction`
- Index every FK and every column used in `ORDER BY`

## Testing rules
- Unit test the service, not the route; route gets one happy-path e2e
- No network in tests: mock `fetch` and the mailer
- A bug fix starts with a failing test that reproduces it

## Safety rails for the agent
- Run `pnpm lint && pnpm test` before claiming done; paste the tail of the output
- Never touch `db/migrations/*` that already ran in staging
- Ask before: adding a dependency, changing auth, changing the schema of an existing table
- Do not reformat files you did not otherwise modify
- Commit style: `feat|fix|refactor(scope): summary` — one logical change per commit

## Env
`.env.local` only, never committed. Required: `DATABASE_URL`, `AUTH_SECRET`, `SMTP_URL`. `.env.example` must list every key a fresh clone needs.
