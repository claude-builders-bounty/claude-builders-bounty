import "server-only";
import { eq } from "drizzle-orm";
import { z } from "zod";
import { db } from "@/db/client";
import { organizations, users } from "@/db/schema";

// ---------------------------------------------------------------------------
// Server-only helpers. `import "server-only"` makes any accidental import
// from client code a build error instead of a leaked secret. Every mutation
// goes through here: validate with Zod, then write. No raw SQL strings,
// no `db` import anywhere else.
// ---------------------------------------------------------------------------

export const createOrganizationSchema = z.object({
  name: z.string().min(1).max(100),
  planPriceCents: z.number().int().min(0),
});

export const createUserSchema = z.object({
  orgId: z.string().min(1),
  email: z.string().email(),
});

function newId(prefix: string): string {
  // Text IDs: unguessable, safe to expose in URLs (unlike autoincrement).
  return `${prefix}_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;
}

export async function createOrganization(input: unknown) {
  const data = createOrganizationSchema.parse(input);
  const [org] = await db
    .insert(organizations)
    .values({ id: newId("org"), ...data, createdAt: Date.now() })
    .returning();
  return org;
}

export async function listOrganizations() {
  return db.select().from(organizations).orderBy(organizations.createdAt);
}

export async function createUser(input: unknown) {
  const data = createUserSchema.parse(input);
  // better-sqlite3 is SYNCHRONOUS: the transaction callback must not be
  // async and must not await. An async callback throws
  // "Transaction function cannot return a promise" — the tests caught
  // this once already. The outer function stays async so callers can
  // `await` it and sync throws surface as rejected promises.
  return db.transaction((tx) => {
    const org = tx
      .select()
      .from(organizations)
      .where(eq(organizations.id, data.orgId))
      .get();
    if (!org) throw new Error("Organization not found");
    return tx
      .insert(users)
      .values({ id: newId("usr"), ...data, createdAt: Date.now() })
      .returning()
      .get();
  });
}

export async function listUsersByOrg(orgId: string) {
  // Tenant scoping: EVERY query on a tenant-owned table filters by org_id.
  // There is no unscoped "list all users" helper in this codebase.
  return db.select().from(users).where(eq(users.orgId, orgId));
}
