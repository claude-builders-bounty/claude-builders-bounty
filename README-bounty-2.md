# Bounty #2 — TEMPLATE: CLAUDE.md cho dự án Next.js + SQLite ($75)

Bài nộp cho issue [#2](https://github.com/claude-builders-bounty/claude-builders-bounty/issues/2)
của repo `claude-builders-bounty/claude-builders-bounty`.

## Bài này gồm gì

| File | Để làm gì |
|---|---|
| `CLAUDE.md` | Template chính: stack, cấu trúc thư mục, quy tắc migration, quy tắc đặt tên, pattern component/API, anti-pattern, và "những thứ chúng ta không làm" — mỗi quy tắc đều có lý do. |
| `demo/` | App Next.js 15 + better-sqlite3 chạy thật, viết đúng 100% theo `CLAUDE.md` — để chứng minh template dùng được ngay, không phải chỉ là chữ. |
| `demo/src/features/notes/` | 1 feature mẫu đầy đủ: Zod schema, prepared statements, Server Action. |
| `demo/db/migrations/` | 2 migration mẫu đúng quy tắc append-only, đánh số `001`, `002`. |
| `demo/scripts/migrate.mjs`, `seed.mjs` | Migrate có backup + transaction, seed chỉ chạy ở dev. |
| `scripts/check-rules.py` | Script kiểm tra tự động: quét project và báo vi phạm các quy tắc trong `CLAUDE.md` (migration sai số, `DROP TABLE`, SQL chèn chuỗi, `SELECT *`, `: any`, `process.env` sai chỗ, `better-sqlite3` import sai chỗ...). |

## Vì sao bài này khác các PR đã nộp

- Không chỉ nộp 1 file markdown: kèm app demo chạy thật + script kiểm tra luật tự động.
- Mọi quy tắc trong `CLAUDE.md` đều có lý do ghi rõ — đúng yêu cầu "opinionated, every rule has a reason".
- Đã test thật trên máy Linux (xem `TEST-LOG.md`): migrate, seed, build, chạy server, thử API tạo/đọc/xóa note, thử cả trường hợp sai (400/404) và trường hợp phá luật (checker báo FAIL đúng).

## Cách test (3 bước)

```bash
cd demo
npm install
npm run db:migrate   # tạo db/app.db, áp 2 migration
npm run db:seed      # thêm 2 note mẫu (chỉ dùng ở dev)
npm run check        # kiểm tra luật -> phải ra PASS
npm run build        # build production -> phải pass
npm run start -- -p 3101
curl http://localhost:3101/api/notes   # thấy 2 note mẫu
```

## Cấu trúc template tóm tắt

- Stack: Next.js 15 App Router, TypeScript strict, better-sqlite3 (hoặc Turso), Tailwind, Zod. Không dùng ORM, không chạy server API riêng.
- Mọi SQL nằm trong `features/*/queries.ts`, dùng prepared statement với `?`. Không bao giờ chèn chuỗi vào SQL.
- Migration append-only, chạy trong transaction, cấm `DROP TABLE`/`TRUNCATE`, backup trước khi migrate ở production.
- Server Component mặc định, form dùng Server Action + Zod, API route chỉ cho client không phải trình duyệt.
- Xem chi tiết trong `CLAUDE.md` (§1–§10).

## Lưu ý thẳng thắn về tiền thưởng

- Repo này có 4.736 PR nhưng **0 PR nào được merge** (kiểm tra bằng GitHub API ngày 29/11/2026).
- Tiền chỉ trả khi PR được merge, qua Opire, không có escrow.
- Nghĩa là bài này có thể không được trả dù làm tốt — nộp với tâm thế đó, không chắc chắn có $75.
