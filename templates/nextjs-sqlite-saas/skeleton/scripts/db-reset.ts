import { rmSync } from 'node:fs';
import { env } from '../lib/env';
import { log } from '../lib/log';

if (env.NODE_ENV === 'production') {
  // Deleting the data file is a local-only convenience (CLAUDE.md §4).
  throw new Error('db:reset refuses to run with NODE_ENV=production');
}

for (const suffix of ['', '-wal', '-shm']) {
  rmSync(env.DATABASE_PATH + suffix, { force: true });
}
log.info('database removed, run npm run db:migrate', { path: env.DATABASE_PATH });
