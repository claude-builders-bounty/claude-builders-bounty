## Summary

This is a docs-only PR adding two Simplified Chinese translations (`CONTRIBUTING.zh-CN.md`, `SELF_HOST.zh-CN.md`) that mirror the English sources, with a bidirectional language switcher at the top of each file. The content is well structured, task-oriented, and preserves the original's concrete commands and env-var tables rather than loosely paraphrasing. The main review burden is verifiability: the translations assert many repo-specific facts (script names, ports, defaults, route paths, metric names) that are easy to let drift, and the English sources are not updated with reciprocal links.

## Risks

- **Silent drift from the English originals.** With `+180/-0` and no changes to `CONTRIBUTING.md` / `SELF_HOST.md`, there is nothing enforcing that the zh-CN copies stay in sync; future English edits will not surface the translated files.
- **One-way language linking.** The zh-CN files link to English, but no English file links back to the zh-CN version, so the translations are hard to discover from the repo root.
- **Inconsistent internal cross-link.** `SELF_HOST.zh-CN.md` points readers to `./CONTRIBUTING.md` (English) instead of the newly added `./CONTRIBUTING.zh-CN.md`, contradicting the file's own purpose.
- **Unverified factual claims.** Many assertions must match current `main`: `pnpm 11.4.0`, Node.js 22, `pnpm start` / `test:snips` / `test:core` / `harness` scripts, `apps/api/vitest.core.config.ts` glob behaviour, port `3002`, `NUQ_BACKEND=fdb`, `USE_DB_AUTHENTICATION=false`, `pg_cron` default DB, absence of compose volumes, and the `examples/kubernetes/*` paths.
- **Admin surface area is the highest-risk block.** `BULL_AUTH_KEY`, `BULL_AUTH_KEY_PREVIOUS`, `BULL_AUTH_KEY_PATH_ROUTES`, `ADMIN_INTERNAL_PORT`, `ADMIN_INTERNAL_HOST`, the `/admin/ops/...` vs `/admin/...` route lists, and `firecrawl_admin_path_route_requests_total` (labels `route`, `caller`) are precise and will break silently if the router changes.
- **Link rot.** `discord.gg/firecrawl`, the anchor `#proxy-isolation-and-ssrf
