import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const workDir = mkdtempSync(join(tmpdir(), 'sqlite-saas-projects-'));
Object.assign(process.env, { DATABASE_PATH: join(workDir, 'test.db'), NODE_ENV: 'test' });

const { db } = await import('../db/client');
const { applyMigrations } = await import('../db/migrate');
const { createProject, listProjectsForUser, findProjectByPublicId, softDeleteProject, countProjectsByStatus } =
  await import('../db/queries/projects');
const { upsertUser } = await import('../db/queries/users');

applyMigrations(db, join(import.meta.dirname, '..', 'migrations'));
const user = upsertUser('demo@example.com', 'Demo User');

after(() => {
  db.close();
  rmSync(workDir, { recursive: true, force: true });
});

test('creates and reads a project by public id', () => {
  const created = createProject({ userId: user.id, name: 'Alpha', slug: 'alpha' });
  assert.match(created.publicId, /^[0-9a-f]{8}-[0-9a-f]{4}-7/);
  assert.equal(findProjectByPublicId(created.publicId)?.name, 'Alpha');
});

test('sorts by updated_at descending', () => {
  const first = createProject({ userId: user.id, name: 'Beta', slug: 'beta' });
  createProject({ userId: user.id, name: 'Gamma', slug: 'gamma' });
  const list = listProjectsForUser(user.id);
  assert.equal(list[0]?.name, 'Gamma');
  assert.ok(list.some((p) => p.publicId === first.publicId));
});

test('soft-deleted rows leave the list but stay in the table', () => {
  const project = createProject({ userId: user.id, name: 'Delta', slug: 'delta' });
  assert.ok(softDeleteProject(project.publicId));
  assert.ok(!listProjectsForUser(user.id).some((p) => p.publicId === project.publicId));
  const row = db.prepare('SELECT deleted_at FROM projects WHERE public_id = ?').get(project.publicId) as {
    deleted_at: number | null;
  };
  assert.equal(typeof row.deleted_at, 'number');
});

test('counts by status ignore deleted rows', () => {
  const counts = countProjectsByStatus(user.id);
  assert.equal(counts.archived, 0);
  assert.ok(counts.active >= 3);
});

test('duplicate slugs are rejected by the unique index', () => {
  assert.throws(() => createProject({ userId: user.id, name: 'Alpha again', slug: 'alpha' }), /UNIQUE/);
});
