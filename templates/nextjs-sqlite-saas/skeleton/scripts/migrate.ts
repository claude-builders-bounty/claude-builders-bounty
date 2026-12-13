import { join } from 'node:path';
import { db } from '../db/client';
import { applyMigrations } from '../db/migrate';
import { log } from '../lib/log';

const migrationsDir = join(import.meta.dirname, '..', 'migrations');
const report = applyMigrations(db, migrationsDir);

for (const name of report.applied) process.stdout.write('  + ' + name + '\n');
for (const name of report.skipped) process.stdout.write('  = ' + name + ' (already applied)\n');

log.info('migrations', { applied: report.applied.length, skipped: report.skipped.length });
