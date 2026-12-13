/**
 * End-to-end verification harness (CLAUDE.md section 8).
 * Runs offline, against a throwaway database, and prints one line per check.
 * Exit code is 0 only when every check passes.
 */
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const skeletonRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const workDir = mkdtempSync(join(tmpdir(), 'sqlite-saas-verify-'));
const migrationsDir = join(skeletonRoot, 'migrations');
const migrationsCopy = join(workDir, 'migrations');

// Node types mark NODE_ENV readonly; assign the whole env object instead.
Object.assign(process.env, { DATABASE_PATH: join(workDir, 'verify.db'), NODE_ENV: 'test' });

let passed = 0;
let failed = 0;

function assert(condition: unknown, message: string): void {
  if (!condition) throw new Error(message);
}

function check(name: string, fn: () => void): void {
  try {
    fn();
    passed += 1;
    process.stdout.write('ok ' + passed + ' - ' + name + '\n');
  } catch (error) {
    failed += 1;
    const message = error instanceof Error ? error.message : String(error);
    process.stdout.write('not ok ' + (passed + failed) + ' - ' + name + '\n  # ' + message + '\n');
  }
}

async function main(): Promise<void> {
  const { db } = await import('../db/client');
  const { applyMigrations } = await import('../db/migrate');
  const { createProject, listProjectsForUser, countProjectsByStatus, findProjectByPublicId, softDeleteProject } =
    await import('../db/queries/projects');
  const { upsertUser } = await import('../db/queries/users');
  const { uuidv7 } = await import('../lib/ids');
  const { toIso, fromIso } = await import('../lib/dates');

  check('migrations apply to a fresh database', () => {
    const report = applyMigrations(db, migrationsDir);
    assert(report.applied.length === 2, 'expected 2 applied, got ' + report.applied.length);
    assert(report.skipped.length === 0, 'expected 0 skipped');
  });

  check('re-running migrations is a no-op', () => {
    const report = applyMigrations(db, migrationsDir);
    assert(report.applied.length === 0, 'second run applied ' + report.applied.length);
    assert(report.skipped.length === 2, 'expected 2 skipped, got ' + report.skipped.length);
  });

  check('connection pragmas are set (R5/R6)', () => {
    const journal = db.pragma('journal_mode', { simple: true }) as string;
    const fk = db.pragma('foreign_keys', { simple: true }) as number;
    const busy = db.pragma('busy_timeout', { simple: true }) as number;
    assert(journal === 'wal', 'journal_mode=' + journal);
    assert(fk === 1, 'foreign_keys=' + fk);
    assert(busy === 5000, 'busy_timeout=' + busy);
  });

  check('an edited applied migration is rejected with both checksums (R3)', () => {
    mkdirSync(migrationsCopy, { recursive: true });
    for (const name of ['0001_init.sql', '0002_projects_due_at.sql']) {
      copyFileSync(join(migrationsDir, name), join(migrationsCopy, name));
    }
    let unchangedThrew = '';
    try {
      applyMigrations(db, migrationsCopy);
    } catch (error) {
      unchangedThrew = error instanceof Error ? error.message : String(error);
    }
    assert(unchangedThrew === '', 'unchanged copy should not throw: ' + unchangedThrew);

    const target = join(migrationsCopy, '0002_projects_due_at.sql');
    writeFileSync(target, readFileSync(target, 'utf8') + '\n-- drift\n');
    let caught = '';
    try {
      applyMigrations(db, migrationsCopy);
    } catch (error) {
      caught = error instanceof Error ? error.message : String(error);
    }
    assert(caught.includes('was modified after it was applied'), 'expected checksum error, got: ' + caught);
  });

  check('user + project round-trip through db/queries', () => {
    const user = upsertUser('demo@example.com', 'Demo User');
    assert(user.id > 0, 'user id');
    const project = createProject({ userId: user.id, name: 'Website redesign', slug: 'website-redesign' });
    assert(
      /^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(project.publicId),
      'uuidv7 shape: ' + project.publicId,
    );
    assert(project.status === 'active', 'default status');
    assert(findProjectByPublicId(project.publicId)?.name === 'Website redesign', 'findProjectByPublicId');
  });

  check('uuidv7 is time-ordered and version 7', () => {
    const early = uuidv7(1_700_000_000_000);
    const late = uuidv7(1_800_000_000_000);
    assert(early < late, 'uuidv7 must sort by time');
    assert(early[14] === '7', 'version nibble is 7, got ' + early[14]);
  });

  check('foreign keys are enforced', () => {
    let caught = '';
    try {
      db.prepare('INSERT INTO projects (public_id, user_id, name, slug) VALUES (?, ?, ?, ?)').run(
        uuidv7(),
        999_999,
        'orphan',
        'orphan',
      );
    } catch (error) {
      caught = error instanceof Error ? error.message : String(error);
    }
    assert(caught.includes('FOREIGN KEY'), 'expected FOREIGN KEY error, got: ' + caught);
  });

  check('CHECK constraints reject bad enum values (R9)', () => {
    let caught = '';
    try {
      db.prepare('INSERT INTO projects (public_id, user_id, name, slug, status) VALUES (?, 1, ?, ?, ?)').run(
        uuidv7(),
        'bad',
        'bad-status',
        'bogus',
      );
    } catch (error) {
      caught = error instanceof Error ? error.message : String(error);
    }
    assert(caught.includes('CHECK'), 'expected CHECK error, got: ' + caught);
  });

  check('UNIQUE(user_id, slug) blocks duplicate slugs', () => {
    let caught = '';
    try {
      createProject({ userId: 1, name: 'Duplicate', slug: 'website-redesign' });
    } catch (error) {
      caught = error instanceof Error ? error.message : String(error);
    }
    assert(caught.includes('UNIQUE'), 'expected UNIQUE error, got: ' + caught);
  });

  check('soft delete hides the row from lists (R15)', () => {
    const user = upsertUser('demo@example.com', 'Demo User');
    const project = createProject({ userId: user.id, name: 'Temp', slug: 'temp-project' });
    assert(listProjectsForUser(user.id).some((p) => p.publicId === project.publicId), 'listed before delete');
    assert(softDeleteProject(project.publicId), 'delete reported no change');
    assert(!listProjectsForUser(user.id).some((p) => p.publicId === project.publicId), 'still listed after delete');
    const raw = db.prepare('SELECT deleted_at FROM projects WHERE public_id = ?').get(project.publicId) as {
      deleted_at: number | null;
    };
    assert(typeof raw.deleted_at === 'number', 'deleted_at must be set, not NULL');
  });

  check('LIMIT is honoured and status counts agree', () => {
    const user = upsertUser('demo@example.com', 'Demo User');
    const limited = listProjectsForUser(user.id, 1);
    assert(limited.length === 1, 'expected 1 row, got ' + limited.length);
    const counts = countProjectsByStatus(user.id);
    assert(counts.active >= 1, 'active count');
    assert(counts.archived === 0, 'archived count');
  });

  check('epoch-ms dates round-trip through lib/dates', () => {
    const ms = 1_770_000_000_000;
    assert(fromIso(toIso(ms)) === ms, 'toIso/fromIso must be lossless');
    const row = db.prepare('SELECT created_at FROM projects LIMIT 1').get() as { created_at: number };
    assert(Number.isInteger(row.created_at) && row.created_at > 1_600_000_000_000, 'created_at must be epoch ms (R7)');
  });

  process.stdout.write('\n' + passed + ' passed, ' + failed + ' failed\n');
  if (failed > 0) process.exitCode = 1;

  // Close first: on Windows an open handle makes the temp dir undeletable.
  db.close();
  rmSync(workDir, { recursive: true, force: true });
}

main().catch((error: unknown) => {
  process.stderr.write('verify harness crashed: ' + (error instanceof Error ? error.stack : String(error)) + '\n');
  process.exitCode = 1;
});
