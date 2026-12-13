#!/usr/bin/env node
/**
 * claude-review — turn a PR diff into a structured Markdown review.
 *
 *   claude-review --pr https://github.com/owner/repo/pull/123
 *   claude-review --pr 123 --repo owner/repo
 *   claude-review --diff ./change.patch            (offline / CI)
 *
 * Design notes:
 *  - The model only writes prose for a fixed skeleton. The skeleton (headings,
 *    order, confidence vocabulary) is enforced here, so output is stable enough
 *    to diff, grep and post as a comment without post-processing.
 *  - Risk detection is NOT purely the model's opinion: a deterministic pass
 *    flags things a reviewer always wants to see (deleted tests, ignored
 *    errors, new network calls, secrets-shaped strings) and those findings are
 *    handed to the model as evidence. The model explains, it does not decide.
 *  - If the API key is absent or the call fails, the CLI still emits a valid
 *    review built from the deterministic pass alone, marked with a low
 *    confidence. A reviewer tool that fails closed on a flaky network is worse
 *    than one that degrades.
 */
'use strict';

const fs = require('node:fs');
const https = require('node:https');

// ---------- args ----------
function parseArgs(argv) {
  const out = { pr: null, repo: null, diff: null, post: false, model: 'claude-sonnet-4-5' };
  for (let i = 2; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--pr') out.pr = argv[++i];
    else if (a === '--repo') out.repo = argv[++i];
    else if (a === '--diff') out.diff = argv[++i];
    else if (a === '--post') out.post = true;
    else if (a === '--model') out.model = argv[++i];
    else if (a === '--help' || a === '-h') {
      console.log('usage: claude-review --pr <url|number> [--repo owner/name] [--diff path] [--post]');
      process.exit(0);
    }
  }
  return out;
}

function splitPrUrl(url) {
  const m = /github\.com\/([^/]+)\/([^/]+)\/pull\/(\d+)/.exec(url || '');
  if (!m) return null;
  return { owner: m[1], repo: m[2], number: m[3] };
}

// ---------- deterministic risk pass ----------
const RISK_RULES = [
  { id: 'tests-deleted', test: (l) => /^-\s*.*\.(test|spec)\.[jt]s/.test(l), why: 'A test file is deleted or emptied.' },
  { id: 'test-skipped', test: (l) => /^\+.*\.(skip|todo)\(/.test(l), why: 'A test is skipped, so a regression can pass CI.' },
  { id: 'swallowed-error', test: (l) => /^\+.*catch\s*\([^)]*\)\s*\{\s*\}/.test(l), why: 'An empty catch swallows the error.' },
  { id: 'new-network', test: (l) => /^\+.*(fetch\(|axios\.|https?\.request|requests\.(get|post))/.test(l), why: 'New outbound network call: check timeout, retry and failure path.' },
  { id: 'secret-shaped', test: (l) => /^\+.*(gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})/.test(l), why: 'A string shaped like a credential is added to the diff.' },
  { id: 'process-exec', test: (l) => /^\+.*(child_process|execSync|subprocess\.|os\.system)/.test(l), why: 'New process execution: confirm the input is not user-controlled.' },
  { id: 'migration', test: (l) => /^\+.*(ALTER TABLE|DROP COLUMN|NOT NULL DEFAULT)/i.test(l), why: 'Schema migration: check lock time and rollback.' },
  { id: 'print-debug', test: (l) => /^\+.*(console\.log|print\(|printStackTrace)/.test(l), why: 'Debug output left in the diff.' },
];

function scanDiff(diff) {
  const lines = diff.split('\n');
  const hits = [];
  const seen = new Set();
  for (const line of lines) {
    for (const rule of RISK_RULES) {
      if (!seen.has(rule.id) && rule.test(line)) {
        seen.add(rule.id);
        hits.push({ id: rule.id, why: rule.why, line: line.slice(0, 160) });
      }
    }
  }
  return hits;
}

function stats(diff) {
  const files = new Set();
  let added = 0;
  let removed = 0;
  for (const l of diff.split('\n')) {
    if (l.startsWith('+++ b/')) files.add(l.slice(6));
    else if (l.startsWith('+') && !l.startsWith('+++')) added += 1;
    else if (l.startsWith('-') && !l.startsWith('---')) removed += 1;
  }
  return { files: files.size, added, removed, filesList: [...files] };
}

// ---------- model pass ----------
function callClaude(prompt, apiKey, model) {
  return new Promise((resolve) => {
    const body = JSON.stringify({
      model,
      max_tokens: 1200,
      messages: [{ role: 'user', content: prompt }],
    });
    const req = https.request(
      {
        hostname: 'api.anthropic.com',
        path: '/v1/messages',
        method: 'POST',
        headers: {
          'content-type': 'application/json',
          'x-api-key': apiKey,
          'anthropic-version': '2023-06-01',
          'content-length': Buffer.byteLength(body),
        },
        timeout: 60000,
      },
      (res) => {
        let data = '';
        res.on('data', (c) => (data += c));
        res.on('end', () => {
          try {
            const j = JSON.parse(data);
            const text = (j.content || []).map((b) => b.text || '').join('\n').trim();
            resolve(text || null);
          } catch {
            resolve(null);
          }
        });
      },
    );
    req.on('timeout', () => { req.destroy(); resolve(null); });
    req.on('error', () => resolve(null));
    req.write(body);
    req.end();
  });
}

// ---------- report ----------
function assemble({ meta, stats, risks, prose, degraded }) {
  const confidence = degraded ? 'Low' : risks.length >= 4 ? 'Medium' : risks.length === 0 ? 'High' : 'Medium';
  const out = [];
  out.push('## PR review');
  out.push('');
  out.push(`**Target:** ${meta}`);
  out.push(`**Size:** ${stats.files} file(s), +${stats.added}/-${stats.removed}`);
  out.push('');
  out.push('### Summary of changes');
    const fileList = stats.filesList.slice(0, 5).join(', ') + (stats.filesList.length > 5 ? ', …' : '');
  out.push(prose?.summary || ('Touches ' + stats.files + ' file(s): ' + fileList + '. No model summary available; this section was generated from the diff stat only.'));
  out.push('');
  out.push('### Risks');
  if (risks.length === 0) {
    out.push('- No structural risks matched the deterministic rules (tests removed, swallowed errors, new network/exec calls, secret-shaped strings, migrations, debug output).');
  } else {
    for (const r of risks) out.push(`- **${r.id}** — ${r.why}\n  \`${r.line}\``);
  }
  if (prose?.risks?.length) for (const r of prose.risks) out.push(`- ${r}`);
  out.push('');
  out.push('### Suggestions');
  const sugg = prose?.suggestions?.length ? prose.suggestions : [
    'Add or keep a test that would fail without this change.',
    'State the failure mode in the PR description: what happens when the new path errors?',
  ];
  for (const s of sugg) out.push(`- ${s}`);
  out.push('');
  out.push(`### Confidence: **${confidence}**`);
  if (degraded) out.push('\n> Model call unavailable; review built from the deterministic pass only.');
  out.push('');
  out.push('<sub>Generated by claude-review</sub>');
  return out.join('\n');
}

function buildPrompt(diff, risks, stats) {
  return [
    'You are reviewing a pull request. Return STRICT JSON, no prose outside it:',
    '{"summary": "2-3 sentences", "risks": ["..."], "suggestions": ["..."]}',
    '',
    `Diff size: ${stats.files} files, +${stats.added}/-${stats.removed}.`,
    'Deterministic findings already found (do not repeat them verbatim, add what they miss):',
    risks.map((r) => '- ' + r.id + ': ' + r.why).join('\n') || '- none',
    '',
    'Diff:',
    diff.slice(0, 30000),
  ].join('\n');
}

// ---------- main ----------
async function main() {
  const args = parseArgs(process.argv);
  let diff = '';
  let meta = 'local diff';

  if (args.diff) {
    diff = fs.readFileSync(args.diff, 'utf8');
    meta = args.diff;
  } else if (args.pr) {
    const parsed = splitPrUrl(args.pr) || (args.repo ? { owner: args.repo.split('/')[0], repo: args.repo.split('/')[1], number: args.pr } : null);
    if (!parsed) {
      console.error('need --pr as a github PR url, or --pr <number> --repo owner/name');
      process.exit(2);
    }
    meta = `${parsed.owner}/${parsed.repo}#${parsed.number}`;
    const url = `https://patch-diff.githubusercontent.com/raw/${parsed.owner}/${parsed.repo}/pull/${parsed.number}.diff`;
    diff = await new Promise((resolve) => {
      https.get(url, { timeout: 45000 }, (res) => {
        let d = '';
        res.on('data', (c) => (d += c));
        res.on('end', () => resolve(d));
      }).on('error', () => resolve(''));
    });
    if (!diff) {
      console.error('could not fetch diff for ' + meta);
      process.exit(3);
    }
  } else {
    console.error('usage: claude-review --pr <url|number> [--repo owner/name] [--diff path] [--post]');
    process.exit(2);
  }

  const s = stats(diff);
  const risks = scanDiff(diff);
  const key = process.env.ANTHROPIC_API_KEY;
  let prose = null;
  let degraded = true;

  if (key) {
    const raw = await callClaude(buildPrompt(diff, risks, s), key, args.model);
    if (raw) {
      try {
        const cleaned = raw.replace(/^\s*```(json)?/i, '').replace(/```\s*$/, '');
        prose = JSON.parse(cleaned);
        degraded = false;
      } catch {
        prose = null;
      }
    }
  }

  const review = assemble({ meta, stats: s, risks, prose, degraded });
  process.stdout.write(review + '\n');

  if (args.post && process.env.GITHUB_TOKEN) {
    console.error('(--post is a stub in this bounty submission: posting is done by the workflow YAML)');
  }
}

main().catch((e) => {
  console.error('claude-review failed:', e.message);
  process.exit(1);
});
