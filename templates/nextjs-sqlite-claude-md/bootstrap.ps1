# PowerShell 7. Run from the template folder with a new project name.
param(
  [Parameter(Mandatory = $true)]
  [ValidatePattern('^[a-z0-9][a-z0-9_-]*$', Options = 'None')]
  [string]$ProjectName,
  [string]$TargetDir = "."
)

$ErrorActionPreference = "Stop"
$TargetDir = (Resolve-Path -LiteralPath $TargetDir).ProviderPath
$ProjectDir = Join-Path $TargetDir $ProjectName
if (Test-Path -LiteralPath $ProjectDir) { throw "Target already exists: $ProjectDir" }
if ($env:DATABASE_PATH -or ($env:NODE_ENV -and $env:NODE_ENV -ne 'development')) {
  throw "Use a clean development shell without DATABASE_PATH"
}
node -e "process.exit(process.versions.node.split('.')[0] === '24' ? 0 : 1)"
if ($LASTEXITCODE -ne 0) { throw "Node 24.x required" }

Push-Location -LiteralPath $TargetDir
try {
  npx --yes create-next-app@15 $ProjectName --typescript --tailwind --eslint --app --no-src-dir --import-alias "@/*" --use-npm --yes --disable-git
  if ($LASTEXITCODE -ne 0) { throw "create-next-app failed" }
  Set-Location -LiteralPath $ProjectDir

  npm install better-sqlite3@13 zod@4 "@next/env@15"
  if ($LASTEXITCODE -ne 0) { throw "Runtime dependency install failed" }
  npm install -D vitest@5 "@types/better-sqlite3@9" "@types/node@24"
  if ($LASTEXITCODE -ne 0) { throw "Dev dependency install failed" }

  Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'CLAUDE.md') -Destination .
  foreach ($folder in 'lib', 'scripts', 'migrations', 'tests') {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot "reference/$folder") -Destination . -Recurse
  }
  npm pkg set "type=module" "engines.node=24.x" "scripts.db:migrate=node scripts/migrate.mjs" `
    "scripts.db:seed=node scripts/seed.mjs" "scripts.typecheck=tsc --noEmit" `
    "scripts.test=vitest run" "scripts.test:watch=vitest"
  if ($LASTEXITCODE -ne 0) { throw "npm pkg set failed" }
  Add-Content -LiteralPath .gitignore -Value "`n# SQLite data and sidecars`ndata/`n*.db`n*.db-*"

  npm run db:migrate
  if ($LASTEXITCODE -ne 0) { throw "Migration failed" }
  npm run db:seed "--" --demo
  if ($LASTEXITCODE -ne 0) { throw "Seed failed" }
  npm run typecheck
  if ($LASTEXITCODE -ne 0) { throw "Typecheck failed" }
  npm test
  if ($LASTEXITCODE -ne 0) { throw "Tests failed" }

  Write-Host "Set-Location -LiteralPath '$($ProjectDir.Replace("'","''"))'"
  Write-Host "npm run dev"
} finally {
  Pop-Location
}
