import { countLiveProjects, createProject, listProjectsForUser } from '../db/queries/projects';
import { upsertUser } from '../db/queries/users';
import { nowMs } from '../lib/dates';

const user = upsertUser('demo@example.com', 'Demo User');
const existing = new Set(listProjectsForUser(user.id, 200).map((p) => p.slug));

// Idempotent: re-running seed must not duplicate rows (CLAUDE.md §8).
const seedProjects = [
  { name: 'Website redesign', slug: 'website-redesign', dueAt: nowMs() + 7 * 24 * 3600 * 1000 },
  { name: 'Billing migration', slug: 'billing-migration', dueAt: null },
  { name: 'Onboarding emails', slug: 'onboarding-emails', dueAt: null },
];

for (const project of seedProjects) {
  if (existing.has(project.slug)) {
    process.stdout.write('  = ' + project.slug + ' (exists)\n');
    continue;
  }
  createProject({ userId: user.id, name: project.name, slug: project.slug, dueAt: project.dueAt });
  process.stdout.write('  + ' + project.slug + '\n');
}

process.stdout.write('seeded projects: ' + countLiveProjects() + '\n');
