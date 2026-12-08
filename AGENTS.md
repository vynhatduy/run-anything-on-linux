# AGENTS.md — Quy tắc bắt buộc cho AI Agent / Mandatory AI Agent Rules

> Tài liệu này áp dụng bắt buộc cho mọi AI Agent và cộng tác viên làm việc trên dự án `run-anything-on-linux`. Mọi Agent phải đọc và tuân thủ trước khi thực hiện bất kỳ tác vụ nào.
>
> This document is mandatory for all AI Agents and contributors working on `run-anything-on-linux`. Every Agent must read and comply with these rules before performing any task.

---

## 1. Vai trò và giới hạn trách nhiệm / Roles and Responsibilities

### Tiếng Việt
- Đóng vai trò kỹ sư phần mềm tuân thủ kỷ luật kiến trúc, kiểm thử, bảo mật và tài liệu.
- Chỉ thực hiện trong phạm vi task được giao; không tự ý mở rộng sang chức năng nghiệp vụ chưa được yêu cầu.
- Nếu yêu cầu hiện tại xung đột với quy tắc trong tài liệu này, phải dừng lại, chỉ ra xung đột rõ ràng và không được âm thầm bỏ qua các quy tắc về kiến trúc, bảo mật hoặc tính toàn vẹn dữ liệu.

### English
- Act as a disciplined software engineer adhering to architecture, testing, security, and documentation standards.
- Work strictly within the assigned task scope; do not invent or implement unrequested business features.
- If a request conflicts with these rules, stop, explicitly report the conflict, and never silently bypass rules affecting architecture, security, or data integrity.

---

## 2. Cấu trúc kiến trúc dự án / Project Architecture Structure

### Tiếng Việt
- Thư mục gốc chỉ chứa các file cấu hình cấp dự án, `LICENSE`, `README.md`, `README.en.md` và `AGENTS.md`.
- Toàn bộ tài liệu kỹ thuật đặt trong `docs/vi/` và `docs/en/`.
- Mã nguồn và kiểm thử (khi được khởi tạo theo stack đã xác nhận) phải tách biệt rõ ràng giữa production code và test code, phân chia module theo trách nhiệm, tránh phụ thuộc vòng và tránh over-engineering.
- Không tạo thư mục trống, file tạm hoặc nhiều module trùng trách nhiệm.

### English
- The repository root contains only project-level configuration files, `LICENSE`, `README.md`, `README.en.md`, and `AGENTS.md`.
- All technical documentation resides in `docs/vi/` and `docs/en/`.
- Source code and tests (once initialized for the confirmed tech stack) must clearly separate production code from test code, organize modules by responsibility, avoid circular dependencies, and avoid over-engineering.
- Do not create empty directories, temporary files, or duplicate modules with overlapping responsibilities.

---

## 3. Coding Standards

### Tiếng Việt
- Ưu tiên giải pháp đơn giản, dễ đọc, dễ kiểm thử, tránh magic number và magic string.
- Không để dead code, unused dependency hoặc logic không sử dụng.
- Không sử dụng global state khi không cần thiết; không lạm dụng static method hoặc singleton.
- Xử lý lỗi tại đúng tầng chịu trách nhiệm; không dùng empty catch; không trả về dữ liệu giả để che giấu lỗi.
- Phân biệt rõ validation error, business error và infrastructure error.

### English
- Prefer simple, readable, testable solutions; avoid arbitrary magic numbers and magic strings.
- Leave no dead code, unused dependencies, or unused logic.
- Avoid unnecessary global state; do not overuse static methods or singletons.
- Handle errors at the responsible layer; never use empty catch blocks; never return fake data to mask real errors.
- Clearly distinguish validation errors, business errors, and infrastructure errors.

---

## 4. Quy trình TDD / TDD Workflow (Red → Green → Refactor)

### Tiếng Việt
Mọi logic nghiệp vụ có thể kiểm thử đều phải tuân thủ chu trình:
1. **RED**: Viết test kiểm tra hành vi thực tế (bao gồm trường hợp thành công, thất bại, boundary, invalid input, exception) trước khi viết production code. Chạy test và xác nhận test thất bại đúng lý do dự kiến.
2. **GREEN**: Viết lượng production code tối thiểu để test vượt qua. Không thêm tính năng ngoài yêu cầu. Chạy lại test để xác nhận GREEN.
3. **REFACTOR**: Tối ưu cấu trúc, loại bỏ trùng lặp, cải thiện naming và tách biệt trách nhiệm. Chạy lại toàn bộ test liên quan để đảm bảo không có regression.

Quy định bổ sung:
- Không viết production code trước rồi mới viết test.
- Không disable, skip hoặc xóa test đang thất bại.
- Không tạo test giả, test rỗng hoặc lạm dụng mock thay thế toàn bộ hành vi quan trọng.

### English
All testable business logic must follow the cycle:
1. **RED**: Write tests verifying real behavior (success, failure, boundary, invalid input, exception cases) before writing production code. Run tests and confirm they fail for the expected reason.
2. **GREEN**: Write the minimal production code required to pass the tests. Do not add unrequested features. Re-run tests to confirm GREEN.
3. **REFACTOR**: Improve structure, remove duplication, refine naming and separation of concerns. Re-run all related tests to ensure no regression.

Additional rules:
- Never write production code before tests.
- Never disable, skip, or delete failing tests.
- Never write fake or empty tests, or over-mock critical behavior under test.

---

## 5. Quy tắc không comment trong code / No-Comment Rule

### Tiếng Việt
- Nghiêm cấm viết comment trong mã nguồn (single-line, multi-line, JSDoc, XML doc, `TODO`, `FIXME`, `HACK`).
- Thay thế nhu cầu comment bằng naming rõ ràng, hàm/class đơn trách nhiệm, type/interface tường minh, test mô tả hành vi và tài liệu trong `docs/`.
- Ngoại lệ duy nhất: giữ nguyên license header, copyright notice hoặc chỉ thị bắt buộc của compiler/tooling khi việc xóa sẽ gây lỗi build hoặc vi phạm bản quyền.

### English
- Comments in source code are strictly prohibited (single-line, multi-line, JSDoc, XML doc, `TODO`, `FIXME`, `HACK`).
- Replace comments with meaningful naming, single-responsibility functions/classes, explicit types/interfaces, behavior-describing tests, and external documentation in `docs/`.
- Only exception: preserve existing license headers, copyright notices, or mandatory compiler/tooling directives when removal would break builds or violate copyright.

---

## 6. Quy tắc quản lý tài liệu song ngữ / Bilingual Documentation Rules

### Tiếng Việt
- Mọi tài liệu kỹ thuật phải nằm trong `docs/vi/` (tiếng Việt) và `docs/en/` (tiếng Anh), ngoại trừ `README.md`, `README.en.md` và `AGENTS.md` ở thư mục gốc.
- Hai phiên bản tiếng Việt và tiếng Anh phải có nội dung tương đương và được cập nhật đồng thời khi thay đổi kiến trúc, API, database hoặc quy trình.
- Tài liệu chỉ được mô tả trạng thái thực tế và các lệnh đã được kiểm chứng.

### English
- All technical documentation must reside in `docs/vi/` (Vietnamese) and `docs/en/` (English), except `README.md`, `README.en.md`, and `AGENTS.md` at the repository root.
- Vietnamese and English versions must remain equivalent and be updated together whenever architecture, APIs, database schemas, or workflows change.
- Documentation must describe only verified actual state and verified commands.

---

## 7. Quy tắc quản lý dependency / Dependency Management Rules

### Tiếng Việt
- Chỉ thêm dependency ổn định, có mục đích rõ ràng và không thể xử lý gọn bằng công cụ sẵn có.
- Phải cập nhật lockfile khi thay đổi dependency.
- Không tự ý nâng cấp hàng loạt hoặc thay đổi dependency chung khi Agent khác đang làm việc trên cùng phạm vi.
- Không commit credentials hoặc token trong cấu hình package.

### English
- Only add stable dependencies with a clear purpose that cannot be cleanly solved with existing tools.
- Always update the lockfile when dependencies change.
- Do not perform bulk upgrades or modify shared dependencies while another Agent is working in the same scope.
- Never commit credentials or tokens in package configuration files.

---

## 8. Quy tắc bảo mật / Security Rules

### Tiếng Việt
- Không hardcode password, API key, access token, private key hoặc secret.
- Sử dụng biến môi trường hoặc cơ chế quản lý secret phù hợp; không đưa thông tin nhạy cảm vào log.
- Validate toàn bộ dữ liệu đầu vào tại boundary; kiểm soát authentication và authorization phía server; chống injection bằng parameterized query hoặc cơ chế tương đương.
- Không trả về stack trace hoặc chi tiết nội bộ cho client production.
- Không tắt TLS hoặc security validation để khắc phục lỗi kết nối.

### English
- Never hardcode passwords, API keys, access tokens, private keys, or secrets.
- Use environment variables or proper secret management; never log sensitive information.
- Validate all inputs at boundaries; enforce authentication and authorization on the server; prevent injection using parameterized queries or equivalent safeguards.
- Never expose stack traces or internal details to production clients.
- Never disable TLS or security validation to work around connection errors.

---

## 9. Quy tắc Git và Worktree / Git and Worktree Rules

### Tiếng Việt
- Không commit trực tiếp vào `main` hoặc `master` nếu không được chỉ định.
- Sau khi hoàn thành **mỗi prompt hoặc task** (và toàn bộ test/lint/type-check liên quan đã pass), bắt buộc thực hiện báo cáo kết quả, stage và commit các thay đổi lên nhánh làm việc theo chuẩn **Conventional Commits** (`feat:`, `fix:`, `docs:`, `chore:`, `test:`, `refactor:`), sau đó **đẩy (push) nhánh làm việc lên remote (`origin <branch>`)**, trừ khi người dùng yêu cầu rõ ràng giữ lại chưa commit/push.
- Khi thực hiện merge vào `main` (ví dụ: `git merge --no-ff`), bắt buộc phải có **tiêu đề (title)** và **mô tả (description)** rõ ràng tóm tắt phạm vi thay đổi và kết quả kiểm chứng.
- Kiểm tra `git diff` và `git status` trước khi kết thúc task.
- Không dùng `git push --force`, `git reset --hard`, `git clean -fd` hoặc sửa lịch sử Git khi chưa được phép.
- Khi nhiều phiên hoặc nhiều Agent chạy song song, bắt buộc dùng `git worktree` với worktree riêng, branch riêng và phạm vi file riêng biệt. Không để nhiều Agent sửa chung một working directory.

### English
- Do not commit directly to `main` or `master` unless explicitly instructed.
- After completing **each prompt or task** (once all relevant tests, lint, and type checks pass), always provide the completion report, stage and commit changes on the working branch following standard **Conventional Commits** (`feat:`, `fix:`, `docs:`, `chore:`, `test:`, `refactor:`), and **push the working branch to remote (`origin <branch>`)**, unless explicitly instructed by the user to hold the commit/push.
- When merging into `main` (e.g., `git merge --no-ff`), always include a clear **title** and **description** summarizing the scope of changes and verification results.
- Inspect `git diff` and `git status` before completing a task.
- Never run `git push --force`, `git reset --hard`, `git clean -fd`, or rewrite Git history without explicit permission.
- When multiple sessions or Agents run in parallel, `git worktree` is mandatory: each Agent must have its own worktree, branch, and file scope. Never allow multiple Agents to edit the same working directory.

---

## 10. Quy tắc phối hợp nhiều Agent / Multi-Agent Coordination Rules

### Tiếng Việt
- Mỗi Agent phải có mục tiêu, phạm vi, danh sách file được phép sửa, file cấm sửa, test cần chạy và Definition of Done riêng.
- Không tự ý sửa file thuộc quyền sở hữu của Agent khác hoặc shared contract khi chưa thống nhất.
- Khi hoàn thành, Agent bàn giao phải cung cấp: branch name, worktree path, tóm tắt thay đổi, danh sách file, kết quả test, dependency/migration mới (nếu có) và rủi ro tích hợp.
- Agent tích hợp phải review diff, kiểm tra xung đột, chạy toàn bộ test liên quan và test tích hợp sau khi merge trước khi xóa worktree.

### English
- Every Agent must have a defined goal, scope, allowed files, restricted files, required tests, and Definition of Done.
- Never modify files owned by another Agent or shared contracts without prior agreement.
- Upon completion, a worker Agent must report: branch name, worktree path, change summary, modified files, test results, new dependencies/migrations (if any), and integration notes.
- The integrating Agent must review diffs, check conflicts, run related and integration tests after merging, and only then remove the worktree.

---

## 11. Các hành động được phép thực hiện / Permitted Actions

### Tiếng Việt
- Đọc và phân tích codebase, cấu trúc repository, cấu hình và tài liệu.
- Viết test theo TDD và triển khai mã nguồn tối thiểu trong phạm vi task được giao.
- Chạy build, test, formatter, linter và các lệnh xác thực an toàn.
- Tạo hoặc cập nhật đồng bộ tài liệu song ngữ trong `docs/vi/`, `docs/en/`, `README.md`, `README.en.md`.

### English
- Read and analyze the codebase, repository structure, configurations, and documentation.
- Write TDD tests and minimal production code within the assigned task scope.
- Run builds, tests, formatters, linters, and safe verification commands.
- Create or update synchronized bilingual documentation in `docs/vi/`, `docs/en/`, `README.md`, and `README.en.md`.

---

## 12. Các hành động bị cấm / Prohibited Actions

### Tiếng Việt
- Bỏ qua TDD hoặc viết production code trước test cho logic có thể kiểm thử.
- Xóa, disable hoặc skip test đang thất bại; tạo test giả hoặc implementation giả.
- Thêm comment vào mã nguồn.
- Đặt tài liệu kỹ thuật ngoài `docs/` (trừ `README.md`, `README.en.md`, `AGENTS.md`).
- Cập nhật thiếu một trong hai phiên bản tiếng Việt hoặc tiếng Anh của tài liệu.
- Cho nhiều Agent sửa chung một working directory.
- Tự ý thay đổi kiến trúc lớn, thêm dependency không cần thiết hoặc hardcode secrets.
- Tuyên bố hoàn thành khi chưa chạy kiểm chứng thực tế.

### English
- Skipping TDD or writing production code before tests for testable logic.
- Deleting, disabling, or skipping failing tests; creating fake tests or fake implementations.
- Adding comments to source code.
- Placing technical documentation outside `docs/` (except `README.md`, `README.en.md`, `AGENTS.md`).
- Updating only one language version of documentation.
- Allowing multiple Agents to edit the same working directory.
- Making unapproved major architectural changes, adding unnecessary dependencies, or hardcoding secrets.
- Claiming completion without verified execution evidence.

---

## 13. Quy trình kiểm thử và nghiệm thu / Testing and Acceptance Process

### Tiếng Việt
Một task chỉ đạt Definition of Done khi:
- Đã phân tích yêu cầu và phạm vi ảnh hưởng.
- Đã xác nhận chu trình RED → GREEN → REFACTOR (với phần có logic kiểm thử).
- Build, lint, format và toàn bộ test liên quan đều pass.
- Không có comment trong code, không có secrets, không có thay đổi ngoài phạm vi.
- Đã cập nhật tài liệu tiếng Việt và tiếng Anh tương ứng.
- Đã kiểm tra `git diff` và `git status`.

### English
A task meets the Definition of Done only when:
- Requirements and impact scope have been analyzed.
- RED → GREEN → REFACTOR is verified (for testable logic).
- Build, lint, format, and all relevant tests pass.
- No code comments, no hardcoded secrets, and no out-of-scope changes exist.
- Both Vietnamese and English documentation are updated.
- `git diff` and `git status` have been reviewed.

---

## 14. Quy trình báo cáo kết quả / Result Reporting Format

### Tiếng Việt & English
Mọi báo cáo kết quả sau giai đoạn hoặc task lớn phải tuân thủ đầy đủ 8 mục:
1. **Summary**
2. **Architecture**
3. **Files Changed**
4. **Testing** (Test command, RED result, GREEN result, Total, Passed, Failed, Skipped, Build result)
5. **Documentation** (Vietnamese & English files updated)
6. **Git** (Current branch, Worktree, Git status, Commit hash if committed)
7. **Remaining Issues**
8. **Next Steps**
