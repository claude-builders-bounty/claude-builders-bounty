import { createHash } from 'node:crypto';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import type { SqliteDb } from './client';
import { nowMs } from '../lib/dates';

// NNNN_snake_case.sql, applied in filename order (CLAUDE.md R2/R3/R4).
const FILE_PATTERN = /^(\d{4})_([a-z0-9_]+)\.sql$/;

export type MigrationFile = { version: number; name: string; sql: string; checksum: string };

export type MigrationReport = { applied: string[]; skipped: string[] };

type AppliedRow = { version: number; name: string; checksum: string };

export function readMigrations(dir: string): MigrationFile[] {
  return readdirSync(dir)
    .filter((name) => FILE_PATTERN.test(name))
    .sort()
    .map((name) => {
      const version = Number(FILE_PATTERN.exec(name)![1]);
      const sql = readFileSync(join(dir, name), 'utf8');
      return { version, name, sql, checksum: createHash('sha256').update(sql).digest('hex') };
    });
}

function ensureLedger(conn: SqliteDb): void {
  conn.exec(
    'CREATE TABLE IF NOT EXISTS schema_migrations (' +
      'version INTEGER PRIMARY KEY, name TEXT NOT NULL, checksum TEXT NOT NULL, applied_at INTEGER NOT NULL)',
  );
}

export function applyMigrations(conn: SqliteDb, dir: string): MigrationReport {
  ensureLedger(conn);

  const applied = conn
    .prepare('SELECT version, name, checksum FROM schema_migrations ORDER BY version')
    .all() as AppliedRow[];
  const ledger = new Map(applied.map((row) => [row.version, row]));
  const report: MigrationReport = { applied: [], skipped: [] };
  const pending: MigrationFile[] = [];

  for (const file of readMigrations(dir)) {
    const previous = ledger.get(file.version);
    if (!previous) {
      pending.push(file);
      continue;
    }
    // R3: an applied file that changed is a split-brain waiting to happen.
    if (previous.checksum !== file.checksum) {
      throw new Error(
        `Migration ${file.name} was modified after it was applied (` +
          `applied checksum ${previous.checksum.slice(0, 12)}, file checksum ${file.checksum.slice(0, 12)}). ` +
          'Add a new migration instead of editing this one.',
      );
    }
    report.skipped.push(file.name);
  }

  const insert = conn.prepare(
    'INSERT INTO schema_migrations (version, name, checksum, applied_at) VALUES (?, ?, ?, ?)',
  );
  // R4: the runner owns the transaction; the .sql file must not open one.
  const applyOne = conn.transaction((file: MigrationFile) => {
    conn.exec(file.sql);
    insert.run(file.version, file.name, file.checksum, nowMs());
  });

  for (const file of pending) {
    applyOne(file);
    report.applied.push(file.name);
  }

  return report;
}
