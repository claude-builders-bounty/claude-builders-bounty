# Nhật ký test thật — Bounty #2 (chạy ngày 29/11/2026, máy Linux, Node v24.22.1, npm 10.9.4)

Mọi lệnh dưới đây đều đã chạy thật, kết quả sao chép nguyên văn (chỉ cắt bớt phần dài).

## 1. Cài đặt

```
$ cd demo && npm install
added 65 packages in 31s
```

npm cảnh báo: `next@15.5.3` có lỗ hổng CVE-2025-66478 → đã nâng lên `next@15.5.29`
(bản vá mới nhất dòng 15.5.x lúc test) rồi cài lại: `added 2 packages, and changed 3 packages`.

## 2. Migrate + seed (chạy 2 lần để thử tính lặp lại)

```
$ npm run db:migrate
applied: 001_create_notes.sql
applied: 002_create_notes_title_index.sql
migrations: applied 2

$ npm run db:seed
seed: inserted 2 notes

$ npm run db:migrate        # chạy lần 2
backup: db/app.db.2026-11-29T07-15-21-923Z.bak
migrations: up to date

$ sqlite3 db/app.db "SELECT * FROM schema_migrations; SELECT id,title FROM notes;"
001_create_notes|2026-11-29 07:15:21
002_create_notes_title_index|2026-11-29 07:15:21
1|Welcome
2|CLAUDE.md demo
```

## 3. Kiểm tra luật — lần 1: checker bắt lỗi thật trong code của chính mình

```
$ npm run check
FAIL: 2 rule violation(s)
  - R3: possible SQL interpolation in src/features/notes/queries.ts: .prepare(`SELECT ${COLUMNS} FROM notes ...`)
```

→ Đã sửa: bỏ hằng `COLUMNS`, viết đủ tên cột trong từng câu SQL. Chạy lại:

```
$ npm run check
PASS: all CLAUDE.md rules satisfied
```

## 4. Kiểm tra luật — test phá hoại (bản copy trong /tmp, chèn lỗi cố ý)

Chèn vào bản copy: `SELECT *`, `: any`, `process.env` trong file feature, `DROP TABLE` trong migration 002.

```
$ python3 ../scripts/check-rules.py /tmp/broken-demo
FAIL: 4 rule violation(s)
  - R2: DROP/TRUNCATE in migration 002_create_notes_title_index.sql
  - R5: process.env read in src/features/notes/queries.ts
  - R6: SELECT * in src/features/notes/queries.ts
  - R7: `: any` in src/features/notes/queries.ts
```

Checker bắt đúng cả 4 lỗi cố ý.

## 5. Build — lần 1: build bắt lỗi thật

```
$ npm run build
Failed to compile.
./src/app/page.tsx:11:13
Type error: Type '(formData: FormData) => Promise<{ ok: false; ... } | { ok: true; ... }>'
is not assignable to type '(formData: FormData) => void | Promise<void>'.
```

→ Đã sửa: Server Action dùng cho form phải trả về `void`. Chạy lại:

```
$ npm run build
✓ Compiled successfully in 7.9s
Route (app)                    Size  First Load JS
┌ ○ /                         133 B         103 kB
├ ƒ /api/notes                133 B         103 kB
└ ƒ /api/notes/[id]           133 B         103 kB
```

## 6. Chạy server thật + thử API (cổng 3101)

```
$ curl http://localhost:3101/api/notes
[{"id":2,"title":"CLAUDE.md demo","body":"Paste CLAUDE.md at the project root and run npm run dev.","created_at":"2026-11-29 07:15:21"},{"id":1,"title":"Welcome","body":"This note was created by db/seed.ts for development only.","created_at":"2026-11-29 07:15:21"}]

$ curl -X POST http://localhost:3101/api/notes -d '{"title":"Test note","body":"created by curl test"}'
{"id":3,"title":"Test note","body":"created by curl test","created_at":"2026-11-29 07:16:33"}

$ curl -X POST http://localhost:3101/api/notes -d '{"title":"","body":""}'
{"code":"VALIDATION_FAILED","message":"Invalid note data."} [400]

$ curl http://localhost:3101/ | grep -o "Welcome"
Welcome

$ curl http://localhost:3101/api/notes/999
{"code":"NOT_FOUND","message":"Note not found."} [404]

$ curl -X DELETE http://localhost:3101/api/notes/3
{"ok":true} [200]
```

Sau test đã dừng server, xóa `node_modules`, `.next`, `db/app.db*` khỏi thư mục nộp
(đây là file sinh ra khi chạy, không nộp kèm).
