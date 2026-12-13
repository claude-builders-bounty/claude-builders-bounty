import { mkdirSync } from 'node:fs';
import { dirname } from 'node:path';
import Database from 'better-sqlite3';
import { env } from '../lib/env';

export type SqliteDb = Database.Database;

// The only place a connection is constructed (CLAUDE.md §2 + R5/R6).
function open(path: string): SqliteDb {
  if (path !== ':memory:') mkdirSync(dirname(path), { recursive: true });
  const conn = new Database(path);
  conn.pragma('journal_mode = WAL'); // readers do not block the writer
  conn.pragma('foreign_keys = ON'); // SQLite default is OFF, per connection
  conn.pragma('busy_timeout = 5000'); // wait out a write lock instead of SQLITE_BUSY
  conn.pragma('synchronous = NORMAL'); // safe with WAL, and much faster than FULL
  return conn;
}

// Next dev re-evaluates modules on HMR; keep one connection per process.
const holder = globalThis as unknown as { __sqliteDb?: SqliteDb };

export const db: SqliteDb = holder.__sqliteDb ?? open(env.DATABASE_PATH);

if (env.NODE_ENV !== 'production') holder.__sqliteDb = db;
