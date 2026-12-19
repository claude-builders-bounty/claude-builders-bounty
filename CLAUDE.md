# CLAUDE.md

This file provides guidance to Claude Code when working with this Next.js 15 App Router + SQLite SaaS project. Follow these conventions strictly.

---

## Stack & Versions

| Layer | Choice | Version | Reason |
|-------|--------|---------|--------|
| Framework | Next.js | 15.x | App Router, React Server Components, Turbopack |
| Language | TypeScript | 5.x | Type safety, better DX |
| Database | SQLite | better-sqlite3 or Turso | Zero-config, file-based, no separate server |
| ORM | Drizzle ORM | latest | Type-safe SQL, excellent SQLite support |
| Styling | Tailwind CSS | 3.x | Utility-first, consistent design system |
| Components | shadcn/ui | latest | Accessible, copy-paste components |
| Forms | React Hook Form + Zod | latest | Schema validation, type-safe forms |
| Auth | Better Auth | latest | SQLite-compatible, session-based |
| Payments | Stripe | latest | Industry standard, great docs |
| Testing | Vitest + Playwright | latest | Unit + E2E, fast |
| Linting | ESLint + Prettier | latest | Consistent code style |
| Package Manager | pnpm | 9.x | Fast, disk-efficient |

Node: `>=20.x` — required for Next.js 15.

---

## Folder Structure

```
├── app/                          # Next.js App Router (all routes)
│   ├── (auth)/                   # Auth route group (sign-in, sign-up)
│   ├── (dashboard)/              # Dashboard route group (protected)
│   │   ├── layout.tsx            # Dashboard shell + sidebar
│   │   ├── page.tsx              # Dashboard home
│   │   └── billing/              # Billing & subscription pages
│   ├── api/                      # Route handlers (webhooks, etc.)
│   │   └── stripe/               # Stripe webhook handlers
│   ├── layout.tsx                # Root layout (fonts, metadata, providers)
│   └── page.tsx                  # Landing page
├── components/                   # Shared UI components
│   ├── ui/                       # shadcn/ui base components (button, input, etc.)
│   ├── forms/                    # Form-specific components
│   ├── layout/                   # Layout components (navbar, footer, sidebar)
│   └── features/                 # Feature-scoped components (pricing, auth-form)
├── lib/                          # Core libraries & singletons
│   ├── db.ts                     # Drizzle client (SQLite)
│   ├── auth.ts                   # Better Auth config
│   ├── stripe.ts                 # Stripe client
│   └── utils.ts                  # Shared utilities (cn, formatDate, etc.)
├── db/                           # Database layer
│   ├── schema.ts                 # Drizzle schema definitions
│   ├── migrations/               # SQL migration files (Drizzle Kit)
│   └── seed.ts                   # Seed script (dev only)
├── public/                       # Static assets
├── scripts/                      # Automation scripts
├── types/                        # Global TypeScript types
├── .env.example                  # Example environment variables
├── drizzle.config.ts             # Drizzle Kit configuration
├── next.config.ts                # Next.js configuration
├── tailwind.config.ts            # Tailwind configuration
├── tsconfig.json                 # TypeScript configuration
└── package.json                  # Dependencies & scripts
```

**Rule:** Do not create new top-level directories without updating this document.

---

## Naming Conventions

| Item | Convention | Example |
|------|-----------|---------|
| Route files | `page.tsx`, `layout.tsx`, `loading.tsx`, `not-found.tsx` | Exact names |
| Server components | PascalCase, file-based | `UserProfile.tsx` |
| Client components | PascalCase with `"use client"` | `SearchBar.tsx` |
| React Server Components | Default, no directive | Default |
| Database tables | snake_case, plural | `users`, `subscriptions`, `invoices` |
| Database columns | snake_case | `created_at`, `stripe_customer_id` |
| Drizzle schema | camelType, exported const | `usersTable`, `subscriptionsTable` |
| API route handlers | `route.ts` under `api/` | `api/stripe/webhook/route.ts` |
| Environment variables | UPPER_SNAKE_CASE | `DATABASE_URL`, `STRIPE_SECRET_KEY` |
| Utility functions | camelCase | `formatCurrency`, `cn` |
| Type exports | PascalCase | `User`, `Subscription`, `Invoice` |
| Test files | `*.test.ts` or `*.test.tsx` | `auth.test.ts` |
| E2E tests | `*.test.ts` under `e2e/` | `checkout.test.ts` |

**Rule:** Component file names must match the exported component name exactly.

---

## SQL / Migration Conventions

### Schema Definition (Drizzle ORM)

All tables are defined in `db/schema.ts` using Drizzle's SQLite dialect.

```ts
import { sqliteTable, text, integer, real } from "drizzle-orm/sqlite-core";
import { createInsertSchema } from "drizzle-zod";

export const usersTable = sqliteTable("users", {
  id: text("id").primaryKey(),
  email: text("email").notNull().unique(),
  name: text("name"),
  emailVerified: integer("email_verified", { mode: "boolean" }).default(false),
  image: text("image"),
  createdAt: integer("created_at", { mode: "timestamp" }).notNull().default(Date.now()),
  updatedAt: integer("updated_at", { mode: "timestamp" }).notNull().default(Date.now()),
});

export const insertUserSchema = createInsertSchema(usersTable);
```

### Migration Rules

1. **Never hand-write SQL migration files.** Use Drizzle Kit to generate them:
   ```bash
   pnpm db:generate   # Generates migrations in db/migrations/
   pnpm db:push       # Pushes to dev database (skips migrations)
   pnpm db:migrate    # Runs pending migrations
   ```

2. **One migration per logical change.** Name migrations descriptively:
   - `0001_add_users_table.sql`
   - `0002_add_subscriptions_table.sql`

3. **Never modify a migration after it has been pushed.** If you need to change schema, create a new migration.

4. **All tables must have `created_at` and `updated_at` timestamp columns.**

5. **Primary keys use `text("id").primaryKey()`** with UUIDs generated in application code (nanoid or crypto.randomUUID), not SQLite auto-increment integers.

6. **Foreign keys reference `id` columns.** Use `references()` in Drizzle for clarity:
   ```ts
   userId: text("user_id").notNull().references(() => usersTable.id),
   ```

7. **Soft deletes use `deletedAt` column**, not row removal:
   ```ts
   deletedAt: integer("deleted_at", { mode: "timestamp" }),
   ```

---

## Dev Commands

| Command | Purpose | When to run |
|---------|---------|-------------|
| `pnpm dev` | Start dev server (Turbopack) | Always during development |
| `pnpm build` | Production build | Before committing |
| `pnpm start` | Production server | After build, for testing |
| `pnpm db:generate` | Generate Drizzle migrations | After schema changes |
| `pnpm db:push` | Push schema to dev DB | During early development |
| `pnpm db:migrate` | Run migrations | Before production deploy |
| `pnpm db:studio` | Open Drizzle Studio | To inspect data locally |
| `pnpm test` | Run Vitest unit tests | Before committing |
| `pnpm test:e2e` | Run Playwright E2E | Before production deploy |
| `pnpm lint` | Run ESLint | Before committing |
| `pnpm format` | Run Prettier | Before committing |
| `pnpm typecheck` | Run `tsc --noEmit` | Before committing |

---

## Component Patterns

### Server Components (Default)

All components are Server Components by default. Only add `"use client"` when you need:
- Event listeners (`onClick`, `onChange`, etc.)
- Browser APIs (`window`, `localStorage`, `navigator`)
- React Hooks (`useState`, `useEffect`, etc.)

```tsx
// app/dashboard/page.tsx — Server Component
import { getUserSubscriptions } from "@/lib/db";

export default async function DashboardPage() {
  const subscriptions = await getUserSubscriptions(); // Direct DB query
  return <div>{subscriptions.length} active subscriptions</div>;
}
```

### Client Components

Mark with `"use client"` at the top. Keep them small and focused.

```tsx
// components/features/pricing-card.tsx
"use client";

import { Button } from "@/components/ui/button";

export function PricingCard({ plan, price }: { plan: string; price: number }) {
  return (
    <div className="p-6 border rounded-lg">
      <h3>{plan}</h3>
      <p>${price}/month</p>
      <Button>Subscribe</Button>
    </div>
  );
}
```

### Form Pattern

Use React Hook Form + Zod for all forms:

```tsx
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import * as z from "zod";

const schema = z.object({
  email: z.string().email(),
  name: z.string().min(2),
});

export function SignupForm() {
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { email: "", name: "" },
  });

  return (
    <form {...form.handleSubmit((data) => console.log(data))}>
      {/* ... */}
    </form>
  );
}
```

---

## Anti-Patterns to Avoid

| Anti-Pattern | Why | Alternative |
|--------------|-----|-------------|
| `"use client"` on page components | Breaks SSR, hurts SEO | Keep pages as Server Components; lift interactivity down |
| Fetching data in `useEffect` | Waterfalls, flash of content | Fetch in Server Component or Server Action |
| Storing secrets in Next.js config | Exposed to client | Use `process.env` only in Server Components/Actions |
| Hand-writing SQL strings | SQL injection risk, hard to type | Use Drizzle ORM everywhere |
| `any` type | Defeats TypeScript | Define proper types or use `unknown` |
| Inline styles | Hard to maintain, inconsistent | Use Tailwind classes or `cn()` utility |
| Importing from `@/` deep paths outside `app/` and `components/` | Creates circular dependencies | Keep shared code in `lib/` or `types/` |
| Mutating database directly in components | Hard to test, no transaction support | Use Server Actions or route handlers |
| Skipping Zod validation on form submission | Bad data in database | Always validate with Zod before DB write |

---

## What We Don't Do (And Why)

| We don't | Reason |
|----------|--------|
| Use a separate database server (PostgreSQL, MySQL, etc.) | SQLite is zero-config, file-based, and sufficient for most SaaS |
| Use Prisma | Drizzle has better TypeScript inference and smaller bundle |
| Use Next.js Middleware for auth | Better Auth handles sessions via cookies; middleware adds complexity |
| Use React Context for server data | Server Components fetch directly; Context is client-only |
| Use Next.js Image with external domains without config | Security: restricts hotlinking and abuse |
| Commit `.env` files | Secrets must never be in version control |
| Use `dangerouslySetInnerHTML` | XSS risk; use React components instead |
| Mix Tailwind and CSS modules | Inconsistent styling, harder to maintain |
| Use `any` in schema definitions | Type safety is the point of Drizzle + TypeScript |

---

## Environment Variables

Copy `.env.example` to `.env.local` and fill in:

```env
# Database
DATABASE_URL="file:./dev.db"

# Auth
BETTER_AUTH_SECRET="your-secret-here"
BETTER_AUTH_URL="http://localhost:3000"

# Stripe
STRIPE_SECRET_KEY="sk_test_..."
STRIPE_WEBHOOK_SECRET="whsec_..."
NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY="pk_test_..."

# App
NEXT_PUBLIC_APP_URL="http://localhost:3000"
```

**Rule:** Never commit `.env.local` or any file containing real secrets.

---

## Testing

### Unit Tests (Vitest)

Place tests next to the code they test:

```
lib/utils.test.ts
db/seed.test.ts
components/forms/login-form.test.tsx
```

Run: `pnpm test`

### E2E Tests (Playwright)

Place E2E tests in `e2e/`:

```
e2e/checkout.test.ts
e2e/auth.test.ts
```

Run: `pnpm test:e2e`

**Rule:** Every new feature must have at least one unit test. Every user-facing flow must have at least one E2E test.

---

## Code Review Checklist

Before submitting a PR:

- [ ] TypeScript compiles (`pnpm typecheck`)
- [ ] Lint passes (`pnpm lint`)
- [ ] Format passes (`pnpm format`)
- [ ] Unit tests pass (`pnpm test`)
- [ ] E2E tests pass (`pnpm test:e2e`) for user-facing changes
- [ ] Database migrations generated (`pnpm db:generate`) if schema changed
- [ ] No `any` types introduced
- [ ] No `"use client"` on pages unless absolutely necessary
- [ ] All forms use Zod validation
- [ ] Environment variables are not hardcoded
- [ ] CHANGELOG.md updated (run `bash changelog.sh`)

---

## Getting Started (New Project)

1. Clone this repo
2. `cp .env.example .env.local` and fill in values
3. `pnpm install`
4. `pnpm db:push` (creates dev.db)
5. `pnpm dev`
6. Open `http://localhost:3000`

---

This CLAUDE.md is opinionated. Every rule exists to keep the codebase consistent, type-safe, and easy to maintain. If you disagree with a rule, discuss it before breaking it.
