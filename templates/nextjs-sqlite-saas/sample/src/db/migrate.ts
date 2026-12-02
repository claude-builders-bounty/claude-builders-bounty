import Database from "better-sqlite3";
import { migrate } from "drizzle-orm/better-sqlite3/migrator";
import { drizzle } from "drizzle-orm/better-sqlite3";

// Applies every pending migration in src/db/migrations, in filename order.
// Migrations are append-only: once applied, a migration file is never
// edited. A schema change means a NEW migration, generated from schema.ts.
const url = process.env.DATABASE_URL ?? "./data/app.db";
const sqlite = new Database(url);
sqlite.pragma("journal_mode = WAL");
sqlite.pragma("foreign_keys = ON");
const db = drizzle(sqlite);
migrate(db, { migrationsFolder: "./src/db/migrations" });
console.log(`Migrations applied to ${url}`);
