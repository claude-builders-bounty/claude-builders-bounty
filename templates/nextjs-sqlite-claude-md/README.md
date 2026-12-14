# nextjs-sqlite-claude-md

Opinionated `CLAUDE.md` template for a SaaS project built with
**Next.js 15 (App Router)** and **SQLite (better-sqlite3)** — the deliverable
for bounty [#2](../../issues/2).

| File | What it is |
| --- | --- |
| [`CLAUDE.md`](./CLAUDE.md) | The template. Drop it at a project root as-is. Every rule carries its motivation. |
| [`reference/`](./reference/README.md) | Production-usable day-one files (DB singleton, env validation, migration runner, seed, example migration, tests) that make the documented commands work immediately. |
| [`bootstrap.ps1`](./bootstrap.ps1) / [`bootstrap.sh`](./bootstrap.sh) | One-command scaffolding of a greenfield project that follows the template, ending with migrate + typecheck + tests green. |
| [`evidence/verification.md`](./evidence/verification.md) | Commands actually executed against a fresh `create-next-app@15` project, with results — including the Claude Code context test transcript. |

## Quick start

```powershell
# from this folder
.\bootstrap.ps1 -ProjectName my-saas -TargetDir .
cd my-saas
npm run dev
```
