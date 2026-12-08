# ADR 0001: Khởi tạo nền tảng kỹ thuật và trì hoãn chốt Tech Stack

- **Trạng thái**: Đã chấp nhận (Accepted)
- **Ngày**: 2026-12-08

## Bối cảnh

Repository `run-anything-on-linux` mới chỉ có `LICENSE` (MIT) và thư mục `docs/` trống. Chưa có đặc tả yêu cầu sản phẩm (CLI, launcher, container runner hay service) cũng như lựa chọn ngôn ngữ/framework mục tiêu.

## Quyết định

1. Khởi tạo đầy đủ nền tảng quản trị kỹ thuật trước khi viết bất kỳ mã nguồn ứng dụng nào:
   - Quy tắc Agent bắt buộc song ngữ tại `AGENTS.md`.
   - `README.md` (tiếng Việt) và `README.en.md` (tiếng Anh).
   - Bộ tài liệu kỹ thuật song ngữ tại `docs/vi/` và `docs/en/`.
   - `.gitignore` tối thiểu cho bảo mật (`.env`, logs, artifacts OS, `worktrees/`).
2. Áp dụng bắt buộc TDD (Red → Green → Refactor), quy tắc không comment trong code và quy trình `git worktree` cho phát triển song song.
3. **Trì hoãn việc chọn tech stack** (ngôn ngữ, framework, build tool, test runner) và không tạo mã nguồn nghiệp vụ giả định khi chưa có xác nhận yêu cầu sản phẩm từ chủ dự án.

## Hệ quả

- **Tích cực**: Tránh lãng phí công sức, tránh over-engineering và không đưa vào dependency hoặc cấu trúc sai lệch với mục tiêu sản phẩm thực tế.
- **Cần làm tiếp**: Ngay sau khi chủ dự án xác nhận mục tiêu sản phẩm và tech stack, cần lập ADR tiếp theo để chốt ngôn ngữ/framework, thiết lập engineering foundation (build, lint, format) và test foundation trước khi triển khai tính năng đầu tiên theo TDD.
