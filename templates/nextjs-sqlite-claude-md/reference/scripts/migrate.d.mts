import type { Database } from "better-sqlite3";

/** Applies pending SQL migrations to `db`; returns how many ran. */
export declare function applyMigrations(
  db: Database,
  migrationsDir?: string,
): number;
