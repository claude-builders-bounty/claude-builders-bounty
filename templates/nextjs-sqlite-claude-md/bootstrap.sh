#!/usr/bin/env bash
# Bootstraps a greenfield Next.js 15 + SQLite SaaS project that follows
# templates/nextjs-sqlite-claude-md/CLAUDE.md, then verifies it.
#
# Usage: ./bootstrap.sh <project-name> [target-dir]
set -euo pipefail

PROJECT_NAME="${1:?usage: ./bootstrap.sh <project-name> [target-dir]}"
TARGET_DIR="${2:-.}"
TEMPLATE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REF_DIR="$TEMPLATE_DIR/reference"
PROJECT_DIR="$TARGET_DIR/$PROJECT_NAME"

echo "==> 1/6 create-next-app@15 ($PROJECT_NAME)"
(cd "$TARGET_DIR" && npx --yes create-next-app@15 "$PROJECT_NAME" \
  --typescript --tailwind --eslint --app --no-src-dir --import-alias "@/*" --use-npm --yes)

cd "$PROJECT_DIR"

echo "==> 2/6 install runtime + test dependencies"
npm install better-sqlite3 zod
npm install -D vitest @types/better-sqlite3 "@types/node@^22"

echo "==> 3/6 copy reference implementation + CLAUDE.md"
cp "$TEMPLATE_DIR/CLAUDE.md" CLAUDE.md
mkdir -p lib/db/queries scripts migrations tests
cp "$REF_DIR/lib/db/index.ts" lib/db/index.ts
cp "$REF_DIR/lib/env.ts" lib/env.ts
cp "$REF_DIR/lib/queries/projects.ts" lib/queries/projects.ts
cp "$REF_DIR/scripts/migrate.mjs" scripts/migrate.mjs
cp "$REF_DIR/scripts/migrate.d.mts" scripts/migrate.d.mts
cp "$REF_DIR/scripts/seed.mjs" scripts/seed.mjs
cp "$REF_DIR/migrations/0001_init.sql" migrations/0001_init.sql
cp "$REF_DIR/tests/migrate.test.ts" tests/migrate.test.ts

echo "==> 4/6 wire npm scripts + .gitignore"
npm pkg set "scripts.db:migrate"="node scripts/migrate.mjs"
npm pkg set "scripts.db:reset"="node scripts/migrate.mjs --reset"
npm pkg set "scripts.db:seed"="node scripts/seed.mjs"
npm pkg set "scripts.typecheck"="tsc --noEmit"
npm pkg set "scripts.test"="vitest run"
npm pkg set "scripts.test:watch"="vitest"
printf '\n# SQLite database (state, not code)\ndata/\n' >> .gitignore

echo "==> 5/6 migrate a fresh database"
npm run db:migrate
npm run db:seed

echo "==> 6/6 verify: typecheck + tests"
npm run typecheck
npm test

echo
echo "Done. Next steps:"
echo "  cd $PROJECT_NAME"
echo "  npm run dev        # http://localhost:3000"
echo "  claude             # CLAUDE.md is loaded automatically"