import { getDb } from "../db/connection.ts";
import { createUser, getUserByEmail } from "../db/queries/users.ts";

// Thin CLI: idempotent demo data. Re-running must not duplicate rows.
const db = getDb();

const seed = [
  { email: "ada@example.com", name: "Ada Lovelace" },
  { email: "grace@example.com", name: "Grace Hopper" },
];

let created = 0;
for (const input of seed) {
  if (getUserByEmail(db, input.email)) continue;
  createUser(db, input);
  created += 1;
}
console.log(`Seeded ${created} user(s); ${seed.length - created} already present.`);