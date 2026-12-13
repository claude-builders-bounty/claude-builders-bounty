#!/usr/bin/env node
/**
 * Does CLAUDE.md still describe this repo?
 *
 * Every claim the template makes about paths, scripts and versions is checked
 * against the files next to it. Run from the skeleton directory:
 *   node test/context-audit.mjs
 *
 * This is the machine-checkable half of "Claude Code understands the context
 * without asking clarifying questions": a doc that points at a missing path or
 * a non-existent npm script forces exactly one clarifying question, so there
 * must be zero.
 */
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const skeleton = resolve(here, '..');
const doc = readFileSync(resolve(skeleton, '..', 'CLAUDE.md'), 'utf8');
const pkg = JSON.parse(readFileSync(join(skeleton, 'package.json'), 'utf8'));

let passed = 0;
let failed = 0;

function check(name, fn) {
  try {
    fn();
    passed += 1;
    console.log('ok ' + passed + ' - ' + name);
  } catch (error) {
    failed += 1;
    console.log('not ok ' + (passed + failed) + ' - ' + name);
    console.log('  # ' + (error instanceof Error ? error.message : String(error)));
  }
}

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

const sections = [
  '## 1. Stack & versions',
  '## 2. Folder structure',
  '## 3. Naming conventions',
  '## 4. Dev commands',
  '## 5. SQL & migration rules',
  '## 6. Component patterns',
  '## 7. Env & secrets',
  '## 8. Testing',
  '## 9. Git & PR conventions',
  "## 10. What we don't do (and why)",
  '## 11. Before you finish (checklist)',
];

check('CLAUDE.md declares every required section', () => {
  const missing = sections.filter((s) => !doc.includes(s));
  assert(missing.length === 0, 'missing: ' + missing.join(', '));
});

// --- section 2: folder structure -------------------------------------------
const treeBlock = doc.split('## 2. Folder structure')[1]?.split('```')[1] ?? '';
const treeEntries = treeBlock
  .split('\n')
  .filter((line) => line.trim().length > 0 && !/^\s/.test(line))
  .map((line) => line.trim().split(/\s+/)[0].replace(/\/$/, ''))
  .filter((name) => /^[a-z][a-z0-9-]*$/i.test(name));
const runtimeOnly = new Set(['data']); // created at runtime, git-ignored

check('every top-level path in the folder tree exists', () => {
  const missing = treeEntries.filter((name) => !runtimeOnly.has(name) && !existsSync(join(skeleton, name)));
  assert(missing.length === 0, 'missing on disk: ' + missing.join(', '));
});

check('every directory on disk is documented in the folder tree', () => {
  const documented = new Set(treeEntries);
  const undocumented = readdirSync(skeleton).filter(
    (name) =>
      !name.startsWith('.') &&
      name !== 'node_modules' &&
      statSync(join(skeleton, name)).isDirectory() &&
      !documented.has(name),
  );
  assert(undocumented.length === 0, 'not in CLAUDE.md section 2: ' + undocumented.join(', '));
});

// --- section 4: dev commands ------------------------------------------------
const commandBlock = doc.split('## 4. Dev commands')[1]?.split('## 5.')[0] ?? '';
const documentedScripts = new Set(
  [...commandBlock.matchAll(/npm (?:run )?([a-z:]+)/g)].map((match) => match[1]),
);

check('every documented dev command exists in package.json', () => {
  const missing = [...documentedScripts].filter((name) => !(name in pkg.scripts));
  assert(missing.length === 0, 'documented but not in package.json: ' + missing.join(', '));
});

check('every package.json script is documented in section 4', () => {
  const undocumented = Object.keys(pkg.scripts).filter((name) => !documentedScripts.has(name));
  assert(undocumented.length === 0, 'in package.json but not documented: ' + undocumented.join(', '));
});

// --- section 1: pinned versions --------------------------------------------
const stackRows = (doc.split('## 1. Stack & versions')[1]?.split('## 2.')[0] ?? '').split('\n');
function versionClaim(label) {
  const row = stackRows.find((line) => line.startsWith('| ' + label));
  if (!row) return null;
  const match = row.match(/([0-9]+(?:\.[0-9]+)*)\.x/);
  return match ? match[1] : null;
}

check('pinned versions in section 1 match package.json', () => {
  const expectations = [
    ['Framework', pkg.dependencies.next],
    ['DB driver', pkg.dependencies['better-sqlite3']],
    ['UI', pkg.dependencies.react],
    ['Language', pkg.devDependencies.typescript],
    ['Validation', pkg.dependencies.zod],
    ['Styling', pkg.devDependencies.tailwindcss],
  ];
  const problems = [];
  for (const [label, actual] of expectations) {
    const claimed = versionClaim(label);
    const real = String(actual).replace(/^[\^~]/, '');
    if (!claimed) problems.push(label + ': no row in section 1');
    else if (!real.startsWith(claimed)) problems.push(label + ': doc says ' + claimed + ', package.json has ' + actual);
  }
  assert(problems.length === 0, problems.join('; '));
});

// --- rules the skeleton must actually implement ----------------------------
check('every migration file follows NNNN_snake_case.sql', () => {
  const bad = readdirSync(join(skeleton, 'migrations')).filter((name) => !/^\d{4}_[a-z0-9_]+\.sql$/.test(name));
  assert(bad.length === 0, 'bad names: ' + bad.join(', '));
});

check('no migration opens its own transaction (R4)', () => {
  const offenders = readdirSync(join(skeleton, 'migrations')).filter((name) =>
    /\b(BEGIN|COMMIT|SAVEPOINT)\b/i.test(readFileSync(join(skeleton, 'migrations', name), 'utf8')),
  );
  assert(offenders.length === 0, 'contains BEGIN/COMMIT: ' + offenders.join(', '));
});

check('components never import the db or read process.env (C7)', () => {
  const dir = join(skeleton, 'components');
  const offenders = readdirSync(dir).filter((name) => {
    const source = readFileSync(join(dir, name), 'utf8');
    const code = source
      .split('\n')
      .filter((line) => !line.trim().startsWith('//') && !line.trim().startsWith('*'))
      .join('\n');
    const runtimeDbImport = code
      .split('\n')
      .some((line) => /from '[^']*\/db\//.test(line) && !/^import type /.test(line.trim()));
    return runtimeDbImport || /process\.env/.test(code);
  });
  assert(offenders.length === 0, offenders.join(', '));
});

check('raw SQL is confined to db/queries (R13)', () => {
  const offenders = [];
  const walk = (dir) => {
    for (const name of readdirSync(dir)) {
      const full = join(dir, name);
      if (statSync(full).isDirectory()) {
        if (name === 'node_modules' || name.startsWith('.')) continue;
        if (full === join(skeleton, 'db')) continue;
        walk(full);
      } else if (/\.(ts|tsx)$/.test(name)) {
        const source = readFileSync(full, 'utf8');
        if (/db\.prepare\(|db\.exec\(/.test(source)) offenders.push(full.slice(skeleton.length + 1));
      }
    }
  };
  for (const dir of ['app', 'components', 'lib', 'scripts']) walk(join(skeleton, dir));
  assert(offenders.length === 0, 'raw SQL outside db/queries: ' + offenders.join(', '));
});

check('every page that reads SQLite is force-dynamic (C6)', () => {
  const offenders = [];
  const walk = (dir) => {
    for (const name of readdirSync(dir)) {
      const full = join(dir, name);
      if (statSync(full).isDirectory()) {
        walk(full);
        continue;
      }
      if (name !== 'page.tsx') continue;
      const source = readFileSync(full, 'utf8');
      if (/db\/queries/.test(source) && !/export const dynamic = 'force-dynamic'/.test(source)) {
        offenders.push(full.slice(skeleton.length + 1));
      }
    }
  };
  walk(join(skeleton, 'app'));
  assert(offenders.length === 0, 'reads SQLite without force-dynamic: ' + offenders.join(', '));
});

console.log('\n' + passed + ' passed, ' + failed + ' failed');
if (failed > 0) process.exitCode = 1;
