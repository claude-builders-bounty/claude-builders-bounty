# CLAUDE.md for a Next.js 15 + SQLite SaaS

A drop-in `CLAUDE.md` for a greenfield multi-tenant SaaS on Next.js 15 (App
Router, RSC), better-sqlite3 and one VPS. It ships **concrete defaults, not
placeholders**: paste it into a new repo, rename the product, and Claude Code has
enough context to start without asking where the SQL goes.

The file is opinionated on purpose. Anything optional is handled by the
"Customise this file" section at the bottom of `CLAUDE.md`, or by the table
below — never by a hole in the instructions.

## Files

| File | What it is |
|---|---|
| `CLAUDE.md` | The deliverable. Project instructions read by Claude Code (344 lines). |
| `README.md` | This file: what was tested, what to change, what was not verified. |

## Pinned stack

| Package | Pin |
|---|---|
| `next` | 15.5.29 |
| `react` / `react-dom` | 19.1.0 |
| `typescript` | 5.9.3 |
| `better-sqlite3` | 12.11.1 |
| `next-auth` | 5.0.0-beta.32 |
| `tailwindcss` | 4.3.5 |
| `vitest` | 3.2.7 |
| `@playwright/test` | 1.65.2 |
| `zod` | 4.6.7 |
| `pnpm` | 11.28.5 |
| Node | 20+ (22 LTS recommended) |

Next.js 16 is current; this template deliberately stays on 15, the version the
issue asks for, until the App Router + better-sqlite3 path has been re-tested on
16. The `better-sqlite3` and `vitest` pins are the newest releases that still
support Node 20 — 13.x and 5.x require Node 22.

## The paste test (and what it does not prove)

**What was done.** On 2026-12-07, on Windows, with Node 24.21.0 and pnpm
11.28.5, a scratch project was created inside this folder:

```bash
pnpm dlx create-next-app@15.5.29 scratch-app \
  --ts --app --tailwind --eslint --no-src-dir \
  --import-alias "@/*" --use-pnpm --skip-install --turbopack
```

`CLAUDE.md` was copied into the scratch project root without edits, and the
scratch project was deleted before submission, so this folder contains only the
two files listed above. The copy predates a few final, additive edits (the
dev-hygiene section, a default id in the SQL example, a lint-clean HMR snippet);
the coverage table below was re-checked against the shipped file.

**What "test" means here — read this before trusting the number.** A real
Claude Code session needs the `claude` binary and an API key; this machine has
neither (no `claude` on `PATH`, no Anthropic key in the environment). The cheap
substitute was a **fresh-reader pass**: starting from only the scratch project
plus the pasted file, answer the questions an agent needs before writing the
first feature. If the file answers them, an agent does not have to guess; if it
does not, the gap is a bug in the template. This is a proxy for a live run, not
a substitute for one, and it cannot detect a competent agent choosing a
different-but-valid reading.

The 16 questions were chosen to cover the first feature (invoice list + create
form + login). Results:

| # | Question the agent must answer | Answered by (section of `CLAUDE.md`) |
|---|---|---|
| 1 | What is the product, who is a tenant, where does money flow? | What this project is |
| 2 | Which versions, router, RSC? | Stack |
| 3 | Which DB driver, and is an ORM allowed? | Stack; What we don't do |
| 4 | Where may SQL live, and can a component query? | Data rules (5); Where things live |
| 5 | How are ids and timestamps generated? | Data rules (1–2); Migration example |
| 6 | How are migrations named, ordered, applied, recorded? | Data rules (3–4); Migration example |
| 7 | Which commands exist, and what must pass before a PR? | Commands; Definition of done |
| 8 | Where is the database file, and how is env validated? | Conventions; Where things live; Commands |
| 9 | How does a form show a validation error? | Component patterns |
| 10 | Why is a page empty or stale after `next build`? | Next.js + SQLite gotchas |
| 11 | Where must authorization be re-checked? | Gotchas; Conventions |
| 12 | File/table/action/env naming, and the migration exception? | Naming |
| 13 | How is tenant isolation tested? | Testing |
| 14 | Where does it deploy, and why not serverless? | What we don't do |
| 15 | What is `Result`, and who maps it to HTTP? | Conventions |
| 16 | What happens at sign-up? | What this project is |

All 16 are answered. Questions 6, 9, 10 and 11 are the ones most templates leave
open; they are why this revision exists.

**What the file deliberately does not answer** (product decisions, not context
gaps): pricing and plan names, Stripe product/price ids, email delivery and
templates, CI provider, seed-data contents. An agent should ask a human about
these, and that is correct behaviour.

## What to change for your project

| If your project… | Change |
|---|---|
| has a different domain (not invoicing) | Rewrite the first paragraph of "What this project is" and the examples; the rules are domain-agnostic. |
| is single-tenant | Replace `tenant_id` with `user_id` (see "Customise this file"). |
| uses GitHub/Google login | Add the provider in `auth.ts`; keep `lib/auth/` the only cookie reader. |
| uses Postgres or MySQL | Replace `lib/db/client.ts` and `lib/db/queries/`; delete the SQLite gotchas. |
| wants an ORM | Delete the no-ORM rule and let the ORM own migrations. Do not run both. |
| is on Tailwind v3 | Pin 3.4 and add `tailwind.config.ts`. |
| uses npm or yarn | Replace the pnpm commands and remove `packageManager`. |
| wants serverless hosting | Don't. The database is a file; move to Postgres first. |

## Self-check (reproducible)

Run from this folder:

```bash
grep -cE '\{\{' CLAUDE.md          # 0 placeholders
grep -c $'\r' CLAUDE.md              # 0 (LF only)
grep -c '^```' CLAUDE.md             # 12 fence lines = 6 pairs
```

Measured on the shipped file: 344 lines, 17,176 bytes, 0 CR bytes, 12 fence
lines (balanced), 16 headings (one H1, 14 H2, one H3), and every rule in Data
rules (9), Conventions (9) and Naming (7) contains a "because" clause. A scan for the three contradictory
terms named in the issue (the ORM, the alternate embedded driver, the serverless
host) returns no hits; the exact grep is in the PR body.

The example migration (`migrations/0001_create_invoices.sql`) was executed
against SQLite 3.53.4 through `node:sqlite` (Node 24.21.0): the DDL applies, an
insert that omits `id` gets one from the column default, and `NULL` id, a bad
foreign key and a duplicate `(tenant_id, number)` are all rejected.

## Not verified

- **No live Claude Code session.** No `claude` binary and no API key on this
  machine; the paste test is the fresh-reader pass described above.
- **No `pnpm install` / `next build`.** The scaffold used `--skip-install`, so
  better-sqlite3 was never compiled here and the pins come from the npm registry
  metadata and the scaffold's `package.json`, not from an installed lockfile.
- **SQLite verified through `node:sqlite`, not better-sqlite3.** The DDL and
  constraints are proven; driver-specific load behaviour (WAL, native binding)
  is documented from its API, not exercised in this environment.
- **No VPS deployment was performed.**
