import Database from "better-sqlite3";
import { migrate } from "drizzle-orm/better-sqlite3/migrator";
import { drizzle } from "drizzle-orm/better-sqlite3";
import { beforeAll, describe, expect, test } from "vitest";
import { eq } from "drizzle-orm";
import * as schema from "../src/db/schema";

// Tests use an in-memory database and run migrations in beforeAll —
// exactly as CLAUDE.md requires. No test ever touches ./data/app.db.
const sqlite = new Database(":memory:");
sqlite.pragma("foreign_keys = ON");
const db = drizzle(sqlite, { schema });

beforeAll(() => {
  migrate(db, { migrationsFolder: "./src/db/migrations" });
});

describe("organizations + users", () => {
  test("migration creates both tables", () => {
    const tables = sqlite
      .prepare("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
      .all() as { name: string }[];
    const names = tables.map((t) => t.name);
    expect(names).toContain("organizations");
    expect(names).toContain("users");
  });

  test("create org, add user, list users scoped by org", async () => {
    const [org] = await db
      .insert(schema.organizations)
      .values({ id: "org_test1", name: "Acme", planPriceCents: 1999, createdAt: 1 })
      .returning();
    expect(org.planPriceCents).toBe(1999); // integer cents, never floats

    await db.insert(schema.users).values({
      id: "usr_test1",
      orgId: org.id,
      email: "a@acme.test",
      createdAt: 2,
    });
    const rows = await db
      .select()
      .from(schema.users)
      .where(eq(schema.users.orgId, org.id));
    expect(rows).toHaveLength(1);
    expect(rows[0].email).toBe("a@acme.test");
  });

  test("foreign key is enforced: user for a missing org fails", async () => {
    await expect(
      db.insert(schema.users).values({
        id: "usr_orphan",
        orgId: "org_missing",
        email: "x@y.test",
        createdAt: 3,
      }),
    ).rejects.toThrow();
  });

  test("duplicate email inside one org fails (unique index)", async () => {
    await expect(
      db.insert(schema.users).values({
        id: "usr_dup",
        orgId: "org_test1",
        email: "a@acme.test",
        createdAt: 4,
      }),
    ).rejects.toThrow();
  });
});
