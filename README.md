# run-anything-on-linux (`raol`)

[English Version](README.en.md) | [Nhật ký thay đổi](CHANGELOG.md)

## 1. Giới thiệu dự án

`run-anything-on-linux` (`raol`) là Linux CLI & Ephemeral Secure Sandbox Launcher cho phép chạy ứng dụng Windows trên Linux theo mô hình cô lập bảo mật, giới hạn tài nguyên cứng, mã hóa toàn phần LUKS và tự động dọn dẹp tức thời sau khi kết thúc.

## 2. Mục tiêu và phạm vi

- Hỗ trợ chạy ứng dụng Windows trên Linux qua 3 nhóm backend:
  1. **Nhóm 1**: Wine / Bottles.
  2. **Nhóm 2**: Proton / Lutris.
  3. **Nhóm 3**: KVM / QEMU + WinApps.
- Bảo mật & vòng đời cốt lõi:
  1. **Tường lửa cô lập 2 cổng (`nftables`)**: Mạng ảo cô lập, mặc định `DROP` toàn bộ, chỉ mở 1 cổng IN (vd: RDP từ host) và 1 cổng OUT (tùy chọn giới hạn Destination IP).
  2. **Giới hạn tài nguyên cứng (`libvirt` + Linux Cgroups)**: Áp dụng `<cputune>` pinning & quota, `<memtune>` `hard_limit`, `<iotune>` read/write/IOPS throttling.
  3. **Mã hóa toàn phần (LUKS)**: Dữ liệu máy ảo/sandbox nằm trên phân vùng LUKS; chỉ Secure Launcher giữ khóa trong RAM và truyền qua `stdin` pipe tới `cryptsetup`, tuyệt đối không ghi khóa xuống ổ cứng.
  4. **Vòng đời tự dọn dẹp (Ephemeral Lifecycle)**: Unlock → Mount → Apply Firewall → Start VM/App → Giám sát PID → Ngay khi tắt/nhận tín hiệu dừng/lỗi, tự động ép tắt tiến trình/VM, xóa cache RAM, unmount, `cryptsetup luksClose` và hủy khóa trong RAM.
- Phạm vi hiện tại (**Milestone 9 - One-Command Run & Idempotent Provisioner**): Hoàn tất nền tảng domain, generator (`nftables`, `libvirt`, `.desktop`), bộ nạp cấu hình TOML (`load_app_profile`), bộ kiểm tra môi trường (`run_doctor`), bộ khởi tạo profile (`build_default_profile`, `render_profile_toml`), quản lý snapshot mã hóa (`create_snapshot`, `list_snapshots`, `restore_snapshot`), bộ cấp phát & cài đặt ứng dụng lũy đẳng (`AppProvisioner`, `UrllibDownloader`, `ProvisionConfig`, `ProvisionResult`), script cài đặt host (`scripts/setup_host.sh`), wrapper một lệnh (`scripts/raol-app`), đầy đủ 6 system adapter, điều phối vòng đời ephemeral (`SecureLifecycleManager`) và CLI `raol` (`--version`, `doctor`, `init`, `validate`, `export-desktop`, `launch`, `run`, `snapshot`).

## 3. Các chức năng chính

- **Đã triển khai (Milestone 0 – 9)**:
  - CLI `raol`: `--version`, `doctor [--group {wine_bottles,proton_lutris,kvm_winapps}] [--json]`, `init <name> --group <group> [--output <path>] [--image-path <path>] [--mount-point <path>] [--executable <cmd>] [--force]`, `validate <profile.toml>`, `export-desktop <profile.toml> [--output <path>]`, `launch <profile.toml> [--disk-source <path>] [--passphrase-stdin]`, `run <name> [--group ...] [--url ...] [--app-exe ...] [--workspace ...] [--size-gib ...] [--sha256 ...] [--allow-insecure-http] [--auto-setup] [--reinstall] [--passphrase-stdin]`, `snapshot {create,list,restore}`.
  - One-Command Provisioner (`src/raol/core/provisioner.py`) & Wrapper (`scripts/raol-app`): kiểm tra `run_doctor`, tự tạo ảnh LUKS2 + `mkfs.ext4`, tải và cài đặt `.exe`/`.msi`/`.zip` (xác minh SHA-256, chặn `file://`, chống Zip Slip), sinh `run.sh` và `profile.toml` theo cơ chế lũy đẳng, và khởi chạy trực tiếp qua `SecureLifecycleManager`.
  - Snapshot Manager (`src/raol/core/snapshot.py`): đóng gói `profile.toml` + `image.luks` + `manifest.json` thành `.raol-snap.tar.gz`, liệt kê theo thời gian mới nhất, xác minh SHA-256 và kiểm tra TarInfo chống Tar Slip trước khi khôi phục.
  - Host Setup (`scripts/setup_host.sh`): hỗ trợ `--group <core|wine_bottles|proton_lutris|kvm_winapps|all>` và `--dry-run`, cài gói qua `apt-get` và chạy `.venv/bin/raol doctor`.
  - Environment Doctor (`src/raol/core/doctor.py`) kiểm tra các công cụ hệ thống (`cryptsetup`, `mount`, `umount`, `nft`, `virsh`, `/dev/kvm`, `wine`/`bottles-cli`, `lutris`) và quyền `euid`.
  - Profile Scaffolder (`src/raol/core/scaffold.py`) khởi tạo cấu hình mặc định hợp lệ và xuất TOML an toàn theo từng `ExecutionGroup`.
  - TOML Profile Loader (`src/raol/core/config.py`) kiểm tra chặt kiểu dữ liệu và biên bảo mật.
  - Generators (`nftables` 2-port firewall, `libvirt` isolated network & domain XML, XDG `.desktop` entry).
  - System Adapters (`CryptsetupLuksAdapter`, `LinuxMountAdapter`, `NftablesFirewallAdapter`, `LibvirtHypervisorAdapter`, `SubprocessRuntimeAdapter`, `LinuxCleanupAdapter`) và `SecureLifecycleManager`.

## 4. Công nghệ sử dụng

- **Ngôn ngữ & Runtime**: Python `3.12.3` (`>= 3.12`).
- **Đóng gói & Quản lý môi trường**: `pyproject.toml`, `uv`.
- **Kiểm thử & Chất lượng mã nguồn**: `pytest`, `ruff` (linter & formatter), `mypy` (strict mode).
- **Công nghệ hệ thống mục tiêu**: `nftables` (`nft`), `libvirt` (`virsh`), Linux Cgroups, `cryptsetup` (LUKS), `mount`.
- **Quản lý phiên bản**: Git (`2.43.0`, hỗ trợ `git worktree`).

## 5. Kiến trúc tổng quan

Dự án áp dụng Separation of Concerns và Dependency Inversion (`src/raol/domain`, `src/raol/core`, `src/raol/adapters`, `src/raol/cli.py`). Toàn bộ lời gọi hệ thống (`cryptsetup`, `virsh`, `nft`, `mount`) đi qua Adapter/Protocol để có thể unit test bằng mock mà không cần quyền root. Chi tiết được mô tả tại [docs/vi/architecture.md](docs/vi/architecture.md).

## 6. Yêu cầu môi trường

- Hệ điều hành: Linux.
- Python `>= 3.12` (đã xác minh trên `3.12.3`).
- `uv` (hoặc `pip`) để tạo virtual environment và cài đặt dev dependencies.
- Git `>= 2.43` (hỗ trợ `git worktree`).

## 7. Hướng dẫn cài đặt

```bash
git clone <repository-url>
cd run-anything-on-linux
uv venv --python 3.12
uv pip install --python .venv/bin/python -e ".[dev]"
```

## 8. Hướng dẫn cấu hình môi trường

- Không commit file `.env` hoặc thông tin nhạy cảm vào repository (đã cấu hình trong `.gitignore`).
- Khóa LUKS chỉ được giữ trong RAM khi vận hành, tuyệt đối không lưu trong file cấu hình hay biến môi trường trên đĩa.

## 9. Hướng dẫn chạy dự án

Ví dụ file cấu hình `profile.toml`:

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

Các lệnh CLI chính:

```bash
.venv/bin/raol --version
.venv/bin/python -m raol --version
.venv/bin/raol doctor
.venv/bin/raol init notepad-plus --group wine_bottles --output profile.toml
.venv/bin/raol validate profile.toml
.venv/bin/raol export-desktop profile.toml --output notepad-plus.desktop
.venv/bin/raol launch profile.toml
./scripts/raol-app notepad --url https://example.com/notepad-installer.exe
.venv/bin/raol snapshot create profile.toml --output-dir ./snapshots
.venv/bin/raol snapshot list ./snapshots --json
.venv/bin/raol snapshot restore ./snapshots/notepad-plus-20261208T000000Z.raol-snap.tar.gz --target-dir ./restored
```

## 10. Hướng dẫn chạy test

```bash
.venv/bin/pytest -v
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
.venv/bin/mypy src tests
```

Quy trình TDD và chiến lược kiểm thử được quy định tại [docs/vi/testing-strategy.md](docs/vi/testing-strategy.md).

## 11. Hướng dẫn build

```bash
.venv/bin/python -m pip install --no-build-isolation --no-deps -e .
```

## 12. Cấu trúc thư mục

```text
run-anything-on-linux/
├── .gitignore
├── AGENTS.md
├── CHANGELOG.md
├── CHANGELOG.en.md
├── LICENSE
├── README.md
├── README.en.md
├── pyproject.toml
├── src/
│   └── raol/
│       ├── __init__.py
│       ├── __main__.py
│       ├── cli.py
│       ├── adapters/
│       │   └── __init__.py
│       ├── core/
│       │   └── __init__.py
│       └── domain/
│           └── __init__.py
├── tests/
│   └── unit/
│       ├── __init__.py
│       └── test_cli_smoke.py
└── docs/
    ├── vi/
    │   ├── adr/
    │   │   ├── 0001-repository-initialization-and-engineering-baseline.md
    │   │   └── 0002-product-specification-and-tech-stack.md
    │   ├── architecture.md
    │   ├── development-guide.md
    │   ├── project-overview.md
    │   └── testing-strategy.md
    └── en/
        ├── adr/
        │   ├── 0001-repository-initialization-and-engineering-baseline.md
        │   └── 0002-product-specification-and-tech-stack.md
        ├── architecture.md
        ├── development-guide.md
        ├── project-overview.md
        └── testing-strategy.md
```

## 13. Các tài liệu liên quan

- Quy tắc bắt buộc cho AI Agent: [AGENTS.md](AGENTS.md)
- Nhật ký thay đổi: [CHANGELOG.md](CHANGELOG.md)
- Tổng quan dự án & yêu cầu: [docs/vi/project-overview.md](docs/vi/project-overview.md)
- Kiến trúc hệ thống: [docs/vi/architecture.md](docs/vi/architecture.md)
- Chiến lược kiểm thử (TDD): [docs/vi/testing-strategy.md](docs/vi/testing-strategy.md)
- Hướng dẫn phát triển & Git Worktree: [docs/vi/development-guide.md](docs/vi/development-guide.md)
- Quyết định kiến trúc (ADR 0001): [docs/vi/adr/0001-repository-initialization-and-engineering-baseline.md](docs/vi/adr/0001-repository-initialization-and-engineering-baseline.md)
- Quyết định kiến trúc (ADR 0002): [docs/vi/adr/0002-product-specification-and-tech-stack.md](docs/vi/adr/0002-product-specification-and-tech-stack.md)

## 14. Quy trình đóng góp và phát triển

1. Đọc và tuân thủ [AGENTS.md](AGENTS.md) cùng [docs/vi/development-guide.md](docs/vi/development-guide.md).
2. Làm việc trên nhánh riêng (hoặc `git worktree` riêng nếu chạy song song nhiều phiên/Agent).
3. Tuân thủ nghiêm ngặt TDD (Red → Green → Refactor) và quy tắc không viết comment trong mã nguồn.
4. Cập nhật đồng bộ tài liệu tiếng Việt (`docs/vi/`), tiếng Anh (`docs/en/`) và `CHANGELOG.md` / `CHANGELOG.en.md` trước khi hoàn thành task.
