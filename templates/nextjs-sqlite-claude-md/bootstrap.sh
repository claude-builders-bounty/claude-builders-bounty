#!/usr/bin/env bash
set -euo pipefail

name="${1:?usage: ./bootstrap.sh <project-name> [target-dir]}"
[[ $name =~ ^[a-z0-9][a-z0-9_-]*$ ]] || { echo "Invalid project name" >&2; exit 1; }
target="$(cd -- "${2:-.}" && pwd -P)"
template="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
project="$target/$name"
if [[ -e "$project" || -L "$project" ]]; then
  echo "Target already exists: $project" >&2
  exit 1
fi
if [[ -n ${DATABASE_PATH:-} || ${NODE_ENV:-development} != development ]]; then
  echo "Use a clean development shell without DATABASE_PATH" >&2
  exit 1
fi
node -e "process.exit(process.versions.node.split('.')[0] === '24' ? 0 : 1)" ||
  { echo "Node 24.x required" >&2; exit 1; }

cd -- "$target"
npx --yes create-next-app@15 "$name" --typescript --tailwind --eslint --app \
  --no-src-dir --import-alias "@/*" --use-npm --yes --disable-git
cd -- "$project"
npm install better-sqlite3@13 zod@4 @next/env@15
npm install -D vitest@5 @types/better-sqlite3@9 @types/node@24

cp "$template/CLAUDE.md" .
for folder in lib scripts migrations tests; do
  cp -R "$template/reference/$folder" .
done
npm pkg set "type=module" "engines.node=24.x" "scripts.db:migrate=node scripts/migrate.mjs" \
  "scripts.db:seed=node scripts/seed.mjs" "scripts.typecheck=tsc --noEmit" \
  "scripts.test=vitest run" "scripts.test:watch=vitest"
printf '\n# SQLite data and sidecars\ndata/\n*.db\n*.db-*\n' >> .gitignore

npm run db:migrate
npm run db:seed "--" --demo
npm run typecheck
npm test

printf 'cd -- %q\nnpm run dev\n' "$project"
