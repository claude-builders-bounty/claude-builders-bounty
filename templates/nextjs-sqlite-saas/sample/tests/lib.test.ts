import { migrate } from "drizzle-orm/better-sqlite3/migrator";
import { beforeAll, describe, expect, test } from "vitest";

// The lib opens its singleton connection at import time from
// DATABASE_URL, so the env var must be set BEFORE the dynamic import.
process.env.DATABASE_URL = ":memory:";

const { db } = await import("../src/db/client");
const lib = await import("../src/lib/organizations");

beforeAll(() => {
  migrate(db, { migrationsFolder: "./src/db/migrations" });
});

describe("lib helpers (the paths the app really uses)", () => {
  test("createOrganization validates input and stores integer cents", async () => {
    const org = await lib.createOrganization({ name: "Lib Co", planPriceCents: 1999 });
    expect(org.planPriceCents).toBe(1999);
    await expect(lib.createOrganization({ name: "Bad Co", planPriceCents: 19.99 })).rejects.toThrow();
    await expect(lib.createOrganization({ name: "", planPriceCents: 0 })).rejects.toThrow();
  });

  test("createUser rejects a bad email and a missing org", async () => {
    const orgs = await lib.listOrganizations();
    const org = orgs.find((o) => o.name === "Lib Co")!;
    await expect(lib.createUser({ orgId: org.id, email: "not-an-email" })).rejects.toThrow();
    await expect(lib.createUser({ orgId: "org_missing", email: "a@b.test" })).rejects.toThrow();
    const user = await lib.createUser({ orgId: org.id, email: "lib@example.test" });
    expect(user.email).toBe("lib@example.test");
  });

  test("listUsersByOrg never returns another org's users", async () => {
    const orgs = await lib.listOrganizations();
    const org = orgs.find((o) => o.name === "Lib Co")!;
    const other = await lib.createOrganization({ name: "Other Co", planPriceCents: 0 });
    await lib.createUser({ orgId: other.id, email: "other@example.test" });
    const rows = await lib.listUsersByOrg(org.id);
    expect(rows.map((r) => r.email)).toEqual(["lib@example.test"]);
  });
});
