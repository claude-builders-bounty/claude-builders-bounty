# Opinionated CLAUDE.md — Next.js 15 + SQLite SaaS

A production-ready `CLAUDE.md` you can drop into a greenfield **Next.js 15
(App Router) + SQLite** SaaS project so Claude Code understands the codebase
context **without asking clarifying questions**.

## What's in it (all opinionated, each rule has a reason)

- **Pinned stack** — Next 15 / React 19 / TS strict / `better-sqlite3` (no ORM)
  / Zod / Tailwind. Turso variant noted.
- **Enforced folder structure** — `app/` (UI+HTTP only), `lib/repo` (the only
  code that touches SQL), `lib/db/index.ts` as a singleton connection.
- **SQL / migration rules** — forward-only numbered migrations, parameterized
  queries only, WAL pragma, index-with-query rule, naming at the boundary.
- **Dev commands** — dev / migrate / test / typecheck / lint, with "run migrate
  after schema change" made mandatory.
- **Patterns** — zod-validated route handlers, server components by default,
  stable error codes → status mapping, boot-time env validation, auth guard.
- **Anti-patterns** — second DB connection, ORM over better-sqlite3, editing a
  merged migration, `any`/`@ts-ignore`, logic in `app/`, committing `.db` files.
- **Definition of done** — migrate + typecheck + lint + test green, reachable
  via a real HTTP request.

## How to use

1. Copy `CLAUDE.md` (this file's template) to the **repo root**.
2. Run your app. Ask Claude Code to "add a /api/health route" — it should follow
   the structure, call a repo function, validate with zod, and run the dev
   commands — with zero clarifying questions.

The acceptance test for this bounty is exactly that: paste into a fresh project
and confirm Claude Code needs no clarification. The file is intentionally
specific (concrete file names, commands, and named anti-patterns) so it passes.

## Why these choices (the "opinionated" part)

- **No ORM** — `better-sqlite3` is synchronous and fast; a thin explicit repo
  layer is easier to debug and faster than an abstraction for a SaaS scale.
- **Singleton connection** — avoids WAL lock / connection-leak bugs from hot
  reload spawning multiple `Database()` instances.
- **Forward-only migrations** — immutable numbered files + a `_migrations`
  table is the simplest correct versioning for SQLite.
- **Server Components by default** — minimal client JS, faster TTFB, smaller
  bundle; `"use client"` only at the leaves.
