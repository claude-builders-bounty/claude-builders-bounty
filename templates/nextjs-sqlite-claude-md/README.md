# Next.js 15 + SQLite SaaS template

[CLAUDE.md](./CLAUDE.md) is the project guide for [bounty #2](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/2).
The [reference files](./reference/README.md) include a users/projects schema,
session-scoped queries and migration tests. Supply your own authentication
before exposing private data. The scaffold has no login or billing UI.

## Quick start

Use Node 24.x with npm. Run **one** of these alternatives from this folder
in a development shell with `DATABASE_PATH` unset. The optional target
parent must exist and the project directory must be new. For a standalone
project, choose a parent outside this repository.

PowerShell 7 on Windows:

```powershell
.\bootstrap.ps1 -ProjectName my-saas -TargetDir .
Set-Location my-saas
npm run dev
```

Bash on macOS, Linux or Git Bash:

```bash
./bootstrap.sh my-saas .
cd my-saas
npm run dev
```

Both scripts scaffold a Next 15 App Router app without initializing Git,
install the dependencies, copy the guide and reference directories,
configure npm scripts, migrate and seed `data/app.db`, then run typecheck
and tests. Run `npm run lint` and `npm run build` before handing off changes.
A build of the default Next scaffold may need access to Google Fonts.

Existing project directories are refused, including partially created ones.
If setup fails, inspect the output and retry with a new project name.
For manual setup, follow the [file map](./reference/README.md).
See [verification](./evidence/verification.md) for the recorded runs.
