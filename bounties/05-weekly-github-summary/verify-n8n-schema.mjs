import { createRequire } from 'node:module';
import { readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { createHash } from 'node:crypto';
import assert from 'node:assert/strict';

// Optional compatibility check against a separately installed n8n-nodes-base.
// This does not install n8n or make any requests.
const root = resolve(process.argv[2] ?? '../n8n-runtime/node_modules/n8n-nodes-base');
const require = createRequire(import.meta.url);
const load = file => require(resolve(root, `dist/nodes/${file}`));
const workflow = JSON.parse(readFileSync(new URL('./weekly-github-summary.json', import.meta.url)));
const sources = [
  ['code', 'Code/Code.node.js', module => new module.Code().description],
  ['manualTrigger', 'ManualTrigger/ManualTrigger.node.js', module => new module.ManualTrigger().description],
  ['scheduleTrigger', 'Schedule/ScheduleTrigger.node.js', module => new module.ScheduleTrigger().description],
  ['httpRequest', 'HttpRequest/V3/HttpRequestV3.node.js', module => new module.HttpRequestV3({}).description],
  ['emailSend', 'EmailSend/v2/EmailSendV2.node.js', module => module.versionDescription],
];
const descriptions = new Map(sources.map(([type, file, select]) => [type, select(load(file))]));
function checkValues(values, properties, path) {
  for (const [key, value] of Object.entries(values)) {
    const property = properties.find(entry => entry.name === key);
    assert.ok(property, `${path}.${key} is not in the installed node schema`);
    if (typeof value === 'string' && value.startsWith('=')) continue;
    if (property.type === 'collection') checkValues(value, property.options, `${path}.${key}`);
    if (property.type === 'fixedCollection') {
      for (const [group, entries] of Object.entries(value)) {
        const groupProperty = property.options.find(entry => entry.name === group);
        assert.ok(groupProperty, `${path}.${key}.${group} group is not in the installed schema`);
        for (const entry of Array.isArray(entries) ? entries : [entries]) checkValues(entry, groupProperty.values, `${path}.${key}.${group}`);
      }
    }
    if (property.type === 'options' && Array.isArray(property.options)) {
      assert.ok(property.options.some(option => option.value === value), `${path}.${key} option ${JSON.stringify(value)} is not in the installed schema`);
    }
  }
}
for (const node of workflow.nodes) {
  const type = node.type.split('.').at(-1);
  const description = descriptions.get(type);
  assert.ok(description, `Unknown node ${type}`);
  assert.ok([].concat(description.version).includes(node.typeVersion), `${type} version ${node.typeVersion} is not installed`);
  checkValues(node.parameters, description.properties ?? [], node.name);
}
const packageJson = JSON.parse(readFileSync(resolve(root, 'package.json')));
const report = {
  checkedAt: new Date().toISOString(),
  n8nNodesBaseVersion: packageJson.version,
  nodeCount: workflow.nodes.length,
  result: 'All node versions and parameter keys/options match the installed node descriptions.',
  workflowSha256: createHash('sha256').update(readFileSync(new URL('./weekly-github-summary.json', import.meta.url))).digest('hex'),
  sources: sources.map(([type, file]) => ({ type, source: `n8n-nodes-base/dist/nodes/${file}`, sha256: createHash('sha256').update(readFileSync(resolve(root, `dist/nodes/${file}`))).digest('hex') })),
};
writeFileSync(new URL('./evidence/schema-validation.json', import.meta.url), `${JSON.stringify(report, null, 2)}\n`);
console.log(JSON.stringify(report, null, 2));
