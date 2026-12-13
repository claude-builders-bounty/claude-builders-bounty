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

## 5. Re-verification for the §1 install traps (2026-12-14)

Added together with the two notes now in §1 of `CLAUDE.md`: the TypeScript 7
trap and the `types`-array trap. Same harness, run from
`templates/nextjs-sqlite-saas/skeleton`.

Machine for this section: Windows 11, Node v22.24.0 (**the CI target** named in
§1) and Node v26.13.1 for parity with §1–§4, npm 11.20.0, `typescript` 5.9.3,
`tsx` 4.23.16. `better-sqlite3` 13.2.0 had no prebuilt binary for either ABI on
this box and was compiled from source (Python 3.12 + VS 2022 Build Tools);
`npm install` succeeds, it is just not the "prebuilt for both" path §6 above
assumed.

### 5.1 Trap 1 — `npm i -D typescript` is no longer 5.9

`latest` on the registry is now 7.x, so the versionless install picks the native
compiler:

```console
$ npm view typescript version
7.0.2

$ npm i -D typescript          # in a package that has no typescript dependency
+ typescript 7.0.2
$ node -e "console.log(require('./node_modules/typescript/package.json').version)"
7.0.2
```

Inside *this* skeleton the same command stays on 5.9 — `"typescript": "^5.9.2"`
is already satisfied, so npm only moves the patch (`^5.9.3`). The trap bites when
an app is scaffolded from §1 rather than checked out from `skeleton/`, which is
the situation the document exists for.

What 7.x does to Next 15:

```console
$ npm run typecheck
app/layout.tsx(2,8): error TS2882: Cannot find module or type declarations for side-effect import of './globals.css'.
exit=1

$ npm run build
⨯ Failed to load next.config.ts, see more info here https://nextjs.org/docs/messages/next-config-error

> Build error occurred
[TypeError: Cannot read properties of undefined (reading 'fileExists')]
exit=1
```

The cause is one line of API surface:

```console
$ node -e "const ts=require('typescript'); console.log(ts.version, typeof ts.sys, typeof ts.createProgram)"
7.0.2 undefined undefined
```

against `5.9.3 object function`. Next 15 loads `next.config.ts` through
`ts.sys` / `ts.createProgram`; the 7.x package does not carry the JavaScript
compiler API any more, so the build dies before it reads an app file. Installing
`typescript@5.9.3` restores `exit=0` for both `typecheck` and `build` (§5.4).

### 5.2 Trap 2 — a hardcoded `types` array drops the JSX intrinsics

Mechanism, with a single file in the program and `--types node`:

```console
$ node node_modules/typescript/bin/tsc --noEmit --jsx preserve --strict --types node probe-bare.tsx
probe-bare.tsx(2,10): error TS7026: JSX element implicitly has type 'any' because no interface 'JSX.IntrinsicElements' exists.
probe-bare.tsx(2,17): error TS7026: JSX element implicitly has type 'any' because no interface 'JSX.IntrinsicElements' exists.
```

Honest limit of that reproduction: adding `"types": ["node"]` (or `"types": []`)
to *this* skeleton's tsconfig still passes `npm run typecheck`, because every
`.tsx` here imports from `next`/`react`, which pulls `@types/react` into the
program — and its global `JSX` namespace then applies to every file. The array is
latent in this repo rather than fatal; one component whose JSX imports nothing
from React, or a fresh app built from §1, is where it becomes one TS7026 per
element. Hence the §1 wording: leave `types` out, and if a tool forces the key to
exist, name `node`, `react` and `react-dom`.

### 5.3 `npm test` did not run on the CI runtime

Found while re-running the harness: `node --import tsx --test test/` only works
where the test runner resolves the directory itself. On Node 22.24.0 the
positional directory reaches tsx's ESM resolver instead:

```console
$ node -v
v22.24.0
$ npm test
> node --import tsx --test test/

TAP version 13
# Error [ERR_UNSUPPORTED_DIR_IMPORT]: Directory import '…\skeleton\test' is not supported resolving ES modules imported from …\skeleton\

# tests 1
# pass 0
# fail 1
exit=1
```

`--test --import tsx test/` fails the same way, so it is the directory argument,
not the flag order. The script is now
`node --import tsx --test "test/**/*.test.ts"`, which the runner expands on both
runtimes:

```console
$ node -v                                  # v22.24.0 — the CI target
v22.24.0
$ npm test
ok 1 - applies every migration exactly once
ok 2 - rejects a migration edited after it was applied
ok 3 - creates and reads a project by public id
ok 4 - sorts by updated_at descending
ok 5 - soft-deleted rows leave the list but stay in the table
ok 6 - counts by status ignore deleted rows
ok 7 - duplicate slugs are rejected by the unique index
1..7
# tests 7
# pass 7
# fail 0
exit=0

$ node -v                                  # v26.13.1 — the runtime of §1–§4
v26.13.1
$ npm test
✔ applies every migration exactly once (7.9ms)
✔ rejects a migration edited after it was applied (5.4ms)
✔ creates and reads a project by public id (0.9ms)
✔ sorts by updated_at descending (0.5ms)
✔ soft-deleted rows leave the list but stay in the table (0.6ms)
✔ counts by status ignore deleted rows (0.2ms)
✔ duplicate slugs are rejected by the unique index (0.5ms)
ℹ tests 7
ℹ pass 7
ℹ fail 0
exit=0
```

### 5.4 The harness after both changes (Node 22.24.0)

```console
$ npm run typecheck
> tsc --noEmit
exit=0

$ npm run test
# tests 7 / # pass 7 / # fail 0
exit=0

$ npm run verify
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

$ npm run context:audit        # re-checks CLAUDE.md against the repo after the §1 edit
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
   ▲ Next.js 15.5.29
 ✓ Compiled successfully in 5.1s
 ✓ Generating static pages (4/4)

Route (app)                                 Size  First Load JS
┌ ○ /                                    3.46 kB         106 kB
├ ○ /_not-found                            994 B         104 kB
├ ƒ /api/health                            127 B         103 kB
└ ƒ /projects                              772 B         104 kB
exit=0
```

The two dynamic routes are still `ƒ` — C6 still holds after the edit.

