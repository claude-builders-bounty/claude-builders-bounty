# CLAUDE.md — Next.js 15 App Router + SQLite SaaS

## Stack & Versions

- **Next.js** 15 (App Router, no Pages Router)
- **React** 19 (Server Components by default)
- **TypeScript** 5.4+ (strict mode)
- **SQLite** via `better-sqlite3` (sync, no ORM)
- **Tailwind CSS** 4
- **Node.js** 22 LTS
- **Package manager:** pnpm

Do not suggest Prisma, Drizzle, or any ORM. This project uses raw SQL with `better-sqlite3`. Do not suggest serverless deployment. SQLite requires a persistent filesystem.

## Folder Structure

```
src/
├── app/                    # Next.js App Router
│   ├── (auth)/             # Auth route group (no layout prefix)
│   │   ├── login/page.tsx
│   │   └── register/page.tsx
│   ├── (dashboard)/        # Dashboard route group
│   │   ├── layout.tsx      # Dashboard shell (sidebar, nav)
│   │   ├── page.tsx        # Home
│   │   └── settings/page.tsx
│   ├── api/                # Route handlers (REST endpoints)
│   │   └── [resource]/route.ts
│   ├── layout.tsx          # Root layout (html, body, providers)
│   └── globals.css
├── components/
│   ├── ui/                 # Primitive components (Button, Input, Card)
│   └── [feature]/          # Feature-specific components
├── lib/
│   ├── db.ts               # Database connection singleton
│   ├── db/
│   │   ├── schema.sql      # Single source of truth for schema
│   │   └── migrations/     # Numbered migration files
│   ├── auth.ts             # Session/JWT logic
│   └── utils.ts            # Shared utilities
├── types/
│   └── index.ts            # Shared TypeScript types
└── middleware.ts           # Auth middleware (runs on Edge)
```

Rules:
- One file per component. File name matches component name in PascalCase.
- Route handlers go in `app/api/`, not in `pages/api/`.
- Database code lives in `lib/db/`. Never import `better-sqlite3` outside `lib/`.
- Shared types go in `types/index.ts`. Do not create per-file type files unless the type is internal to one module.

## Dev Commands

```bash
pnpm dev          # Start dev server (Turbopack)
pnpm build        # Production build
pnpm start        # Start production server
pnpm lint         # ESLint
pnpm typecheck    # tsc --noEmit
pnpm test         # Vitest
pnpm db:migrate   # Run pending migrations
pnpm db:seed      # Seed development data
```

## SQL / Migration Conventions

### Schema rules

- `schema.sql` is the single source of truth. It contains the full CREATE TABLE statements.
- Every table has: `id INTEGER PRIMARY KEY AUTOINCREMENT`, `created_at TEXT NOT NULL DEFAULT (datetime('now'))`, `updated_at TEXT NOT NULL DEFAULT (datetime('now'))`.
- Use `TEXT` for all timestamps. Store in ISO 8601 format (`2026-01-15T10:30:00Z`).
- Use `INTEGER` for booleans (0/1). SQLite has no native boolean.
- Foreign keys: `REFERENCES table(id) ON DELETE CASCADE`. Always enable `PRAGMA foreign_keys = ON`.
- Add indexes for every column used in WHERE clauses or JOINs.

### Migration rules

- Migrations are numbered: `001_initial.sql`, `002_add_users.sql`, etc.
- Each migration file contains both `-- UP` and `-- DOWN` sections.
- Migrations are idempotent: use `CREATE TABLE IF NOT EXISTS`, `ALTER TABLE ... ADD COLUMN` only if column doesn't exist.
- Never modify a migration after it has been applied. Create a new one.
- Run migrations at app startup via `lib/db.ts` init function.

### Query patterns

```typescript
// lib/db.ts
import Database from 'better-sqlite3';
import path from 'path';

const dbPath = path.join(process.cwd(), 'data', 'app.db');
const db = new Database(dbPath);
db.pragma('journal_mode = WAL');
db.pragma('foreign_keys = ON');

export function getDb() {
  return db;
}

export function initDb() {
  const schema = fs.readFileSync(path.join(process.cwd(), 'lib/db/schema.sql'), 'utf-8');
  db.exec(schema);
  // Run pending migrations
  runMigrations(db);
}
```

```typescript
// Query pattern — always use prepared statements
const stmt = db.prepare('SELECT * FROM users WHERE email = ?');
const user = stmt.get(email) as User | undefined;

// Insert pattern
const stmt = db.prepare('INSERT INTO users (email, name) VALUES (?, ?)');
const info = stmt.run(email, name);
const newId = info.lastInsertRowid;

// Transaction pattern
const insertUser = db.transaction((email: string, name: string) => {
  const stmt = db.prepare('INSERT INTO users (email, name) VALUES (?, ?)');
  return stmt.run(email, name);
});
```

Rules:
- Always use prepared statements. Never concatenate user input into SQL.
- Use `db.transaction()` for multi-statement operations.
- Cast query results with `as Type`. better-sqlite3 returns `unknown`.
- Use `stmt.get()` for single rows, `stmt.all()` for multiple rows.
- Wrap database calls in try/catch in route handlers. Return 500 on failure.

## Component Patterns

### Server vs Client

- Default to Server Components. Add `'use client'` only when you need: event handlers, useState, useEffect, browser APIs.
- Keep client components small and leaf-level. Push data fetching up to Server Components.
- Never pass functions as props from Server to Client components.

### Data fetching

```typescript
// Server Component — fetch directly
export default async function UsersPage() {
  const users = getUsers(); // sync DB call in Server Component
  return <UserList users={users} />;
}

// Client Component — use SWR or fetch in useEffect
'use client';
export function UserList({ users }: { users: User[] }) {
  // render users
}
```

### Form handling

- Use Server Actions for mutations. Do not use API routes for form submissions.
- Validate input with Zod on both client and server.
- Show loading state with `useFormStatus` from `react-dom`.

```typescript
// app/actions.ts
'use server';
import { z } from 'zod';
import { getDb } from '@/lib/db';

const schema = z.object({
  email: z.string().email(),
  name: z.string().min(1).max(100),
});

export async function createUser(formData: FormData) {
  const parsed = schema.safeParse(Object.fromEntries(formData));
  if (!parsed.success) return { error: parsed.error.flatten() };
  const db = getDb();
  db.prepare('INSERT INTO users (email, name) VALUES (?, ?)').run(
    parsed.data.email,
    parsed.data.name
  );
  revalidatePath('/users');
}
```

### Error handling

- Use `error.tsx` boundary files in route segments.
- Return `{ error: string }` from Server Actions, not thrown exceptions.
- Log errors server-side with `console.error`. Do not expose stack traces to clients.

## What We Don't Do (and Why)

- **No ORM.** better-sqlite3 is fast and synchronous. ORMs add abstraction overhead and hide SQL. We write SQL directly so we control exactly what runs.
- **No Pages Router.** App Router is the standard. Pages Router is legacy and will not receive new features.
- **No serverless deployment.** SQLite needs a persistent filesystem. Use a VPS, Docker container, or Fly.io with a volume.
- **No client-side data fetching for initial load.** Server Components fetch data at request time. This eliminates loading spinners and reduces client bundle size.
- **No global state management.** Use React Server Components and URL search params. Redux/Zustand add complexity without benefit for most SaaS apps.
- **No CSS-in-JS.** Tailwind CSS 4 with zero runtime. CSS-in-JS adds bundle size and hydration overhead.
- **No `any` type.** TypeScript strict mode. Use `unknown` and narrow with type guards.
- **No `useEffect` for data fetching.** Use Server Components or SWR. useEffect for fetching causes waterfalls and race conditions.
- **No raw `fetch` in components.** Wrap in typed functions in `lib/`. This centralizes error handling and base URL configuration.
- **No `console.log` in production.** Use `console.error` for errors only. Remove debug logs before committing.
- **No default exports for utilities.** Use named exports. Default exports make refactoring harder and break tree-shaking.
- **No barrel files (index.ts re-exports).** Import directly from the source file. Barrel files defeat tree-shaking and create circular dependency risks.

## Auth Pattern

- Session-based auth with HTTP-only cookies. No JWT in localStorage.
- Middleware (`middleware.ts`) checks session cookie and redirects unauthenticated users.
- Password hashing: `bcrypt` with cost factor 12.
- Rate limit login attempts: 5 per 15 minutes per IP.

## Environment Variables

```
DATABASE_PATH=./data/app.db
SESSION_SECRET=<32+ char random string>
NODE_ENV=development
```

Store in `.env.local` (gitignored). Never commit secrets. Validate required env vars at startup in `lib/env.ts`.

## Testing

- Vitest for unit and integration tests.
- Test files: `*.test.ts` or `*.test.tsx` next to source files.
- Database tests use an in-memory SQLite instance (`:memory:`).
- E2E tests: Playwright, in `e2e/` directory.

## Git Conventions

- Branch names: `feat/`, `fix/`, `chore/` prefixes.
- Commit messages: conventional commits (`feat:`, `fix:`, `chore:`).
- PRs must pass typecheck and tests before merge.
- Squash merge to main.
