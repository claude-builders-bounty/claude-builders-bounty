# Workspace SaaS

Use these defaults for new features. Inspect package.json, the lockfile and the current route tree first so a small change stays small. If the scaffold uses app/ at the root, omit src/ throughout to keep one router.

## Stack and commands

Target Node 24, Next.js 15 App Router, React 19, strict TypeScript 5 and better-sqlite3 12. Use npm and commit package-lock.json so CI resolves the same native module.

From a fresh Next 15 TypeScript app, install once per project:

```sh
npm install better-sqlite3@12 server-only zod@4
npm install -D @types/better-sqlite3
```

Use npm ci on subsequent checkouts. Run npm run dev for local work. Before handoff run npx tsc --noEmit and npm run build to catch both type errors and route export errors. Smoke test the production build with npm start.

## Folder structure and naming

- src/app/(dashboard)/projects/page.tsx owns /projects. Keep actions.ts and _components/project-form.tsx beside it so private UI stays out of the route map.
- src/components/ holds UI shared by two routes. Promote on second use to avoid speculative abstractions.
- src/lib/auth.ts verifies sessions and membership. src/lib/db.ts owns the connection. src/lib/projects.ts owns project SQL so every caller shares the same tenant checks.
- Use kebab-case files, PascalCase components and verb-first camelCase functions like renameProject for predictable search. Preserve framework filenames such as error.tsx.
- Keep numbered SQL in db/migrations/ and generated data in gitignored .data/ so a fresh checkout contains schema history without customer records.

## SQL and migrations

Run on one Node host with a persistent local volume. Edge lacks native bindings and ephemeral disks lose writes. Open .data/app.sqlite lazily in development. Require an absolute DATABASE_PATH in production so a missing mount cannot silently redirect writes to the working directory. Use the same path in the migration process.

Reuse a connection per process via globalThis during hot reload to limit handles. Enable foreign_keys = ON and busy_timeout = 5000 on each connection for integrity and brief lock contention. Set journal_mode = WAL during setup so readers can continue during writes.

On the first schema change create scripts/migrate.mjs using Node fs and better-sqlite3. Run node scripts/migrate.mjs before dev and once per release before serving traffic. Never migrate during rendering because requests can race.

1. Create the local data directory and a schema_migrations table with filename TEXT PRIMARY KEY and sha256 TEXT NOT NULL. Sort files like 0001_create_projects.sql lexically so execution order is stable.
2. In a synchronous db.transaction(...).immediate() per file, read its ledger entry under the write lock. Skip matching hashes and abort on drift. For a new file execute the SQL and record its hash together so a failure rolls back both. Keep transaction statements out of migration files because the runner owns atomicity.
3. Add a new file for corrections so existing databases converge with fresh ones. For required columns, add nullable, backfill, then enforce in a later release so old writers still work. Take a verified SQLite backup before a rebuild because copying a live database file can omit WAL changes.

Use plural snake_case tables and snake_case columns to keep joins readable. Store UTC Unix seconds as INTEGER for sortable timestamps. Example first migration:

```sql
CREATE TABLE workspaces (id TEXT PRIMARY KEY NOT NULL);
CREATE TABLE projects (
  id TEXT PRIMARY KEY NOT NULL,
  workspace_id TEXT NOT NULL REFERENCES workspaces(id),
  name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 80),
  created_at INTEGER NOT NULL DEFAULT (unixepoch()),
  UNIQUE (workspace_id, name)
);
CREATE INDEX projects_recent ON projects(workspace_id, created_at DESC, id DESC);
```

List by workspace with ORDER BY created_at DESC, id DESC LIMIT 50 to match the index and break ties. Bind values and allowlist sort keys because placeholders cannot bind identifiers.

## Component patterns

Read in async Server Components directly through server-only data modules to avoid an internal HTTP round trip. Import 'server-only' in db.ts and auth.ts to catch accidental client imports. Await params, searchParams and cookies() before use for Next 15 compatibility. Use 'use client' only on interactive leaves so static lists ship no extra component JavaScript.

For a rename, submit a form to an async Server Action in a 'use server' file. Validate the ID and trimmed 1–80 character name with Zod. Verify the session and current workspace editor role on every call because actions are independently callable. If authentication is absent, deny access until wired. Never trust a hidden workspace field.

```sql
UPDATE projects SET name = ? WHERE workspace_id = ? AND id = ?;
```

Bind name, verified workspace ID and project ID in that order. Treat zero changes as unavailable so foreign IDs disclose nothing. Map duplicate names to a field error. After commit call revalidatePath('/projects') so the list refreshes.

## What we avoid and why

- No shared cache for session-specific reads because responses could cross tenants.
- No await or external calls inside write transactions because synchronous transactions finish when the callback returns.
- No SELECT * passed to client props because a future private column could leak.

For database changes run migrations twice on a temporary file and upgrade a populated fixture to catch replay and data loss. Test a valid rename, a duplicate, and a forged ID from another workspace. Assert the foreign row stays unchanged because a UI error alone proves nothing.
