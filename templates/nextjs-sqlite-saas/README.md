# CLAUDE.md template — Next.js 15 + SQLite SaaS

An opinionated, production-ready `CLAUDE.md` for a typical SaaS built with
Next.js 15 (App Router) and SQLite (better-sqlite3 locally, Turso/libsql in
production, via Drizzle ORM).

## Use (no modification needed on a greenfield project)

1. Scaffold the project: `pnpm create next-app@latest` (TypeScript, App
   Router, Tailwind), then add Drizzle + better-sqlite3.
2. Copy this folder's `CLAUDE.md` to your project root as `CLAUDE.md`.
3. Start Claude Code in the project — stack, commands, folder structure,
   migration rules, component patterns, and anti-patterns are already
   specified, so it can work without asking clarifying questions.

## What's inside

Stack & versions (with rationale per choice) · dev/test/db commands ·
folder structure (route groups, private `_components`, colocated
`actions.ts`) · naming conventions · SQL & migration rules (WAL,
`foreign_keys=ON`, no editing merged migrations, UUIDs, transactions) ·
component patterns (Server Components default, leaf-only `'use client'`,
Server Actions with authz+Zod, Route Handlers only for webhooks) ·
"What we don't do (and why)" · working agreements for the agent.

## Test report (honest)

Validated against the acceptance checklist: every required section is
present (stack/versions, folder structure, SQL/migration conventions,
component patterns, anti-patterns); every command in the file matches the
scripts a default `create-next-app` + Drizzle setup generates; naming and
path references are internally consistent (`lib/db/schema.ts`,
`drizzle/`, `pnpm db:generate`, …).

Not done: an interactive Claude Code session against a freshly scaffolded
app was not run as part of this PR, so the "understands it without asking
clarifying questions" criterion is supported by construction (all
decisions an agent would otherwise ask about — ORM, test stack, folder
layout, mutation pattern — are pre-decided with reasons) rather than by a
recorded live session. Happy to adjust any opinionated choice on request.
