# CLAUDE.md — Next.js 15 App Router + SQLite SaaS

> Opinionated, production-ready context file for Claude Code.
> Designed for greenfield projects using **Next.js 15 (App Router)** + **SQLite (better-sqlite3 or Turso/libsql)**.

## Stack & Versions

```
Next.js:     15.x (App Router only — no Pages Router)
React:       19.x
TypeScript:  5.x+ (strict mode enabled)
Database:    better-sqlite3 (local/dev) / Turso (production) / libsql (universal)
ORM:         Drizzle ORM 0.36+ (or raw SQL via `better-sqlite3` for simple cases)
Auth:        NextAuth.js v5 or Auth.js (or custom JWT)
Deploy:      Vercel (preferred) or Docker + Fly.io
Package mgr: pnpm (required — faster, stricter)
Runtime:     Node.js 22 LTS (Edge Runtime where noted)
```

## Project Structure

```
src/
├── app/                    # Next.js App Router (ALL routes here)
│   ├── (auth)/             # Route group: auth pages (login, register)
│   ├── (dashboard)/        # Route group: authenticated pages
│   │   ├── layout.tsx      # Dashboard shell (sidebar, header, auth check)
│   │   ├── page.tsx        # Dashboard home
│   │   └── settings/
│   │       └── page.tsx
│   ├── api/                # API Routes
│   │   └── [...path]/
│   │       └── route.ts
│   ├── layout.tsx          # Root layout (fonts, providers, global styles)
│   ├── globals.css         # Global styles (Tailwind directives only)
│   └── page.tsx            # Landing/public page
├── components/             # UI components
│   ├── ui/                 # Base/primitive components (Button, Input, Modal)
│   ├── features/           # Feature-specific components
│   └── layouts/            # Layout components (Sidebar, Header)
├── lib/                    # Pure logic (no framework deps)
│   ├── db.ts               # Database client singleton
│   ├── db.schema.ts        # Drizzle schema definitions (if using Drizzle)
│   ├── auth.ts             # Auth configuration
│   ├── utils.ts            # Shared utilities (cn(), formatCurrency(), etc.)
│   └── constants.ts        # App-wide constants
├── hooks/                  # Custom React hooks
│   ├── use-auth.ts
│   ├── use-debounce.ts
│   └── use-media-query.ts
├── actions/                # Server Actions (the primary mutation API)
│   ├── user.actions.ts
│   └── billing.actions.ts
├── middleware.ts            # Next.js middleware (auth redirect, rate limiting)
└── types/                  # TypeScript type definitions
    ├── database.ts         # DB row types (inferred from schema)
    └── api.ts              # Request/response types

data/
├── schema.sql              # Source of truth for DB schema (migrate from this)
├── migrations/             # Ordered migration files
│   ├── 001_initial.sql
│   └── 002_add_indexes.sql
└── seed.sql                # Development seed data

drizzle/                    # Drizzle config (if using Drizzle)
├── config.ts
└── meta/

tests/
├── e2e/                    # Playwright end-to-end
├── integration/            # API route tests
└── unit/                   # Pure function tests
```

## Rules (Non-Negotiable)

### 1. Server Components by Default

```tsx
// ✅ DO: Default to Server Components
export default function Page() {
  const data = await db.select().from(users); // Direct DB access
  return <UserList users={data} />;
}

// ❌ DON'T: Wrap everything in "use client" unnecessarily
'use client'; // Only when you NEED interactivity
```

**When to add `'use client'`:**
- `onClick`, `onChange`, or any event handler
- `useState`, `useEffect`, `useRef`
- Browser APIs (`localStorage`, `window`, `navigator`)
- Libraries that require DOM (`framer-motion`, `react-hook-form`)

### 2. Data Fetching — Server Components or Server Actions, NEVER `useEffect` + `fetch`

```tsx
// ✅ DO: Fetch in Server Component
async function DashboardPage() {
  const user = await getCurrentUser();
  return <Dashboard user={user} />;
}

// ✅ DO: Mutations via Server Actions
const createUser = async (formData: FormData) => {
  'use server';
  const name = formData.get('name') as string;
  await db.insert(users).values({ name });
  redirect('/dashboard');
};

// ❌ DON'T: fetch in useEffect
// This causes waterfalls, loading states, and SEO problems
```

### 3. Database Rules

```typescript
// ✅ DO: Use parameterized queries ALWAYS
db.prepare('SELECT * FROM users WHERE id = ?').get(userId);

// ❌ NEVER: String interpolation (SQL injection)
db.prepare(`SELECT * FROM users WHERE id = ${userId}`).get(); // BANNED
```

**Migration discipline:**
- `data/schema.sql` is the **source of truth**
- Every schema change starts with editing `schema.sql`
- Then generate a numbered migration: `data/migrations/NNN_description.sql`
- Migrations must be **backward-compatible** (add columns, don't drop)
- Run migrations on app startup in development; use a CLI in production
- Never edit `schema.sql` without creating a matching migration

**Connection management:**
```typescript
// lib/db.ts — Singleton pattern (one connection per process)
import Database from 'better-sqlite3';
import { drizzle } from 'drizzle-orm/better-sqlite3';

const sqlite = new Database('data/app.db');
sqlite.pragma('journal_mode = WAL');       // Enable WAL for concurrent reads
sqlite.pragma('foreign_keys = ON');          // Enforce referential integrity
export const db = drizzle(sqlite);
```

### 4. Error Handling

```tsx
// ✅ DO: Use Next.js error boundaries
// app/error.tsx (catches runtime errors)
'use client';
export default function Error({ error, reset }) {
  return (
    <div>
      <h2>Something went wrong!</h2>
      <button onClick={reset}>Try again</button>
    </div>
  );
}

// app/not-found.tsx (catches not-found)
export default function NotFound() {
  return <div>Page not found</div>;
}

// API Routes: return proper HTTP status codes
export async function GET() {
  try {
    const data = await getData();
    return Response.json(data);
  } catch (error) {
    console.error('API error:', error);
    return Response.json({ error: 'Internal server error' }, { status: 500 });
  }
}
```

### 5. Authentication

```typescript
// middleware.ts — Protect routes
import { getToken } from 'next-auth/jwt';
import { NextResponse } from 'next/server';

export async function middleware(req: Request) {
  const token = await.getToken({ req });
  if (!token && req.nextUrl.pathname.startsWith('/dashboard')) {
    return NextResponse.redirect(new URL('/login', req.url));
  }
  return NextResponse.next();
}

export const config = {
  matcher: ['/dashboard/:path*', '/settings/:path*', '/api/protected/:path*'],
};
```

### 6. Environment Variables

```bash
# .env.local (never committed)
DATABASE_URL="data/app.db"
NEXTAUTH_SECRET="generate-with: openssl rand -base64 32"
NEXTAUTH_URL="http://localhost:3000"

# .env.example (committed — template only)
DATABASE_URL=
NEXTAUTH_SECRET=
NEXTAUTH_URL=
```

**Access env vars in Server Components:**
```tsx
export default function Page() {
  // ✅ Works in Server Components
  return <div>Running in {process.env.NODE_ENV}</div>;
}
```

**Access env vars in Client Components:**
```tsx
// ❌ process.env is empty in Client Components!
// Instead, pass from parent or use NEXT_PUBLIC_ prefix
```

## Patterns to Follow

### Pattern 1: Loading States with `Suspense`

```tsx
// app/dashboard/page.tsx
import { Suspense } from 'react';
import { DashboardContent } from './DashboardContent';
import { DashboardSkeleton } from './DashboardSkeleton';

export default function DashboardPage() {
  return (
    <Suspense fallback={<DashboardSkeleton />}>
      <DashboardContent />
    </Suspense>
  );
}
```

### Pattern 2: Form Handling with Server Actions

```tsx
// app/actions/project.actions.ts
'use server';
import { revalidatePath } from 'next/cache';
import { redirect } from 'next/navigation';
import { z } from 'zod';

const createProjectSchema = z.object({
  name: z.string().min(2).max(100),
  description: z.string().max(500).optional(),
});

export async function createProject(formData: FormData) {
  const validated = createProjectSchema.safeParse(Object.fromEntries(formData));
  if (!validated.success) {
    return { error: validated.error.flatten().fieldErrors };
  }

  const project = await db.insert(projects).values(validated.data).returning();
  revalidatePath('/dashboard');
  redirect(`/projects/${project.id}`);
}
```

### Pattern 3: Pagination

```typescript
// lib/utils.ts
export function getPagination(params: URLSearchParams) {
  const page = Math.max(1, parseInt(params.get('page') || '1'));
  const limit = Math.min(100, parseInt(params.get('limit') || '20'));
  const offset = (page - 1) * limit;
  return { page, limit, offset };
}

// In a Server Component:
const { page, limit, offset } = getPagination(searchParams);
const items = await db.select().from(itemsTable).limit(limit).offset(offset);
const total = await db.select({ count: count() }).from(itemsTable).then(r => r[0].count);
```

## Anti-Patterns (Never Do These)

1. **❌ `@ts-ignore`** — Fix the type. If you must suppress, use `@ts-expect-error` with a comment explaining why.
2. **❌ `any` types** — Use `unknown` and narrow, or define proper interfaces.
3. **❌ Fetching in `useEffect`** — Use Server Components or SWR/TanStack Query for client-side needs.
4. **❌ Putting business logic in components** — Move it to `lib/` or `actions/`.
5. **❌ Hardcoding URLs** — Use `next/link` and `next/navigation` (push, redirect, pathname).
6. **❌ Ignoring accessibility** — Every interactive element must be keyboard-navigable. Use semantic HTML.
7. **❌ Large component files (>200 lines)** — Split into smaller components.
8. **❌ `.env` in git** — Use `.env.local` for secrets, commit `.env.example`.
9. **❌ `console.log` in committed code** — Remove or use a proper logger.
10. **❌ CSS-in-JS for static styles** — Use Tailwind CSS utility classes. Reserve CSS modules for truly dynamic styles.

## Dev Commands

```bash
# Install dependencies
pnpm install

# Start development server (hot reload, source maps)
pnpm dev              # → http://localhost:3000

# Type checking (run before every commit)
pnpm tsc --noEmit

# Linting
pnpm lint

# Run database migrations
pnpm db:migrate

# Seed development data
pnpm db:seed

# Build for production
pnpm build

# Start production server
pnpm start

# Run tests
pnpm test              # Unit + integration
pnpm test:e2e          # Playwright end-to-end

# Database studio (open SQLite viewer)
pnpm db:studio
```

## Testing Strategy

| Layer | Tool | What to test |
|-------|------|-------------|
| Unit | Vitest | Pure functions in `lib/` |
| Integration | Vitest | API routes (`app/api/*/route.ts`) |
| E2E | Playwright | Critical user flows (signup, login, core feature) |

```typescript
// Example unit test: __tests__/utils.test.ts
import { describe, it, expect } from 'vitest';
import { getPagination } from '@/lib/utils';

describe('getPagination', () => {
  it('defaults to page 1, limit 20', () => {
    const params = new URLSearchParams();
    expect(getPagination(params)).toEqual({ page: 1, limit: 20, offset: 0 });
  });

  it('clamps limit to 100', () => {
    const params = new URLSearchParams('limit=999');
    expect(getPagination(params).limit).toBe(100);
  });
});
```

## Performance Rules

1. **Dynamic imports** for heavy client-side libraries:
   ```tsx
   import dynamic from 'next/dynamic';
   const Chart = dynamic(() => import('recharts'), { ssr: false, loading: () => <p>Loading...</p> });
   ```

2. **Image optimization**: Always use `next/image` with explicit `width`/`height` or `fill`.

3. **Font optimization**: Use `next/font/google` — no external font requests.

4. **Bundle analysis**: Run `pnpm build` and check the output for unexpected large chunks.

## Git Workflow

```bash
# Branch naming
feature/<description>        # New features
fix/<description>            # Bug fixes
refactor/<description>       # Code restructuring
chore/<description>          # Maintenance tasks

# Commit message format
type(scope): subject

# Types: feat, fix, docs, style, refactor, perf, test, chore, ci

# Examples:
feat(auth): add OAuth2 Google provider
fix(db): fix foreign key constraint on delete cascade
refactor(db): migrate from raw SQL to Drizzle ORM
test(api): add pagination tests for /api/projects
```

---

*Version: 1.0 | Last updated: 2026-12-03 | Target: Claude Code 4.x+*
