# Working in this SaaS

Use these defaults for a new project. Start by reading package.json, the lockfile,
the nearest route and the last migration. If something is missing, use the defaults
below and state what you added. Ask before irreversible data changes or actions
that spend money. Ordinary implementation choices are settled here.

## Stack & versions

- Use Next.js 15 App Router, React 19, strict TypeScript 5 and Node 24 LTS.
  Pin resolved versions in package-lock.json so CI uses the same native binaries.
- Use better-sqlite3 12 on one Node host with persistent local storage.
  A single writer suits short SaaS mutations. Edge functions cannot load this
  native module, and ephemeral disks lose data between deployments.
- Use npm, plain CSS modules for component styles and globals.css for tokens.
  This keeps the initial build independent of a UI kit or external fonts.

## Development commands

Run from the repository root. On a blank machine use the following scaffold
in an empty parent directory, then put this file in the generated project root.

    npx create-next-app@15 saas --ts --app --src-dir --use-npm --no-tailwind --eslint --import-alias "@/*" --yes
    cd saas
    npm install next@15 react@19 react-dom@19 better-sqlite3@12 server-only
    npm install -D typescript@5 @types/better-sqlite3 @types/node@24

For an existing checkout use npm ci. Keep the generated dev, build and start
scripts. When adding the first database feature, create the runner and tests
described below before starting the app. Use these commands directly so they
work without extra npm scripts.

    node scripts/migrate.mjs
    npm run dev
    node --test tests/*.test.mjs
    npx tsc --noEmit
    npm run build
    npm start

Run tests, type checking and the production build before handoff. Stop the dev
server before building because both write .next. Report actual failures and
skipped checks. Never run tests against the development or production database.

## Folder structure and names

- src/app/layout.tsx owns the HTML shell. Keep route files thin so URL changes
  do not move business logic. Route groups like (dashboard) share layouts
  without changing URLs. Put HTTP integrations in app/api/.../route.ts.
- src/features/projects/ owns queries.ts, actions.ts, validation.ts and local
  components. Move a UI primitive to src/components/ui/ on its second use
  so feature-specific assumptions stay visible.
- src/server/db.ts owns the connection. src/server/auth.ts resolves verified
  sessions and workspace membership. Mark both with import 'server-only' to
  catch accidental imports into the browser at build time.
- Prefer @/ imports for cross-feature references. Use kebab-case filenames,
  PascalCase components, camelCase functions and plural snake_case tables.
  Map SQL columns to camelCase at query boundaries to keep JSX consistent.
- db/migrations/ holds versioned SQL. scripts/ contains Node utilities.
  tests/ holds integration tests with isolated temporary databases.

## SQL and migrations

1. Read DATABASE_PATH from the process environment with a development fallback
   of data/app.sqlite. Require an absolute path in production to avoid silently
   creating a new database in the wrong directory. Pass this variable explicitly
   to plain Node scripts because they do not load Next's .env.local by default.
   Ignore data/, *.sqlite, *.sqlite-wal and *.sqlite-shm to keep user data out of Git.
2. Reuse one connection per process through globalThis during hot reload. Set
   foreign_keys = ON, busy_timeout = 5000 and journal_mode = WAL on opening.
   This enforces references and lets readers proceed during a short write.
3. Assign the next contiguous four-digit prefix, e.g. 0001_create_projects.sql.
   Keep applied files immutable. The runner records filename and SHA-256 of file
   bytes in schema_migrations. Reject gaps, missing history and checksum drift
   so two environments cannot silently disagree about the schema.
4. Run migrations once per release before starting the server. Inside an
   immediate transaction re-read history, apply pending SQL in order and insert
   its ledger rows. Roll back on error. Keep transaction control out of SQL
   files so a failed statement cannot leave a false success record.
5. Use TEXT primary keys from crypto.randomUUID(), INTEGER UTC epoch seconds
   for created_at and integer minor units plus currency for money. These choices
   avoid coordination between clients, ambiguous dates and floating-point errors.
6. Enforce NOT NULL, foreign keys and workspace-scoped uniqueness in SQLite.
   Index actual access paths, e.g. (workspace_id, created_at, id) for a stable
   paginated feed. Use bound parameters for values and a fixed allowlist for
   sort columns because placeholders cannot represent SQL identifiers.
7. For destructive changes first take a SQLite online backup and test restore.
   Add the new column, backfill in batches, switch readers, then drop obsolete
   fields in a later release. This keeps old application versions usable during
   rollout. Fix deployed migrations with a new forward migration.

## Component patterns and access control

- Default to Server Components. Read through a feature query directly, avoiding
  a second HTTP request to our own API. Await params and searchParams in Next 15.
  Use the Node runtime and dynamic rendering for request-specific SQLite pages
  so builds do not capture private rows.
- Put 'use client' only on interactive leaves such as an edit dialog. Pass small
  serializable view models so private columns never enter the client payload.
- Use a form with a Server Action for first-party mutations. Treat the action as
  a public endpoint. Authenticate on every invocation, verify membership on the
  server, validate types and lengths, then bind the authorized workspace ID.
  If auth is absent, fail closed. A hidden input cannot prove membership.
- Example rename: trim the name to 1–80 characters and run the statement below.
  Match both IDs in one write to prevent cross-workspace edits. Return the same
  unavailable result for a missing or foreign row to avoid revealing ownership.

      UPDATE projects SET name = ? WHERE id = ? AND workspace_id = ?

- Bind name, project ID and verified workspace ID in that order. Check changes
  equals one. After commit call revalidatePath('/projects') to refresh the list.
  Redirect outside try/catch because Next implements redirects by throwing.
- Keep transactions synchronous. Await network calls outside them to avoid
  holding the single writer lock. For external notifications insert an outbox
  row in the same transaction and retry delivery with a unique event ID.
- Return field errors for expected invalid input. Use error.tsx for unexpected
  failures and log only a request ID and safe error code so secrets stay private.

## What we avoid and how to verify

- No shared cache for tenant data. Test with two workspaces and prove that a
  foreign ID neither returns a row nor changes one. Test rejected anonymous
  requests and a successful authorized mutation through the actual boundary.
- No schema creation in page renders. Test a fresh migration, a second no-op
  run, a bad migration that rolls back, and an edited migration that fails.
- No live keys, real customer fixtures or production network calls in tests.
  Seed disposable rows so tests are repeatable and safe to run offline.
- No unrelated refactors in a feature patch. End with files changed, commands
  run, results and any deployment step so reviewers can reproduce the work.
