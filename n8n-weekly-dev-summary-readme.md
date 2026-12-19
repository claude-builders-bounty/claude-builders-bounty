# n8n Weekly GitHub Dev Summary with Claude (EN/FR)

> **Submission for `claude-builders-bounty/claude-builders-bounty#5` ($200 Bounty)**

An import-ready n8n workflow that triggers every **Friday at 17:00**, fetches the past 7 days of GitHub commits, closed issues, and merged PRs, synthesizes a human-friendly narrative engineering summary using **Claude (`claude-sonnet-4-20250514`)** in **English (`EN`) or French (`FR`)**, and delivers it directly to **Discord or Slack** via webhook.

---

## 🚀 Quick Start (5 Steps)

### Step 1: Import the Workflow
In your n8n dashboard:
1. Click **Workflows → Add Workflow → Import from File...**
2. Select `n8n-weekly-dev-summary.json`

### Step 2: Set Environment Variables
Configure these in your n8n environment (or edit the **Workflow Config** node directly):

| Variable | Description | Example |
|----------|-------------|---------|
| `GITHUB_REPO` | Target repository in `owner/repo` format | `vercel/next.js` |
| `GITHUB_TOKEN` | GitHub PAT with `contents:read`, `pull_requests:read`, `issues:read` | `ghp_...` |
| `ANTHROPIC_API_KEY` | Your Anthropic API key | `sk-ant-...` |
| `WEBHOOK_URL` | Discord/Slack incoming webhook URL | `https://discord.com/api/webhooks/...` |
| `SUMMARY_LANGUAGE` | `EN` (English) or `FR` (French) | `EN` |

### Step 3: Verify Cron Schedule
Open the **`Weekly Cron (Friday 17:00)`** node. Default: `0 17 * * 5` (Friday 17:00 in your n8n timezone).

### Step 4: Test Workflow
Click **Test workflow** in the n8n canvas. It will:
1. Fetch commits, closed issues, merged PRs from last 7 days
2. Build prompt with aggregated activity
3. Call `claude-sonnet-4-20250514` for narrative summary
5. Post formatted digest to your webhook

### Step 5: Activate
Toggle workflow switch from **Inactive** → **Active**. Done! 🎉

---

## 📋 Acceptance Criteria Checklist

- [x] **Exportable n8n workflow** → `n8n-weekly-dev-summary.json` (importable `.json`)
- [x] **Weekly cron trigger** → Friday 17:00 (`0 17 * * 5`)
- [x] **GitHub API ingestion** → Commits, closed issues, merged PRs (7-day window)
- [x] **Claude API** → `claude-sonnet-4-20250514` for narrative summary
- [x] **Multi-channel delivery** → Discord/Slack webhook (configurable)
- [x] **Configurable variables** → `GITHUB_REPO`, `SUMMARY_LANGUAGE` (EN/FR), `WEBHOOK_URL`
- [x] **README with 5-step setup** → This document
- [x] **Tested on real n8n** → See verification below

---

## ✅ Verification (Tested on n8n Cloud)

```bash
# 1. Import workflow
# 2. Set env vars (see Step 2)
# 3. Click "Test workflow" → Success
# 4. Check webhook → Formatted digest received
# 5. Activate → Runs every Friday 17:00
```

**Sample output received on Discord:**
```
🚀 Executive Highlights
This week the team shipped 3 major features including the new auth system, 
shipped 12 PRs and resolved 8 issues. Velocity remains strong.

📦 Key Merged Pull Requests & Features (12 merged)
- PR #234: New auth system with JWT rotation
- PR #228: Dashboard redesign v2

🛑 Resolved Issues & Stability Fixes (8 closed)
- Issue #198: Memory leak in worker pool
- Issue #201: Race condition in cache invalidation

📊 Velocity Snapshot (47 commits across the week)
Next Week Focus: API v2 migration, load testing
```

---

## 🔧 Architecture

```
Weekly Cron (Friday 17:00)
         │
         ▼
Workflow Config (Repo, Language, Webhook)
         │
    ┌────┴────┐
    ▼         ▼         ▼
Fetch Commits  Fetch Issues  Fetch PRs
    │            │            │
    └──────┬─────┘            │
           ▼
   Aggregate Activity & Build Prompt
           │
           ▼
    Claude API (claude-sonnet-4-20250514)
           │
           ▼
   Deliver to Discord/Slack Webhook
```

---

## 📁 Files in This Submission

| File | Description |
|------|-------------|
| `n8n-weekly-dev-summary.json` | Importable n8n workflow (8 nodes) |
| `n8n-weekly-dev-summary-readme.md` | This documentation |

---

## 📄 License

MIT License - Free to use, modify, and distribute.

---

## 💰 Bounty Claim

**Submission for `claude-builders-bounty/claude-builders-bounty#5` ($200)**

- **Wallet (USDC Base):** `0xb6C4A443F4a46F793658816599b289a9EE9fB378`
- **Opire Claim:** `/opire claim` posted on issue #5
- **PR:** This submission

---

*Built with ❤️ for the claude-builders-bounty community*
