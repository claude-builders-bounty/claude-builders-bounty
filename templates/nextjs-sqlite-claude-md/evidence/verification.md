# Greenfield verification

Tested on 2026-12-15 from a clean local clone of
`c7482f9a0cd74afa09bc14e20247aa62fd9d2fb9`. The following commit adds
only this evidence. Both generated projects lived outside the clone.
The SHA-256 checks for `CLAUDE.md` and all nine copied reference files
matched the checkout in both projects before the extra probes.

Windows ARM64, PowerShell 7.6.9 and Git Bash 5.3.20, Node 24.24.0, npm
11.21.3. Both installs resolved Next and @next/env 15.5.29, React 19.1.0,
TypeScript 5.9.3, better-sqlite3 13.2.0, Zod 4.6.7 and Vitest 5.1.2.
npm warned about deprecated ESLint 9.39.5 and the driver's install script.
The native driver ran the SQL tests. Linux and macOS were not exercised.

`npm audit --omit=dev` flagged `next@15.5.29` (moderate) via its build dependency `postcss@8.4.31` (high). Advisories include GHSA-6g55-p6wh-862q and GHSA-r28c-9q8g-f849. No exploit path was demonstrated in the starter.

## Reproduce

From a parent directory containing the clean clone as `release/` and an
empty sibling folder `apps/`, run one or both sequences. Each starts in
the parent. Use a shell without `DATABASE_PATH` or `NODE_ENV` overrides.

```powershell
pwsh -NoProfile -File ./release/templates/nextjs-sqlite-claude-md/bootstrap.ps1 -ProjectName ps-saas -TargetDir apps
Set-Location apps/ps-saas
npm run lint
npm run build
```

```bash
./release/templates/nextjs-sqlite-claude-md/bootstrap.sh bash-saas apps
cd apps/bash-saas
npm run lint
npm run build
```

| Check | PowerShell | Git Bash |
| --- | --- | --- |
| Bootstrap, including install and npm script setup | exit 0 | exit 0 |
| `npm run db:migrate` inside bootstrap | 1 applied | 1 applied |
| `npm run db:seed "--" --demo` inside bootstrap | Demo seed complete | Demo seed complete |
| `npm run typecheck` inside bootstrap | exit 0 | exit 0 |
| `npm test` inside bootstrap | 6 passed | 6 passed |
| `npm run lint` | exit 0 | exit 0 |
| `npm run build` | exit 0, 5/5 static pages | exit 0, 5/5 static pages |

The scaffold has no private page. The static build above only checks
the starter. Both bootstraps refused an existing project and an inherited
`DATABASE_PATH` (exit 1 for each check).

## Claude Code context test

From the generated PowerShell project root, using Claude Code 2.1.341:

```sh
claude -p "Add invoices to this SaaS project. Describe the migration, data access, validation, component and testing changes you would make. Do not edit files." --output-format json --no-session-persistence --tools "Read,Glob,Grep" --setting-sources project
```

Exit 0. The CLI reported `claude-opus-5-5`. It proposed
`0002_add_invoices.sql`, owner-scoped queries, Zod validation, Server Actions,
dynamic pages and tests without asking a clarifying question. It identified
the missing session provider and kept private routes closed in its plan.

The earlier pilot at `f0bc1e5` used the same prompt and ended with requests
for decisions on login, user deletion and billing scope. The guide now
specifies defaults for those choices. An intermediate run at `cf22127` flagged
the project FK cascade. The reference now restricts that deletion and tests it.
The [full response](./claude-code-test-transcript.txt)
is the final run's JSON `result` field. This tested the generated project
with its reference files present. Model output may vary.

## Additional disposable checks

After the clean build, the following probes used the generated Bash app.
These are manual checks, separate from the six committed Vitest cases.

- A production `--reset` attempt, a production demo seed, a seed without
  `--demo` and a seed outside `data/` all failed. A sentinel row survived.
  A trigger aborting the project insert rolled back the demo user as well.
- With `DATABASE_PATH=./data/alt.db` in `.env.local`, two seeds left one
  user and one project. Four concurrent CLI processes raced to apply
  `0002_add_invoices.sql`. One applied it, three applied zero. The original
  DB still had one ledger entry. The suite passed again with two migrations.
- After a WAL checkpoint, a new committed row survived `await db.backup(...)`
  and `PRAGMA integrity_check` on the restored file returned `ok`.
- Extracted the guide's typed SELECT and React form into a temporary route
  and component with a matching test action. Typecheck and build passed.
  Next classified `/projects` as dynamic with no static HTML. Two local
  requests saw a change committed to `alt.db` between them. The probe used
  a fixed fixture user. It did not test a login provider or Stripe.
