# CLAUDE.md template — Next.js 15 + SQLite SaaS

The deliverable for bounty #2: an opinionated, production-ready `CLAUDE.md`
for a greenfield SaaS on **Next.js 15 (App Router) + SQLite
(better-sqlite3)** — plus the greenfield skeleton that proves it.

## What's in here

| Path | What it is |
| --- | --- |
| `CLAUDE.md` | The template. Copy it into a new repo's root **unmodified**. |
| `skeleton/` | A minimal, runnable greenfield project that matches the template file-for-file — and carries its own copy of `CLAUDE.md`. |
| `test.sh` | Proves the doc and the skeleton agree, in both directions. |

## How to use it

1. Copy `CLAUDE.md` into your new repo's root, and `skeleton/` alongside it
   (or scaffold with `create-next-app@15` and follow the folder structure —
   the skeleton shows the target shape).
2. `pnpm install && cp .env.example .env && pnpm db:migrate && pnpm db:seed`
3. `pnpm dev`

Claude Code picks the file up automatically at the repo root. Every rule in
it carries its reason, so the agent can defend *and* adapt the conventions
instead of guessing — and when it disagrees with one, it says so in the PR
instead of routing around it.

## How it's tested

```sh
bash test.sh
```

Structural checks always run (no dependencies):

- the required sections exist — Stack & versions, Dev commands, Folder
  structure, Naming conventions, SQL & migration conventions, Component
  patterns, Environment & config, Testing, What we don't do, The Turso swap;
- every path the doc references exists in `skeleton/` (runtime artifacts like
  `data/` and `.env` are checked against `.gitignore` instead);
- every `pnpm <script>` in the doc exists in `skeleton/package.json`, and
  every script there is documented — both directions;
- migration files follow `NNNN_slug.sql` and are contiguous from `0001`;
- `skeleton/CLAUDE.md` is byte-identical to the template.

Runtime checks run when `skeleton/node_modules` exists (i.e. after
`cd skeleton && pnpm install`): `node --test`, `tsc --noEmit`, `eslint`,
`next build`.

## Design decisions (the short version)

- **better-sqlite3 by default, Turso documented** — the swap is one file
  (`db/connection.ts`) because SQL is the abstraction.
- **No ORM.** Typed query modules + hand-written SQL; the whole database is
  one grep-able file.
- **node:test, not vitest/jest.** Zero dependencies; Node ≥ 22.18 runs `.ts`
  tests natively via type stripping.
- **Every rule has a reason**, and the skeleton enforces them: the doc is
  checked against a real project, not against good intentions.