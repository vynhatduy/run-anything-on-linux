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

## 5. Cấu trúc TOML Profile & Sử dụng CLI

File cấu hình ứng dụng `profile.toml` gồm các trường gốc (`name`, `group`, `executable`) và 3 bảng `[firewall]`, `[resources]`, `[storage]`:

```toml
name = "notepad-plus"
group = "wine_bottles"
executable = "/mnt/raol/notepad/drive_c/Program Files/Notepad++/notepad++.exe"

[firewall]
isolated_network_name = "raol-net0"
inbound_port = 8080
outbound_port = 443
allowed_outbound_ip = "93.184.216.34"
protocol = "tcp"

[resources]
pinned_vcpus = [0, 1]
cpu_period_us = 100000
cpu_quota_us = 150000
ram_hard_limit_mib = 2048
io_read_bytes_sec = 104857600
io_write_bytes_sec = 52428800
io_read_iops_sec = 2000
io_write_iops_sec = 1000

[storage]
image_path = "/var/lib/raol/images/notepad.img"
mapper_name = "raol_notepad"
mount_point = "/mnt/raol/notepad"
```

Các lệnh CLI `raol`:
- `.venv/bin/raol doctor [--group {wine_bottles,proton_lutris,kvm_winapps}] [--json]`: Kiểm tra các công cụ hệ thống bắt buộc, quyền `euid` và công cụ theo nhóm thực thi.
- `.venv/bin/raol init <name> --group {wine_bottles,proton_lutris,kvm_winapps} [--output <path>] [--image-path <path>] [--mount-point <path>] [--executable <cmd>] [--force]`: Khởi tạo file `profile.toml` mặc định (mặc định in ra `stdout`; trả về exit code `2` nếu `--output` đã tồn tại mà thiếu `--force`).
- `.venv/bin/raol validate profile.toml`: Kiểm tra schema và biên bảo mật của `profile.toml`.
- `.venv/bin/raol export-desktop profile.toml --output notepad-plus.desktop`: Xuất file XDG `.desktop` (mặc định in ra `stdout` nếu bỏ qua `--output`).
- `.venv/bin/raol launch profile.toml [--disk-source <path>] [--passphrase-stdin]`: Khởi chạy ứng dụng trong sandbox; passphrase được đọc qua `getpass.getpass` hoặc `stdin` vào `SecureKeyBuffer` (không hỗ trợ flag `--passphrase`).
- `.venv/bin/raol snapshot create <profile.toml> --output-dir <dir> [--force]`: Đóng gói `profile.toml`, `image.luks` và `manifest.json` (kèm SHA-256) thành `.raol-snap.tar.gz`.
- `.venv/bin/raol snapshot list <snapshot_dir> [--json]`: Liệt kê các snapshot trong thư mục theo thứ tự mới nhất trước.
- `.venv/bin/raol snapshot restore <archive.tar.gz> --target-dir <dir> [--force]`: Xác minh `TarInfo` và SHA-256 trước khi giải nén `profile.toml` và `image.luks` vào thư mục đích (trả về exit code `2` nếu lỗi validate, tồn tại file đích mà thiếu `--force`, sai checksum hoặc archive không hợp lệ).
- `.venv/bin/raol run <name> [--group ...] [--url ...] [--app-exe ...] [--workspace ...] [--size-gib ...] [--sha256 ...] [--allow-insecure-http] [--auto-setup] [--reinstall] [--passphrase-stdin]`: Kiểm tra môi trường, tạo ảnh LUKS2 + tải/cài đặt ứng dụng (nếu chưa có hoặc dùng `--reinstall`), sinh `profile.toml` và khởi chạy qua `SecureLifecycleManager` trong 1 lệnh lũy đẳng.
- `./scripts/raol-app [--dry-run] <name> [raol run options...]`: Wrapper tự cấp/thu hồi `xhost +SI:localuser:root` và chạy `sudo -E .venv/bin/raol run "$@"`.

## 6. Cài đặt phụ thuộc Host (Debian/Ubuntu)

Để xem trước danh sách gói hệ thống cần cài mà không cần `sudo`:

```bash
./scripts/setup_host.sh --dry-run --group all
```

Để cài đặt thực tế với quyền `root` và chạy `.venv/bin/raol doctor`:

```bash
sudo ./scripts/setup_host.sh --group all
```

## 7. Kiểm thử Staging Loopback (Opt-in)

Để xác minh chu trình LUKS2, `mount`/`umount`, `nftables` và hậu điều kiện zero-residue trên host Linux thật (không chạy trong CI không có quyền root), sử dụng script:

```bash
sudo ./scripts/run_loopback_staging.sh
```

Script kiểm tra quyền `root`, chạy `.venv/bin/raol doctor`, sau đó kích hoạt `RAOL_RUN_STAGING=1 .venv/bin/pytest -v -s tests/integration/test_loopback_staging.py`.
