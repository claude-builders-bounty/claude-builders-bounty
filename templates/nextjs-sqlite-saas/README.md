# Next.js 15 + SQLite SaaS — `CLAUDE.md` template

An opinionated context file for a greenfield SaaS repo built with **Next.js 15
App Router** and **SQLite (better-sqlite3)** — plus the skeleton it was written
against, so every rule in it is demonstrably true and executable.

- **`CLAUDE.md`** — the template. 11 sections, 21 SQL/migration rules, 11
  component rules, one reason attached to each.
- **`skeleton/`** — a real, buildable project that implements the rules
  (migrations, migration runner with checksums, queries, server actions,
  server components, tests).
- **`evidence/verification.md`** — the output of every command below, pasted
  as it ran.

## Use it in 3 steps

```bash
cp templates/nextjs-sqlite-saas/CLAUDE.md /path/to/your-repo/CLAUDE.md
cp -r templates/nextjs-sqlite-saas/skeleton/. /path/to/your-repo/   # optional: start from the skeleton
cd /path/to/your-repo && npm install && npm run db:migrate && npm run db:seed
```

Then `cp .env.example .env.local` and `npm run dev`.

Greenfield? Copy both, delete `app/page.tsx`'s marketing copy, keep the rest.
Existing repo? Copy only `CLAUDE.md`, then change the pinned versions in
section 1 to the ones you actually run — every rule that references a version
references it there, and nowhere else.

## What "opinionated, not generic" means here

Every rule is written as **rule → what to do → why**. A sample:

> **R5 — `PRAGMA foreign_keys = ON` on every connection.** Why: SQLite defaults
> it to OFF per connection; without it every `REFERENCES` clause is decoration.

> **R7 — Time is `INTEGER` epoch milliseconds, never TEXT, never `Date`.** …
> Why: text timestamps sort wrong across time zones and `Date` objects silently
> stringify to locale-dependent values.

Section 10 is the other half: a table of **what we don't do**, with the reason
and the thing to do instead (no ORM, no second SQLite driver, no runtime schema
sync, no `OFFSET` pagination, no `useEffect` fetching, no `any` …).

## Why the skeleton is in the repo

A context file that describes a project nobody can build is a wish. The
skeleton is the smallest project where every claim is testable:

```bash
npm test              # 7 node:test cases on a throwaway database
npm run verify        # 12 checks: migrations, pragmas, FK/CHECK/UNIQUE, soft delete, uuidv7, epoch-ms
npm run context:audit # 11 checks: does CLAUDE.md still describe this repo?
npm run typecheck     # tsc --noEmit, strict
npm run build         # next build; /projects and /api/health must be ƒ (dynamic)
```

`context:audit` is the interesting one: it parses `CLAUDE.md` and fails when the
folder tree names a path that does not exist, when a documented `npm run` script
is missing from `package.json` (or a script is undocumented), when a pinned
version in section 1 disagrees with `package.json`, when a migration opens its
own transaction, when a component imports the database, or when a page that
reads SQLite is not `force-dynamic`. **A context file that lies costs exactly
one clarifying question per lie.**

## Adapting it to a different stack

1. Section 1 is the only place versions live — change it, run
   `npm run context:audit`, fix what it flags.
2. Sections 5 and 10 are the real content. If you use Postgres, keep R1–R4
   (forward-only, checksummed, runner-owns-transaction), R10, R13–R17 and delete
   the SQLite-specific pragmas.
3. Section 11 is the definition of done. Keep it short enough that a person
   actually runs it.

## Requirements

Node >= 20.11 (verified on Node 22 LTS and Node 26.13; `better-sqlite3` 13
ships prebuilt binaries for both). No Docker, no network at test time.
