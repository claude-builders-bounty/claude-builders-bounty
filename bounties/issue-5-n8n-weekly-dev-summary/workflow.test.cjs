// Run with node --test workflow.test.cjs. No network access or credentials needed.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const workflow = require('./workflow.json');
const nodes = new Map(workflow.nodes.map(node => [node.name, node]));

// Exercise the JavaScript embedded in the export with n8n-style input items.
function run(name, input, upstream = {}) {
  const items = rows => ({
    first: () => ({ json: rows[0] }),
    all: () => rows.map(json => ({ json })),
  });
  const execute = new Function('$input', '$', nodes.get(name).parameters.jsCode);
  return execute(items(input), key => items(upstream[key])).map(item => item.json);
}

const config = { repository: 'demo/example', language: 'FR', model: 'claude-sonnet-4-20250514' };
const trigger = { 'Friday 17 UTC': [{ timestamp: '2026-03-13T17:00:04Z' }] };
const [week] = run('Week in UTC', [config], trigger);
const context = { 'Week in UTC': [week] };
const count = (commits, issues) => run('Count weekly activity', issues,
  { ...context, 'GitHub commits': commits })[0];
const format = (activity, response) => run('Format for Discord', [response],
  { ...context, 'Count weekly activity': [activity] });

test('all executable nodes are reachable, and the quiet branch bypasses Claude', () => {
  assert.equal(nodes.size, workflow.nodes.length);
  assert.equal(new Set(workflow.nodes.map(n => n.id)).size, nodes.size);
  assert.equal(workflow.settings.timezone, 'UTC');
  assert.equal(nodes.get('Friday 17 UTC').parameters.rule.interval[0].expression, '0 17 * * 5');
  const reached = new Set();
  function visit(name) {
    if (reached.has(name)) return;
    reached.add(name);
    assert.ok(nodes.has(name), name);
    for (const edge of workflow.connections[name]?.main.flat() || []) visit(edge.node);
  }
  visit('Friday 17 UTC');
  for (const n of nodes.values()) {
    assert.ok(n.typeVersion && n.position.length === 2);
    if (!n.type.endsWith('.stickyNote')) assert.ok(reached.has(n.name), n.name);
  }
  assert.equal(workflow.connections['Quiet week?'].main[0][0].node, 'Format for Discord');
});

test('GitHub pages use a half-open week and exclude unmerged PRs and stale closures', () => {
  assert.equal(week.since, '2026-03-06T17:00:00.000Z');
  assert.equal(week.until, '2026-03-13T17:00:00.000Z');
  const commit = date => ({ sha: date, commit: { committer: { date }, message: 'Fix parsing\nDetails' } });
  const row = { title: 'Parsing', closed_at: week.since };
  const { activity } = count([
    { body: [commit(week.since)], headers: { link: 'rel="next"' } },
    { body: [commit(week.since), commit(week.until)] },
  ], [{ body: [
    { ...row, number: 1 },
    { ...row, number: 2, closed_at: week.querySince },
    { ...row, number: 3, pull_request: { merged_at: null } },
    { ...row, number: 4, pull_request: { merged_at: week.since } },
    { ...row, number: 5, pull_request: { merged_at: week.until } },
  ] }]);
  assert.equal(activity.commits.total, 1);
  assert.equal(activity.commits.examples[0].title, 'Fix parsing');
  assert.deepEqual(activity.closedIssues.examples.map(i => i.id), ['#1']);
  assert.deepEqual(activity.mergedPRs.examples.map(i => i.id), ['#4']);
  const [request] = run('Build narrative prompt', [{ activity }], context);
  assert.equal(request.model, config.model);
  assert.match(request.system, /French/);
  assert.deepEqual(JSON.parse(request.messages[0].content), activity);
});

test('incomplete pagination stops reporting, empty arrays produce a French quiet week', () => {
  assert.throws(() => count([{ body: [], headers: { link: 'rel="next"' } }], []), /pagination/);
  const empty = count([{ body: [] }], [{ body: [] }]);
  assert.equal(empty.quietWeek, true);
  assert.match(format(empty)[0].content, /Semaine calme/);
});

test('cap prompt samples, reject truncated output and preserve Unicode across messages', () => {
  const body = Array.from({ length: 60 }, (_, number) => ({ number, title: 'Fix', closed_at: week.since }));
  const result = count([{ body: [] }], [{ body }]);
  assert.equal(result.activity.closedIssues.total, 60);
  assert.equal(result.activity.closedIssues.examples.length, 40);
  const text = '@everyone ' + '🚀'.repeat(2100);
  const content = [{ type: 'text', text }];
  assert.throws(() => format(result, { content, stop_reason: 'max_tokens' }), /finish/);
  const parts = format(result, { content, stop_reason: 'end_turn' });
  assert.ok(parts.length > 1);
  for (const part of parts) {
    assert.ok(part.content.length <= 2000);
    assert.doesNotMatch(part.content, /@everyone|[\uD800-\uDFFF]/u);
  }
  assert.equal(parts.map(p => p.content).join('').match(/🚀/gu).length, 2100);
});
