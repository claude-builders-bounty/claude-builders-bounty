// Smoke proof: migrate a throwaway file DB, then run one full
// create-read-update-delete cycle against the migrated schema.
// Run: DATABASE_URL=./data/smoke.db npm run smoke
// Note: src/lib/organizations.ts is NOT imported here on purpose — it
// carries `import "server-only"`, which deliberately throws outside a
// React Server Component. The lib helpers are covered by tests/lib.test.ts
// (vitest aliases server-only to an empty module) and by `next build`,
// which compiles the real Server Action path in src/app/page.tsx.
import { eq } from "drizzle-orm";
import { db } from "../src/db/client";
import { organizations, users } from "../src/db/schema";

const [org] = await db
  .insert(organizations)
  .values({ id: "org_smoke", name: "Smoke Co", planPriceCents: 1999, createdAt: Date.now() })
  .returning();
console.log("CREATE org:", org.id, org.name, org.planPriceCents);

const [user] = await db
  .insert(users)
  .values({ id: "usr_smoke", orgId: org.id, email: "smoke@example.test", createdAt: Date.now() })
  .returning();
console.log("CREATE user:", user.id, user.email);

console.log("READ orgs:", (await db.select().from(organizations)).length);
console.log("READ users in org:", (await db.select().from(users).where(eq(users.orgId, org.id))).length);

await db.update(organizations).set({ planPriceCents: 2999 }).where(eq(organizations.id, org.id));
const [updated] = await db.select().from(organizations).where(eq(organizations.id, org.id));
console.log("UPDATE org price cents:", updated.planPriceCents);

await db.delete(users).where(eq(users.orgId, org.id));
await db.delete(organizations).where(eq(organizations.id, org.id));
console.log("DELETE user then org, remaining:", (await db.select().from(organizations)).length);
console.log("SMOKE OK");
