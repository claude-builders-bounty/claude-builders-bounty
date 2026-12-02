# Shared Project Workspace (`shared/`)

Thư mục này là **workspace dự án chung** được gắn kết vào `/workspace/shared` của Leader và tất cả Worker BoxModels.

- Tạo và sửa mã nguồn dự án chung tại đây (ví dụ: `shared/backend/main.py`, `shared/frontend/index.html`).
- Sử dụng Git để đồng bộ và theo dõi lịch sử thay đổi:
  - `git -C shared status`
  - `git -C shared add -A && git -C shared commit -m "Mô tả thay đổi"`
  - `git -C shared log --oneline -10`
