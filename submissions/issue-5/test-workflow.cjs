// Runs the exported workflow through a disposable n8n CLI using local HTTP mocks.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const http = require('node:http');
const { spawn } = require('node:child_process');
const source = require('./weekly-summary.json');
const cli = process.env.N8N_CLI || path.resolve(__dirname, '../../work/mo71-n8n-runtime/node_modules/n8n/bin/n8n');
const tmp = process.env.MO71_KEEP_DIR || fs.mkdtempSync(path.join(os.tmpdir(), 'mo71-n8n-'));
fs.mkdirSync(tmp, { recursive: true });
let scenario = 'normal';
let calls = [];
const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://127.0.0.1:18771');
  let body = '';
  for await (const chunk of req) body += chunk;
  calls.push({ path: url.pathname, body: body ? JSON.parse(body) : null });
  const send = (status, data) => {
    res.writeHead(status, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify(data));
  };
  if (scenario === 'failure' && url.pathname.startsWith('/search/')) return send(503, { message: 'fixture outage' });
  if (url.pathname.startsWith('/search/')) {
    const query = url.searchParams.get('q') || '';
    const kind = url.pathname.endsWith('/commits') ? 'commits' : query.includes('is:pr') ? 'pulls' : 'issues';
    const count = scenario === 'empty' ? 0 : scenario === 'pagination' && kind === 'commits' ? 101 : 1;
    const per = Number(url.searchParams.get('per_page') || 100);
    const page = Number(url.searchParams.get('page') || 1);
    const first = (page - 1) * per;
    const items = Array.from({ length: Math.max(0, Math.min(per, count - first)) }, (_, i) => {
      const id = first + i + 1;
      const date = new Date(Date.now() - 86400000).toISOString();
      return kind === 'commits'
        ? { sha: 'sha' + id, commit: { message: 'Commit ' + id, committer: { date } }, html_url: 'https://github.com/example/commit/' + id }
        : { id, title: kind + ' ' + id, closed_at: date, pull_request: kind === 'pulls' ? { merged_at: date } : undefined, html_url: 'https://github.com/example/issues/' + id };
    });
    return send(200, { total_count: count, incomplete_results: false, items });
  }
  if (url.pathname === '/messages') {
    assert.equal(req.method, 'POST');
    const request = JSON.parse(body);
    assert.equal(request.model, 'claude-sonnet-4-20250514');
    assert.ok(request.messages[0].content.includes('sampleLimitPerKind'));
    return send(200, { stop_reason: 'end_turn', content: [{ type: 'text', text: 'Weekly summary fixture (' + scenario + ')' }] });
  }
  if (url.pathname === '/slack') {
    assert.equal(JSON.parse(body).text, 'Weekly summary fixture (' + scenario + ')');
    res.writeHead(200, { 'Content-Type': 'text/plain' });
    return res.end('ok');
  }
  return send(404, { message: 'unknown fixture route' });
});

function fixtureWorkflow() {
  const workflow = structuredClone(source);
  workflow.id = 'Mo71Fixture00001';
  for (const node of workflow.nodes) {
    if (node.type.endsWith('.code')) {
      if (process.env.MO71_LIVE_GITHUB) {
        node.parameters.jsCode = node.parameters.jsCode.replace("repo: 'octocat/Hello-World'", "repo: 'nodejs/undici'");
      } else {
        node.parameters.jsCode = node.parameters.jsCode.replaceAll('https://api.github.com', 'http://127.0.0.1:18771');
      }
    }
    if (node.name === 'Claude narrative' || node.name === 'Send Slack message') {
      node.parameters.url = 'http://127.0.0.1:18771/' + (node.name === 'Claude narrative' ? 'messages' : 'slack');
      delete node.parameters.authentication;
      delete node.parameters.genericAuthType;
    }
  }
  return workflow;
}
async function runCli(args) {
  return await new Promise((resolve, reject) => {
    const child = spawn(process.execPath, [cli, ...args], {
      env: { ...process.env, N8N_USER_FOLDER: tmp, N8N_DIAGNOSTICS_ENABLED: 'false',
        N8N_VERSION_NOTIFICATIONS_ENABLED: 'false', N8N_TEMPLATES_ENABLED: 'false',
        N8N_RUNNERS_ENABLED: 'false' },
      windowsHide: true,
    });
    let output = '';
    child.stdout.on('data', b => output += b);
    child.stderr.on('data', b => output += b);
    child.on('error', reject);
    child.on('close', code => resolve({ code, output }));
  });
}
async function execute() {
  const file = path.join(tmp, 'fixture.json');
  fs.writeFileSync(file, JSON.stringify(fixtureWorkflow()));
  const imported = await runCli(['import:workflow', '--input=' + file]);
  if (imported.code !== 0) throw new Error('Import failed: ' + imported.output.slice(-3000));
  return await runCli(['execute', '--id=Mo71Fixture00001', '--rawOutput']);
}
(async () => {
  await new Promise((resolve, reject) => server.listen(18771, '127.0.0.1', resolve).once('error', reject));
  try {
    for (scenario of (process.env.MO71_LIVE_GITHUB ? ['live-github'] : process.env.MO71_KEEP_DIR ? ['normal'] : ['normal', 'empty', 'pagination', 'failure'])) {
      calls = [];
      const result = await execute();
      const delivered = calls.filter(c => c.path === '/slack').length;
      const modelCalls = calls.filter(c => c.path === '/messages');
      if (scenario === 'failure') {
        assert.notEqual(result.code, 0, result.output.slice(-3000));
        assert.equal(delivered, 0);
        assert.equal(modelCalls.length, 0);
      } else {
        assert.equal(result.code, 0, result.output.slice(-3000));
        assert.equal(delivered, 1, result.output.slice(-3000));
        const data = JSON.parse(modelCalls[0].body.messages[0].content);
        if (scenario === 'live-github') {
          assert.equal(data.repo, 'nodejs/undici');
          for (const count of Object.values(data.counts)) assert.ok(Number.isInteger(count) && count >= 0);
          console.log(JSON.stringify({ liveGithubCounts: data.counts }));
        } else {
          assert.equal(data.counts.commits, scenario === 'empty' ? 0 : scenario === 'pagination' ? 101 : 1);
          assert.equal(data.counts.issues, scenario === 'empty' ? 0 : 1);
          assert.equal(data.counts.pulls, scenario === 'empty' ? 0 : 1);
        }
      }
      console.log(JSON.stringify({ scenario, exit: result.code, requests: calls.length, delivered, result: 'PASS' }));
    }
  } finally {
    server.close();
    if (!process.env.MO71_KEEP_DIR) fs.rmSync(tmp, { recursive: true, force: true });
  }
})().catch(error => { console.error(error); server.close(); process.exitCode = 1; });
