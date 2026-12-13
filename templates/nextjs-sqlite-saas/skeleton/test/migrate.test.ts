import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const workDir = mkdtempSync(join(tmpdir(), 'sqlite-saas-migrate-'));
Object.assign(process.env, { DATABASE_PATH: join(workDir, 'test.db'), NODE_ENV: 'test' });

const { db } = await import('../db/client');
const { applyMigrations } = await import('../db/migrate');

const migrationsDir = join(import.meta.dirname, '..', 'migrations');

after(() => {
  db.close();
  rmSync(workDir, { recursive: true, force: true });
});

test('applies every migration exactly once', () => {
  const first = applyMigrations(db, migrationsDir);
  assert.equal(first.applied.length, 2);
  assert.equal(first.skipped.length, 0);

  const second = applyMigrations(db, migrationsDir);
  assert.equal(second.applied.length, 0);
  assert.equal(second.skipped.length, 2);
});

test('rejects a migration edited after it was applied', () => {
  const tampered = join(workDir, 'tampered');
  mkdirSync(tampered, { recursive: true });
  for (const name of ['0001_init.sql', '0002_projects_due_at.sql']) {
    writeFileSync(join(tampered, name), readFileSync(join(migrationsDir, name), 'utf8'));
  }

  assert.doesNotThrow(() => applyMigrations(db, tampered));

  const target = join(tampered, '0001_init.sql');
  writeFileSync(target, readFileSync(target, 'utf8') + '\n-- drift\n');
  assert.throws(() => applyMigrations(db, tampered), /was modified after it was applied/);
});
