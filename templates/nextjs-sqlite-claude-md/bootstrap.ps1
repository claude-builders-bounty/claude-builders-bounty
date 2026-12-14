<#
.SYNOPSIS
  Bootstraps a greenfield Next.js 15 + SQLite SaaS project that follows
  templates/nextjs-sqlite-claude-md/CLAUDE.md, then verifies it.

.EXAMPLE
  .\bootstrap.ps1 -ProjectName my-saas -TargetDir .
#>
param(
  [Parameter(Mandatory = $true)][string]$ProjectName,
  [string]$TargetDir = "."
)

$ErrorActionPreference = "Stop"
$TemplateDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RefDir = Join-Path $TemplateDir "reference"
$ProjectDir = Join-Path $TargetDir $ProjectName

Write-Host "==> 1/6 create-next-app@15 ($ProjectName)"
Push-Location $TargetDir
try {
  npx --yes create-next-app@15 $ProjectName --typescript --tailwind --eslint --app --no-src-dir --import-alias "@/*" --use-npm --yes
  if ($LASTEXITCODE -ne 0) { throw "create-next-app failed" }

  Set-Location $ProjectDir

  Write-Host "==> 2/6 install runtime + test dependencies"
  npm install better-sqlite3 zod
  if ($LASTEXITCODE -ne 0) { throw "npm install (deps) failed" }
  npm install -D vitest @types/better-sqlite3 "@types/node@^22"
  if ($LASTEXITCODE -ne 0) { throw "npm install (dev deps) failed" }

  Write-Host "==> 3/6 copy reference implementation + CLAUDE.md"
  Copy-Item (Join-Path $TemplateDir "CLAUDE.md") "CLAUDE.md"
  New-Item -ItemType Directory -Force -Path "lib/db/queries", "scripts", "migrations", "tests" | Out-Null
  Copy-Item (Join-Path $RefDir "lib/db/index.ts") "lib/db/index.ts"
  Copy-Item (Join-Path $RefDir "lib/env.ts") "lib/env.ts"
  Copy-Item (Join-Path $RefDir "lib/queries/projects.ts") "lib/queries/projects.ts"
  Copy-Item (Join-Path $RefDir "scripts/migrate.mjs") "scripts/migrate.mjs"
  Copy-Item (Join-Path $RefDir "scripts/migrate.d.mts") "scripts/migrate.d.mts"
  Copy-Item (Join-Path $RefDir "scripts/seed.mjs") "scripts/seed.mjs"
  Copy-Item (Join-Path $RefDir "migrations/0001_init.sql") "migrations/0001_init.sql"
  Copy-Item (Join-Path $RefDir "tests/migrate.test.ts") "tests/migrate.test.ts"

  Write-Host "==> 4/6 wire npm scripts + .gitignore"
  npm pkg set "scripts.db:migrate"="node scripts/migrate.mjs"
  npm pkg set "scripts.db:reset"="node scripts/migrate.mjs --reset"
  npm pkg set "scripts.db:seed"="node scripts/seed.mjs"
  npm pkg set "scripts.typecheck"="tsc --noEmit"
  npm pkg set "scripts.test"="vitest run"
  npm pkg set "scripts.test:watch"="vitest"
  Add-Content -Path ".gitignore" -Value "`n# SQLite database (state, not code)`ndata/"

  Write-Host "==> 5/6 migrate a fresh database"
  npm run db:migrate
  if ($LASTEXITCODE -ne 0) { throw "db:migrate failed" }
  npm run db:seed
  if ($LASTEXITCODE -ne 0) { throw "db:seed failed" }

  Write-Host "==> 6/6 verify: typecheck + tests"
  npm run typecheck
  if ($LASTEXITCODE -ne 0) { throw "typecheck failed" }
  npm test
  if ($LASTEXITCODE -ne 0) { throw "tests failed" }

  Write-Host ""
  Write-Host "Done. Next steps:"
  Write-Host "  cd $ProjectDir"
  Write-Host "  npm run dev        # http://localhost:3000"
  Write-Host "  claude             # CLAUDE.md is loaded automatically"
}
finally {
  Pop-Location
}
