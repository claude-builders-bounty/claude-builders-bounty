# CLAUDE.md template for a Next.js 15 + SQLite SaaS project — Bounty #2 ($75)

An opinionated, drop-in `CLAUDE.md` for a greenfield Next.js 15
(App Router, TypeScript) + SQLite SaaS, **plus the runnable sample it
was written against**. Unlike a markdown-only template, every rule here
points at a real file that was executed: if a rule has no code behind
it, it is not in the document.

## Layout

- `CLAUDE.md` — the template (the deliverable)
- `README.md` — this file
- `sample/` — minimal runnable Next.js 15 + SQLite app
  - `src/db/schema.ts` — organizations + users, integer cents,
    Unix-ms timestamps, text IDs, `org_id` on every tenant table
  - `src/db/client.ts` — singleton connection, WAL / foreign_keys /
    busy_timeout pragmas
  - `src/db/migrations/` — Drizzle migration generated from the schema
  - `src/lib/organizations.ts` — server-only helpers, Zod validation,
    org-scoped queries, sync better-sqlite3 transactions
  - `src/app/page.tsx` — Server Component + Server Action
  - `src/app/api/organizations/route.ts` — GET-only route handler
  - `tests/` — 7 Vitest tests (schema constraints + lib helpers)
  - `scripts/smoke.ts` — migrate + one full CRUD cycle

## 3-step quick start

```bash
cd sample
npm install
npm run db:migrate && npm run smoke && npm test
```

Then copy `CLAUDE.md` into your own repo, change the names, and start
from the Commands section.

## Verified 2026-12-02 (Node v24.22.1, npm 10.9.4)

| Check | Command | Result |
|---|---|---|
| Migration generates | `npm run db:generate` | `0000_tired_rogue.sql`, 2 tables, 1 FK |
| Migration applies | `npm run db:migrate` | `Migrations applied to ./data/app.db` |
| CRUD smoke | `npm run smoke` | CREATE / READ / UPDATE / DELETE, ends `SMOKE OK` |
| Unit tests | `npm test` | 2 files, **7 passed, 0 failed** |
| Typecheck | `npm run typecheck` | clean |
| Production build | `npm run build` | succeeds; `/` and `/api/organizations` listed |
| Production server | `next start` + curl | `/` renders org list; `/api/organizations` → 400 without `orgId`, `[]` with one |

Two real gotchas found while building the sample, both documented in
the template: (1) better-sqlite3 v11 has no prebuilt binary for Node 24
and its `node-gyp` rebuild fails where `chown` is blocked — the sample
uses better-sqlite3 v12. (2) better-sqlite3 transactions are
synchronous — an `async` transaction callback throws `Transaction
function cannot return a promise`; the test suite caught this before
submission.

## better-sqlite3 vs Turso

Short version: the template is written for better-sqlite3 on a single
server. The last section of `CLAUDE.md` is a comparison table plus a
migration guide — transactions go sync → async, the singleton becomes a
per-request client, writes go to the primary only. Pick one before you
write code; do not run better-sqlite3 on two servers behind a load
balancer.
