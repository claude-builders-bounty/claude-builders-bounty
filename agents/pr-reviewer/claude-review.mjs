#!/usr/bin/env node
/**
 * claude-review — review a GitHub pull request with Claude and post one
 * structured, updatable comment.
 *
 * Usage:
 *   ANTHROPIC_API_KEY=... GITHUB_TOKEN=... \
 *     node claude-review.mjs --repo owner/name --pr 123 [--dry-run]
 *
 * Env: ANTHROPIC_API_KEY (required), GITHUB_TOKEN (required unless --dry-run
 * with a public repo), CLAUDE_MODEL (default claude-sonnet-4-5),
 * MAX_DIFF_CHARS (default 60000).
 * Node >= 18, zero dependencies.
 */
import process from "node:process";

const MARKER = "<!-- claude-pr-reviewer -->";
const args = process.argv.slice(2);
const opt = (name, fallback = undefined) => {
  const i = args.indexOf(`--${name}`);
  return i >= 0 ? args[i + 1] : fallback;
};
const repo = opt("repo", process.env.GITHUB_REPOSITORY);
const prNumber = opt("pr", process.env.PR_NUMBER);
const dryRun = args.includes("--dry-run");
const model = opt("model", process.env.CLAUDE_MODEL || "claude-sonnet-4-5");
const maxDiff = Number(process.env.MAX_DIFF_CHARS || 60000);

if (!repo || !prNumber) {
  console.error("Usage: claude-review.mjs --repo owner/name --pr <number> [--dry-run]");
  process.exit(2);
}
if (!process.env.ANTHROPIC_API_KEY) {
  console.error("ANTHROPIC_API_KEY is required");
  process.exit(2);
}

const gh = async (path, init = {}) => {
  const res = await fetch(`https://api.github.com${path}`, {
    ...init,
    headers: {
      accept: "application/vnd.github+json",
      "x-github-api-version": "2022-11-28",
      ...(process.env.GITHUB_TOKEN
        ? { authorization: `Bearer ${process.env.GITHUB_TOKEN}` }
        : {}),
      ...(init.body ? { "content-type": "application/json" } : {}),
    },
  });
  if (!res.ok) throw new Error(`GitHub ${init.method || "GET"} ${path}: ${res.status} ${await res.text()}`);
  return res.json();
};

const SKIP = /(^|\/)(node_modules|dist|build|vendor)\/|\.(lock|min\.js|map|png|jpe?g|gif|svg|ico|pdf|zip)$/;

async function fetchPr() {
  const pr = await gh(`/repos/${repo}/pulls/${prNumber}`);
  const files = [];
  for (let page = 1; page <= 10; page++) {
    const batch = await gh(`/repos/${repo}/pulls/${prNumber}/files?per_page=100&page=${page}`);
    files.push(...batch);
    if (batch.length < 100) break;
  }
  return { pr, files };
}

function buildDiff(files) {
  let out = "";
  let truncated = 0;
  for (const f of files) {
    if (SKIP.test(f.filename) || !f.patch) { truncated++; continue; }
    const chunk = `\n### ${f.filename} (${f.status}, +${f.additions}/-${f.deletions})\n\`\`\`diff\n${f.patch}\n\`\`\`\n`;
    if (out.length + chunk.length > maxDiff) { truncated++; continue; }
    out += chunk;
  }
  if (truncated) out += `\n_(${truncated} file(s) omitted: binary, generated, or over the ${maxDiff}-char diff budget.)_\n`;
  return out || "_(no reviewable text diff)_";
}

const SYSTEM = `You are a senior code reviewer. Review ONLY the diff provided.
Be specific: cite file and line context. Do not invent code you cannot see.
Skip praise and style nitpicks unless they hide a bug. If there are no
findings in a category, write "None." under it.

Reply in exactly this markdown structure:

## Summary
<2-3 sentences: what this PR does and overall risk>

## 🔴 Blocking
<correctness, security, data-loss, or breaking-change issues; each as
"- **path** — problem, why it matters, suggested fix">

## 🟡 Should fix
<bugs-in-waiting, missing error handling, missing tests for new logic>

## 🔵 Nits
<optional improvements, max 3>

## Verdict
<one of: ✅ Approve / ⚠️ Approve with comments / ❌ Request changes> — <one line why>`;

async function review(pr, diff) {
  const res = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: {
      "content-type": "application/json",
      "x-api-key": process.env.ANTHROPIC_API_KEY,
      "anthropic-version": "2023-06-01",
    },
    body: JSON.stringify({
      model,
      max_tokens: 2048,
      system: SYSTEM,
      messages: [{
        role: "user",
        content: `PR #${pr.number}: ${pr.title}\nBase: ${pr.base.ref} ← Head: ${pr.head.ref}\n\nDescription:\n${(pr.body || "(none)").slice(0, 4000)}\n\nDiff:\n${diff}`,
      }],
    }),
  });
  if (!res.ok) throw new Error(`Anthropic API: ${res.status} ${await res.text()}`);
  const data = await res.json();
  return data.content.filter((b) => b.type === "text").map((b) => b.text).join("\n");
}

async function postComment(body) {
  // Update our previous comment instead of spamming a new one per push.
  const comments = await gh(`/repos/${repo}/issues/${prNumber}/comments?per_page=100`);
  const existing = comments.find((c) => c.body?.includes(MARKER));
  if (existing) {
    await gh(`/repos/${repo}/issues/comments/${existing.id}`, {
      method: "PATCH", body: JSON.stringify({ body }),
    });
    console.log(`Updated review comment ${existing.id}`);
  } else {
    const created = await gh(`/repos/${repo}/issues/${prNumber}/comments`, {
      method: "POST", body: JSON.stringify({ body }),
    });
    console.log(`Posted review comment ${created.id}`);
  }
}

const { pr, files } = await fetchPr();
const text = await review(pr, buildDiff(files));
const body = `${MARKER}\n# 🤖 Claude PR Review\n\n${text}\n\n---\n<sub>Generated by claude-review (${model}) for commit ${pr.head.sha.slice(0, 7)}. Advisory only — a human decides.</sub>`;
if (dryRun) console.log(body);
else await postComment(body);
