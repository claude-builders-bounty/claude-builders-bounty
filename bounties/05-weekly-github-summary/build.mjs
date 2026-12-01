import { writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import * as logic from './src/logic.mjs';

// This file builds a standalone n8n export. Runtime dependencies: none.
const path = fileURLToPath(new URL('./weekly-github-summary.json', import.meta.url));
const helpers = names => names.map(name => logic[name].toString()).join('\n\n');
const code = (names, body) => `${helpers(names)}\n\n${body}\n`;
const nodes = [];
const links = {};
function add(name, type, typeVersion, parameters, position, extra = {}) {
  const id = `weekly-summary-${nodes.length + 1}`;
  nodes.push({ parameters, id, name, type: `n8n-nodes-base.${type}`, typeVersion, position, ...extra });
}
function connect(from, to) {
  links[from] = { main: [[{ node: to, type: 'main', index: 0 }]] };
}
const githubHeaders = [
  { name: 'Accept', value: 'application/vnd.github+json' },
  { name: 'X-GitHub-Api-Version', value: '2022-11-28' },
  { name: 'User-Agent', value: 'n8n-weekly-github-summary' },
];
function githubParameters(kind, query) {
  const base = kind === 'commits' ? '$json.githubBase' : '$json.config.githubBase';
  const startExpression = "$('Configure').first().json.start";
  const completeBody = `if (!Array.isArray($response.body)) throw new Error('GitHub response must be a JSON array');\n${kind === 'pulls' ? `${logic.parseGitHubTimestamp.toString()}\n` : ''}const hasNext = ${logic.hasNextPage.toString()}($response.headers);\nreturn !hasNext || $response.body.length === 0${kind === 'pulls' ? ` || (${logic.isOlderPrPage.toString()})($response.body, ${startExpression})` : ''};`;
  return {
    method: 'GET',
    url: `={{ ${base} + '/${kind}' }}`,
    authentication: 'none',
    sendQuery: true,
    queryParameters: { parameters: [{ name: 'per_page', value: '100' }, ...query] },
    sendHeaders: true,
    headerParameters: { parameters: githubHeaders },
    options: {
      timeout: 30000,
      redirect: { redirect: { followRedirects: false } },
      response: { response: { fullResponse: true, responseFormat: 'json', neverError: false } },
      pagination: { pagination: {
        paginationMode: 'updateAParameterInEachRequest',
        parameters: { parameters: [{ type: 'qs', name: 'page', value: '={{ $pageCount + 1 }}' }] },
        paginationCompleteWhen: 'other',
        completeExpression: `={{ (() => { ${completeBody} })() }}`,
        limitPagesFetched: true,
        maxRequests: 100,
        requestInterval: 200,
      } },
    },
  };
}

add('Manual Test', 'manualTrigger', 1, {}, [0, 0]);
add('Friday 17:00', 'scheduleTrigger', 1.3,
  { rule: { interval: [{ field: 'cronExpression', expression: '0 0 17 * * 5' }] } },
  [0, 180],
  { notes: 'Every Friday at 17:00 Europe/Paris, set explicitly in Workflow Settings. Publish only after the manual test succeeds.', notesInFlow: true });
add('Configure', 'code', 2,
  { jsCode: code(['configure'], `// Edit only these non-secret settings. Store API keys/passwords in credentials.\nconst config = {\n  owner: 'YOUR_GITHUB_OWNER',\n  repo: 'YOUR_REPOSITORY',\n  fromEmail: '',\n  toEmail: '',\n  language: 'EN',\n  // The bounty requests this exact model; it retired June 15, 2026.\n  // Get approval for a supported replacement before claiming full compliance.\n  model: 'claude-sonnet-4-20250514',\n};\nconst end = $now;\nreturn [{ json: configure(config, end.minus({ weeks: 1 }).toUTC().toISO(), end.toUTC().toISO(), end.zoneName) }];`) },
  [250, 80],
  { notes: 'Set owner, repo, sender, recipient, and EN/FR here. No secrets. Exact bounty model is retired; see README.', notesInFlow: true });

const readRetry = { retryOnFail: true, maxTries: 3, waitBetweenTries: 2000 };
add('Fetch Commits', 'httpRequest', 4.2,
  githubParameters('commits', [
    { name: 'since', value: '={{ $json.sinceQuery }}' },
    { name: 'until', value: '={{ $json.end }}' },
  ]), [500, 80], readRetry);
add('Collect Commits', 'code', 2,
  { jsCode: code(['hasNextPage', 'parseGitHubTimestamp', 'isOlderPrPage', 'collectPages', 'normalizeRows'], `const config = $('Configure').first().json;\nconst pages = collectPages($input.all(), 'commits', config);\nreturn [{ json: { config, commits: normalizeRows(pages.rows, 'commits', config), pageCounts: { commits: pages.pages } } }];`) },
  [750, 80]);
add('Fetch Closed Issues', 'httpRequest', 4.2,
  githubParameters('issues', [
    { name: 'state', value: 'closed' },
    { name: 'sort', value: 'updated' },
    { name: 'direction', value: 'desc' },
    { name: 'since', value: '={{ $json.config.sinceQuery }}' },
  ]), [1000, 80], readRetry);
add('Collect Closed Issues', 'code', 2,
  { jsCode: code(['hasNextPage', 'parseGitHubTimestamp', 'isOlderPrPage', 'collectPages', 'normalizeRows'], `const previous = $('Collect Commits').first().json;\nconst pages = collectPages($input.all(), 'issues', previous.config);\nreturn [{ json: { ...previous, issues: normalizeRows(pages.rows, 'issues', previous.config), pageCounts: { ...previous.pageCounts, issues: pages.pages } } }];`) },
  [1250, 80]);
add('Fetch Merged PRs', 'httpRequest', 4.2,
  githubParameters('pulls', [
    { name: 'state', value: 'closed' },
    { name: 'sort', value: 'updated' },
    { name: 'direction', value: 'desc' },
  ]), [1500, 80], { ...readRetry, notes: 'Lists closed PRs sorted by update time for pagination, then filters on merged_at. Closed but unmerged PRs are excluded.', notesInFlow: true });
add('Prepare Claude Request', 'code', 2,
  { jsCode: code(['hasNextPage', 'parseGitHubTimestamp', 'isOlderPrPage', 'collectPages', 'normalizeRows', 'utf8Bytes', 'prepareRequest'], `const previous = $('Collect Closed Issues').first().json;\nconst pages = collectPages($input.all(), 'pulls', previous.config);\nconst pulls = normalizeRows(pages.rows, 'pulls', previous.config);\nreturn [{ json: prepareRequest(previous.config, previous.commits, previous.issues, pulls, { ...previous.pageCounts, pulls: pages.pages }) }];`) },
  [1750, 80]);
add('Claude Narrative', 'httpRequest', 4.2,
  {
    method: 'POST',
    url: 'https://api.anthropic.com/v1/messages',
    authentication: 'genericCredentialType',
    genericAuthType: 'httpHeaderAuth',
    sendHeaders: true,
    headerParameters: { parameters: [
      { name: 'anthropic-version', value: '2023-06-01' },
      { name: 'content-type', value: 'application/json' },
    ] },
    sendBody: true,
    specifyBody: 'json',
    jsonBody: '={{ $json.request }}',
    options: {
      timeout: 120000,
      redirect: { redirect: { followRedirects: false } },
      response: { response: { fullResponse: true, responseFormat: 'json', neverError: false } },
    },
  }, [1750, 330],
  { retryOnFail: true, maxTries: 3, waitBetweenTries: 3000,
    notes: 'Select an n8n Header Auth credential: name x-api-key, value your Anthropic API key. Exact requested model is retired; see README. Retries can incur another API charge.', notesInFlow: true });
add('Prepare Email', 'code', 2,
  { jsCode: code(['utf8Bytes', 'prepareEmail'], `const prepared = $('Prepare Claude Request').first().json;\nreturn [{ json: prepareEmail($input.first().json, prepared) }];`) },
  [1500, 330]);
add('Send Summary Email', 'emailSend', 2.1,
  {
    resource: 'email', operation: 'send',
    fromEmail: '={{ $json.fromEmail }}', toEmail: '={{ $json.toEmail }}',
    subject: '={{ $json.subject }}', emailFormat: 'text', text: '={{ $json.text }}',
    options: { appendAttribution: false, allowUnauthorizedCerts: false },
  }, [1250, 330],
  { notes: 'Select your SMTP credential. No automatic SMTP retries, to reduce duplicate deliveries. SMTP acceptance is not proof of inbox delivery.', notesInFlow: true });
add('Check SMTP Acceptance', 'code', 2,
  { jsCode: code(['verifySmtp'], `const email = $('Prepare Email').first().json;\nreturn [{ json: verifySmtp($input.first().json, email) }];`) },
  [1000, 330]);

connect('Manual Test', 'Configure');
connect('Friday 17:00', 'Configure');
const sequence = ['Configure', 'Fetch Commits', 'Collect Commits', 'Fetch Closed Issues', 'Collect Closed Issues', 'Fetch Merged PRs', 'Prepare Claude Request', 'Claude Narrative', 'Prepare Email', 'Send Summary Email', 'Check SMTP Acceptance'];
for (let index = 0; index < sequence.length - 1; index++) connect(sequence[index], sequence[index + 1]);

const workflow = {
  name: 'Weekly GitHub Narrative — Claude + Email',
  nodes,
  connections: links,
  settings: {
    executionOrder: 'v1', timezone: 'Europe/Paris', executionTimeout: 1800,
    saveDataErrorExecution: 'none', saveDataSuccessExecution: 'none', saveManualExecutions: false,
  },
  active: false,
  pinData: {},
  tags: [],
};
writeFileSync(path, `${JSON.stringify(workflow, null, 2)}\n`);
console.log(`Built ${path} (${nodes.length} nodes, no credentials or pinned data).`);
