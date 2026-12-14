# Verification evidence — bounty #2

Every command below was actually executed on **2026-12-14** on Windows 11
(PowerShell 7.6.9) against a fresh greenfield project, following the exact
steps a user of this template would follow.

## Environment

| Tool | Version |
| --- | --- |
| Node.js | v26.14.0 |
| npm | 11.21.3 |
| Claude Code CLI | 2.1.341 |

## What was verified

A brand-new `create-next-app@15` project ("my-saas") was scaffolded, the
template files were copied in unchanged, and the whole documented workflow
was run end to end.

### 1. Scaffold (greenfield, exactly as `bootstrap.ps1` does)

```
> npx --yes create-next-app@15 my-saas --typescript --tailwind --eslint --app --no-src-dir --import-alias "@/*" --use-npm --yes
Success! Created my-saas
```

Installed versions: `next@15.5.29`, `react@19.1.0`, `typescript@5.9.3`.

### 2. Dependencies

```
> npm install better-sqlite3 zod
> npm install -D vitest @types/better-sqlite3 "@types/node@^22"
```

Result: `better-sqlite3@13.2.0`, `zod@4.6.7`, `vitest@5.1.2`,
`@types/node@22.20.8` installed; `require('better-sqlite3')` loads and
runs (`CREATE TABLE` smoke test passed).

**Finding fixed during verification:** installing `vitest` alone fails with
`ERESOLVE` — Vitest 5 peers on `@types/node >= 22` while `create-next-app`
ships `@types/node@20`. The bootstrap scripts and the reference README now
include the `@types/node@^22` bump; without it, step 2 errors out.

### 3. Template files copied and wired

`CLAUDE.md`, `lib/db/index.ts`, `lib/env.ts`, `lib/queries/projects.ts`,
`scripts/migrate.mjs` (+ `migrate.d.mts`, `seed.mjs`),
`migrations/0001_init.sql`, `tests/migrate.test.ts` copied unchanged;
npm scripts added via `npm pkg set`; `data/` appended to `.gitignore`.

### 4. Documented commands, run for real

| Command | Result |
| --- | --- |
| `npm run db:migrate` | `applied 0001_init.sql` |
| `npm run db:seed` | `seeded demo user + project` |
| `npm run db:migrate` (again) | `already up to date` — idempotent, as documented |
| `npm run db:reset` | DB file removed, migration re-applied from scratch |
| `npm run typecheck` | `tsc --noEmit` passes (0 errors) |
| `npm test` | Vitest: **4/4 tests passed** (729 ms) |
| `npm run build` | `Compiled successfully in 9.3s`, 5/5 static pages, no type errors |

The 4 passing tests are the template's own `tests/migrate.test.ts`:
migrations apply on `:memory:`, runner is idempotent, foreign keys are
enforced, `_migrations` records each applied file.

### 5. Claude Code context test (acceptance criterion #5)

With the project open in Claude Code CLI (`claude -p`, default model), the
prompt:

> "Devo aggiungere una nuova tabella 'invoices' a questo progetto. In base
> alle convenzioni del progetto, descrivi esattamente i passi e i file da
> creare, senza farmi domande di chiarimento."

Outcome: Claude Code produced a complete 8-step plan **without asking a
single clarifying question**, applying the template's rules verbatim —
new additive migration `0002_add_invoices.sql` (never editing `0001`),
money as `INTEGER` cents, ISO-8601 UTC `TEXT` dates, UUID `TEXT` ids,
one query module per table with typed rows, collocated tests using
`applyMigrations` on `:memory:`, server actions with zod-first parsing and
`ActionResult`, route handlers only for external callers, and the
definition-of-done checklist at the end. It even cited the section numbers
(§3, §5, §6, §7, §12) and correctly justified the one templated-SQL case
(whitelisted constant column list) against §5.

Full transcript: [`claude-code-test-transcript.txt`](./claude-code-test-transcript.txt).

## How to reproduce

Run `templates/nextjs-sqlite-claude-md/bootstrap.ps1 -ProjectName my-saas`
(Windows) or `./bootstrap.sh my-saas` (macOS/Linux) from this folder, then:

```bash
cd my-saas
npm run db:migrate && npm run db:seed
npm run typecheck && npm test && npm run build
```

For the Claude Code test:

```bash
cd my-saas
claude -p "Come aggiungo una migration? Rispondi in 3 punti, senza domande di chiarimento."
```
