# Verification log

Everything below was run on a Windows 11 machine, Node v26.13.1, npm 11.20.0,
from `templates/nextjs-sqlite-saas/skeleton`, with no network access required
by any command (the only online step was the initial `npm install`).
CI target is Node 22 LTS; `better-sqlite3` 13 ships prebuilt binaries for both.

## 1. Full command transcript

```console
$ node --version
v26.13.1
$ npm --version
11.20.0
$ npm run typecheck

> nextjs-sqlite-saas@0.1.0 typecheck
> tsc --noEmit

exit=0
$ npm test

> nextjs-sqlite-saas@0.1.0 test
> node --import tsx --test test/

✔ applies every migration exactly once (8.941ms)
✔ rejects a migration edited after it was applied (7.4346ms)
✔ creates and reads a project by public id (0.9691ms)
✔ sorts by updated_at descending (0.5487ms)
✔ soft-deleted rows leave the list but stay in the table (0.6129ms)
✔ counts by status ignore deleted rows (0.5048ms)
✔ duplicate slugs are rejected by the unique index (0.5426ms)
ℹ tests 7
ℹ suites 0
ℹ pass 7
ℹ fail 0
ℹ cancelled 0
ℹ skipped 0
ℹ todo 0
ℹ duration_ms 465.8996
exit=0
$ npm run verify

> nextjs-sqlite-saas@0.1.0 verify
> tsx test/verify.ts

ok 1 - migrations apply to a fresh database
ok 2 - re-running migrations is a no-op
ok 3 - connection pragmas are set (R5/R6)
ok 4 - an edited applied migration is rejected with both checksums (R3)
ok 5 - user + project round-trip through db/queries
ok 6 - uuidv7 is time-ordered and version 7
ok 7 - foreign keys are enforced
ok 8 - CHECK constraints reject bad enum values (R9)
ok 9 - UNIQUE(user_id, slug) blocks duplicate slugs
ok 10 - soft delete hides the row from lists (R15)
ok 11 - LIMIT is honoured and status counts agree
ok 12 - epoch-ms dates round-trip through lib/dates

12 passed, 0 failed
exit=0
$ npm run context:audit

> nextjs-sqlite-saas@0.1.0 context:audit
> node test/context-audit.mjs

ok 1 - CLAUDE.md declares every required section
ok 2 - every top-level path in the folder tree exists
ok 3 - every directory on disk is documented in the folder tree
ok 4 - every documented dev command exists in package.json
ok 5 - every package.json script is documented in section 4
ok 6 - pinned versions in section 1 match package.json
ok 7 - every migration file follows NNNN_snake_case.sql
ok 8 - no migration opens its own transaction (R4)
ok 9 - components never import the db or read process.env (C7)
ok 10 - raw SQL is confined to db/queries (R13)
ok 11 - every page that reads SQLite is force-dynamic (C6)

11 passed, 0 failed
exit=0
$ npm run build

> nextjs-sqlite-saas@0.1.0 build
> next build

   ▲ Next.js 15.5.29
   - Environments: .env.local

   Creating an optimized production build ...
 ✓ Compiled successfully in 1520ms
   Linting and checking validity of types ...
   Collecting page data ...
   Generating static pages (0/4) ...
   Generating static pages (1/4) 
   Generating static pages (2/4) 
   Generating static pages (3/4) 
 ✓ Generating static pages (4/4)
   Finalizing page optimization ...
   Collecting build traces ...

Route (app)                                 Size  First Load JS
┌ ○ /                                    3.46 kB         106 kB
├ ○ /_not-found                            994 B         104 kB
├ ƒ /api/health                            127 B         103 kB
└ ƒ /projects                              773 B         104 kB
+ First Load JS shared by all             103 kB
  ├ chunks/255-73938ce8a8eac1ad.js       46.6 kB
  ├ chunks/4bd1b696-c023c6e3521b1417.js  54.2 kB
  └ other shared chunks (total)          1.97 kB


○  (Static)   prerendered as static content
ƒ  (Dynamic)  server-rendered on demand

exit=0
```

`/projects` and `/api/health` are `ƒ (Dynamic)`, exactly as CLAUDE.md C6 requires:
a page that reads SQLite must never be prerendered at build time.

## 2. Runtime smoke test (`npm run start`)

```console
$ curl -s http://127.0.0.1:3112/api/health
{"status":"ok","database":true}

$ curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:3112/projects
200

# body (React server payload excerpt): the three seeded rows render with
# epoch-ms timestamps formatted by lib/dates.ts
"children":"Onboarding emails" ... "/onboarding-emails"," · updated ","Dec 13, 2026"
"children":"Billing migration"  ... "/billing-migration"," · updated ","Dec 13, 2026"
"children":"Website redesign"   ... "/website-redesign"," · updated ","Dec 13, 2026",["$","span",null,{"children":[" · due ","Dec 20, 2026"]}]
```

Note: `next start` runs with `NODE_ENV=production`, so a missing
`DATABASE_PATH` fails the boot with "DATABASE_PATH is required when
NODE_ENV=production" (CLAUDE.md §7). With `.env.local` copied from
`.env.example`, both routes answer 200.

## 3. `npm run context:audit` — the doc is checked against the repo

It parses `CLAUDE.md` and fails on: a folder-tree path that does not exist, a
documented `npm run` script missing from `package.json` (or the reverse), a
section-1 version that disagrees with `package.json`, a migration that opens its
own transaction, a component that imports the database, a page that reads SQLite
without `force-dynamic`. 11 checks, all green above.

## 4. Context-sufficiency test (acceptance criterion)

The criterion is "confirm Claude Code understands the context without asking
clarifying questions". Two cold-start runs on the same task, with a fresh agent
that read only `CLAUDE.md` + the skeleton:

> Task: "Add a priority field (low/normal/high) to projects, persisted,
> sortable in the projects list."

**Round 1 — the first version of the document.** 5 clarifying questions, all of
them things the document should have decided:

1. no write path for a later edit — create-form only, new action, or both?
2. what "sortable" means — a URL-driven control, or a fixed `ORDER BY`?
3. existing rows — silent `DEFAULT`, or a separate reviewed data migration?
4. **enum representation** — TEXT + CHECK (needs a `CASE` to sort) or INTEGER
   0/1/2? *"CLAUDE.md has no enum-representation rule."*
5. tie-break when priorities are equal — `updated_at DESC` or `id`?

**Document changes** (this is what round 1 bought):

- **R19** — enumerable columns are `TEXT` + `CHECK (col IN (...))`, lowercase
  snake_case, sorted by an explicit `CASE` ordinal, never by raw text.
- **R20** — every list query has a deterministic tiebreak
  (`ORDER BY <key> DESC, id DESC`), because `updated_at` ties are normal.
- **R21** — sort/filter options are a closed whitelist resolved in
  `db/queries`, parsed with `z.enum`, never interpolated into SQL.
- **C11** — when a product decision is genuinely open, ship the smallest
  reversible option and write the assumption in the PR body instead of blocking.
- the naming table gained an "Enum values" row.

**Round 2 — same task, same cold start: `QUESTIONS: NONE`.** The agent produced
10 explicit assumptions and a 6-step plan, every step citing the rule id that
forces it (R1/R2/R3/R4 for the new migration, R19 for the enum shape, R20 for
the tiebreak, R21 for the sort parameter, C4/C5 for the action, C6 for
`force-dynamic`, R15 for soft-delete filtering). Assumptions it shipped instead
of asking: default ordering stays `updated_at DESC`, `?sort=priority` is
opt-in, an invalid `sort` falls back instead of 400, existing rows take the
column default, no new index for a 50-row list, and a later "edit priority"
action is a separate PR declared in the PR body.

That is the difference a context file makes: 5 blocking questions → 0.
