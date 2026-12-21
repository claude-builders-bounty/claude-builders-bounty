# CLAUDE.md — Next.js 15 + SQLite SaaS

> Opinionated project rules. Rules with reasons beat rules without them:
> if you think a rule is wrong for the task at hand, say so explicitly
> instead of silently breaking it.

## Stack & versions

| Layer | Choice | Why |
|---|---|---|
| Framework | Next.js 15 (App Router), React 19 | Server Components are the default data path; the Pages Router is a second mental model we don't need |
| Language | TypeScript 5, `strict: true` | `strict` from day one — retrofitting strictness costs more than writing carefully |
| Styling | Tailwind CSS v4 (`@tailwindcss/postcss`, CSS-first config) | v4 has no `tailwind.config.js` to drift out of sync; utilities keep styles next to markup |
| Database | SQLite via Drizzle ORM; `better-sqlite3` locally, Turso/libsql in production | One schema, two drivers; Drizzle keeps SQL visible in generated migrations instead of hiding it behind an ORM |
| Validation | Zod at every trust boundary | Client input, form posts, webhook bodies — all untrusted until parsed |
| Tests | Vitest + Testing Library (unit/component), Playwright (e2e) | Fast unit loop, real-browser e2e only for critical flows |
| Tooling | pnpm, Biome (lint + format), Node 22 LTS | One tool for lint/format; pnpm's strict `node_modules` catches phantom dependencies |

## Commands

```bash
pnpm dev            # dev server (Turbopack)
pnpm build && pnpm start
pnpm typecheck      # tsc --noEmit — must pass before any commit
pnpm lint           # Biome check
pnpm test           # Vitest (watch in dev, run in CI)
pnpm test:e2e       # Playwright
pnpm db:generate    # drizzle-kit generate after editing lib/db/schema.ts
pnpm db:migrate     # apply migrations (also run automatically in dev setup)
pnpm db:studio      # browse local SQLite
```

Run `pnpm typecheck && pnpm test` before declaring any task done.

## Folder structure

```
src/
  app/
    (marketing)/          # public pages: /, /pricing
    (auth)/               # /login, /signup
    (app)/                # authenticated app: /dashboard, /settings
      dashboard/
        _components/      # private to this route (underscore = not a route)
        actions.ts        # Server Actions for this route's mutations
    api/                  # ONLY webhooks, cron, external callbacks
  components/
    ui/                   # dumb, reusable primitives (Button, Input, Dialog)
    features/             # composed feature components
  lib/
    db/
      schema.ts           # the ONLY place tables are defined
      queries.ts          # read queries used by Server Components
      client.ts           # drizzle client (WAL + foreign_keys=ON, see below)
    auth.ts               # session helpers; never hand-roll token crypto
    logger.ts             # use this, never console.log in committed code
drizzle/                  # generated migrations — committed, never hand-edited after merge
e2e/                      # Playwright specs
```

Route groups keep public/auth/app layouts separate without URL nesting.
Underscore folders are the App Router's built-in "private" folder — use them
instead of inventing a `components/` folder inside every route.

## Naming conventions

- Components: `PascalCase.tsx`, file name exactly matches the exported
  component — greppable, and renames are safe.
- Hooks: `useThing.ts`. Server-only modules: `*.server.ts` and start with
  `import 'server-only'` — so a client import fails at build time instead
  of shipping server code to the browser.
- DB tables/columns: `snake_case` plural tables (`workspaces`,
  `created_at`). TS objects stay `camelCase`; Drizzle maps between them.
- Zod schemas: suffix with `Schema` (`createWorkspaceSchema`) and derive
  types with `z.infer<typeof …>` — one source of truth for runtime + types.
- No default exports except `page.tsx` / `layout.tsx` / `route.ts`
  (framework-mandated). Named exports survive renames and refactors.

## Database & migration rules

1. **Schema lives only in `lib/db/schema.ts`.** Edit it, run
   `pnpm db:generate`, commit the generated SQL in `drizzle/` with your PR.
2. **Never edit a migration that has merged.** Generate a new one. Edited
   history breaks every other developer's database differently.
3. **Parameterized queries only.** Drizzle expressions or `sql` templates
   with bound parameters — never string-interpolate user input into SQL.
4. **SQLite pragmas are not defaults:** the client sets `journal_mode=WAL`
   (concurrent reads don't block the single writer) and
   `foreign_keys=ON` (SQLite ships with FK enforcement *off*; without this
   your constraints are decoration).
5. **IDs are `text` UUIDs**, generated in-app. Autoincrement integers leak
   row counts and make external IDs guessable.
6. **Timestamps:** `created_at` / `updated_at` as
   `integer(..., { mode: 'timestamp_ms' })`, UTC, `notNull`, DB-side default
   for `created_at`; `updated_at` bumped by application code in the same
   write. Never store local-time strings.
7. **Indexes:** index every foreign key and every column you filter/order
   by in a hot path — SQLite won't do it for you.
8. **Multi-write mutations run in a transaction.** A workspace invite and
   its audit row land together or not at all.
9. **Destructive migrations** (drop column/table, data rewrite) need a PR
   note: backup taken, rollback story, and a deploy order that keeps old
   code working mid-migration.
10. **No `SELECT *` in hand-written queries** — name the columns. Star
    selects silently change shape when a migration lands.

## Component & data patterns

- **Server Components by default.** Data fetching happens in Server
  Components (or `lib/db/queries.ts` helpers they call), never `useEffect`.
  Effect-fetching creates waterfalls, double-render flicker, and loading
  states the server could have skipped entirely.
- **`'use client'` goes on leaf interactive components only** (buttons,
  forms, dialogs). Pushing it up the tree re-renders whole subtrees on the
  client and ships their imports to the browser.
- **Mutations are Server Actions** in the route's `actions.ts`. Every action
  must, in order: check the session, parse input with Zod, authorise the
  specific resource, then write. Never trust a hidden form field for an ID
  or a role.
- **Route Handlers (`app/api/**`) are only for webhooks, cron, and external
  callbacks** — things that can't be Server Actions. App-internal mutations
  via `api/` add a network hop and a second auth surface.
- **Streaming:** wrap slow sections in `<Suspense>` with `loading.tsx`
  skeletons so the shell renders immediately.
- Add `loading.tsx`, `error.tsx`, and `not-found.tsx` at route segments
  that can fail; a bare white crash screen is a bug report waiting to happen.
- Images via `next/image` with explicit `width`/`height` or `fill`+`sizes`
  (CLS is a ranking factor and a UX bug). Server-only secrets never get the
  `NEXT_PUBLIC_` prefix — that prefix inlines the value into client bundles
  permanently.

## What we don't do (and why)

- **No `pages/` directory.** Two routers = two data models in one repo.
- **No class components, no new client state libraries** without a PR
  discussion. Server state belongs to React cache/RSC; local UI state is
  `useState`. A global store hides data flow instead of fixing it.
- **No `any`.** Parse with Zod and use `unknown` at boundaries; `any` is a
  silent `// @ts-ignore` with better PR optics.
- **No `useEffect` data fetching** (see patterns above).
- **No direct DB imports in components.** Components receive data as props
  or call Server Actions; client components must never be able to import
  the Drizzle client, even by accident (`*.server.ts` enforces this).
- **No barrel-file re-exports in `lib/db`** (`index.ts` re-exporting
  everything) — they create import cycles and defeat tree-shaking.
- **No `console.log` in committed code** — use `lib/logger.ts` so log
  levels and formatting stay consistent.
- **No editing merged migrations, no `--force` pushes.** Generate forward;
  rewrite history only on a branch nobody else uses.
- **No hand-rolled auth/session crypto.** Use the auth library; password
  hashing and token rotation are not skills to reinvent.

## Working agreements for Claude Code

- Read the closest existing feature (route + `actions.ts` + queries) before
  writing new code; new code should be indistinguishable from it.
- Smallest diff that solves the task. No opportunistic refactors, no drive-by
  formatting of untouched files.
- Schema changes, new dependencies, and anything touching auth/migrations:
  propose the plan first, wait for approval, then implement.
- Finish with `pnpm typecheck && pnpm test` and report the results; if a
  command fails, fix it or say so plainly — never claim green without running.
- When a convention in this file changes, update this file in the same PR.
