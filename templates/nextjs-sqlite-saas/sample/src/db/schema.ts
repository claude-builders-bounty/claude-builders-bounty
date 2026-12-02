import { index, integer, sqliteTable, text, uniqueIndex } from "drizzle-orm/sqlite-core";

// ---------------------------------------------------------------------------
// The single source of truth for tables. Migrations are GENERATED from this
// file (`npm run db:generate`) and never edited by hand after being applied.
// Conventions demonstrated here (each is a rule in CLAUDE.md):
//  - text IDs (cuid-style), never autoincrement IDs in URLs
//  - money as integer cents, never floats
//  - timestamps as integer Unix milliseconds
//  - every tenant-owned table has org_id + an index, and every query
//    filters by org_id
// ---------------------------------------------------------------------------

export const organizations = sqliteTable(
  "organizations",
  {
    id: text("id").primaryKey(),
    name: text("name").notNull(),
    // Integer cents: $19.99 is stored as 1999. Floats lose cents.
    planPriceCents: integer("plan_price_cents").notNull().default(0),
    createdAt: integer("created_at").notNull(), // Unix ms
  },
  (t) => [uniqueIndex("organizations_name_unique").on(t.name)],
);

export const users = sqliteTable(
  "users",
  {
    id: text("id").primaryKey(),
    orgId: text("org_id")
      .notNull()
      .references(() => organizations.id),
    email: text("email").notNull(),
    createdAt: integer("created_at").notNull(), // Unix ms
  },
  (t) => [
    index("users_org_id_idx").on(t.orgId),
    uniqueIndex("users_org_email_unique").on(t.orgId, t.email),
  ],
);
