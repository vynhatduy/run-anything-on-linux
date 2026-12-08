# Hướng dẫn phát triển & Quy chuẩn kỹ thuật

## 1. Coding Standards

- **Không comment trong code**: Tuyệt đối không viết single-line comment, multi-line comment, JSDoc, XML doc, `TODO`, `FIXME`, `HACK`. Thay thế bằng naming rõ nghĩa, hàm/class đơn trách nhiệm, type tường minh và test mô tả hành vi. Ngoại lệ duy nhất là license header hoặc chỉ thị compiler/tooling bắt buộc.
- **Đơn giản và rõ ràng**: Tránh magic number, magic string, dead code, unused dependency và global state không cần thiết.
- **Xử lý lỗi chuẩn mực**: Không dùng empty catch; không nuốt exception; không trả về dữ liệu giả để che giấu lỗi.

## 2. Bảo mật

- Không hardcode password, token, API key hoặc secret trong mã nguồn hay file cấu hình.
- Validate toàn bộ dữ liệu đầu vào tại boundary; chống command injection và path traversal khi thao tác với hệ thống Linux.
- Không ghi thông tin nhạy cảm vào log.

## 3. Quy trình Git & Git Worktree (Phát triển song song)

Repository sử dụng Git `2.43.0` và đã xác nhận hỗ trợ `git worktree`.

- Không commit trực tiếp vào `main` nếu chưa được chỉ định.
- Sử dụng branch riêng cho từng phạm vi công việc; sau khi hoàn thành task (và đã pass test/lint/type-check), bắt buộc commit theo chuẩn **Conventional Commits** (`feat:`, `fix:`, `docs:`, `chore:`, `test:`, `refactor:`).
- Khi thực hiện merge vào `main` (ví dụ `git merge --no-ff`), bắt buộc có **tiêu đề (title)** và **mô tả (description)** đầy đủ.
- Không dùng `git push --force`, `git reset --hard`, `git clean -fd` khi chưa có sự cho phép rõ ràng.
- Khi nhiều phiên hoặc nhiều AI Agent làm việc song song:
  1. Mỗi Agent bắt buộc dùng một `git worktree` riêng và một nhánh riêng (ví dụ: `git worktree add ../worktrees/feature-x -b feature/x`).
  2. Mỗi Agent có phạm vi file sở hữu riêng; không tự ý sửa file của Agent khác hoặc shared contract khi chưa thống nhất.
  3. Mọi test phải chạy pass trong worktree riêng trước khi bàn giao để Agent tích hợp review diff và merge.
  4. Chỉ xóa worktree sau khi đã merge và chạy lại test tích hợp trên nhánh đích thành công.

## 4. Tài liệu song ngữ

Mọi thay đổi về kiến trúc, quy trình, API hoặc cấu hình đều phải cập nhật đồng bộ cả `docs/vi/` và `docs/en/` (cùng `README.md` / `README.en.md` nếu ảnh hưởng hướng dẫn sử dụng).
