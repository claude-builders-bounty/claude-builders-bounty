import { z } from 'zod';

// Every environment read in this repo goes through this file (CLAUDE.md §7).
const schema = z.object({
  NODE_ENV: z.enum(['development', 'test', 'production']).default('development'),
  DATABASE_PATH: z.string().min(1).optional(),
});

const parsed = schema.safeParse(process.env);

if (!parsed.success) {
  const fields = parsed.error.issues.map((i) => i.path.join('.') + ': ' + i.message).join('; ');
  throw new Error('Invalid environment: ' + fields);
}

const { NODE_ENV, DATABASE_PATH } = parsed.data;

// `next build` runs with NODE_ENV=production and imports every route module to
// collect its config, so the runtime check must not fire during the build phase.
const isBuildPhase = process.env.NEXT_PHASE === 'phase-production-build';

if (NODE_ENV === 'production' && !DATABASE_PATH && !isBuildPhase) {
  // Fail at boot, not on the first request that touches the database.
  throw new Error('DATABASE_PATH is required when NODE_ENV=production');
}

export const env = {
  NODE_ENV,
  DATABASE_PATH: DATABASE_PATH ?? './data/app.db',
} as const;
