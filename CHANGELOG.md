# Nhật ký thay đổi (Changelog)

[English Version](CHANGELOG.en.md)

Tất cả các thay đổi đáng chú ý của dự án `run-anything-on-linux` (`raol`) được ghi nhận tại đây theo chuẩn [Keep a Changelog](https://keepachangelog.com/vi/1.1.0/).

## [Unreleased]

### Added
- **Milestone 9 — One-Command Run & Idempotent Provisioner (`feat/m9-one-command-run`)**:
  - `src/raol/core/errors.py` & `src/raol/core/__init__.py`: Bổ sung `ProvisioningError(RuntimeError)` và export `AppProvisioner`, `DownloaderProtocol`, `ProvisionConfig`, `ProvisionResult`, `ProvisionerProtocol`, `UrllibDownloader`, `resolve_default_workspace`.
  - `src/raol/core/provisioner.py`: Triển khai `UrllibDownloader` (chỉ cho phép `https://`, chặn `file://` và ký tự điều khiển, tải stream 64 KiB kèm kiểm tra SHA-256) và `AppProvisioner.ensure_ready` (lũy đẳng: kiểm tra `run_doctor`, tạo sparse image LUKS2 qua `stdin`, `mkfs.ext4`, cài `.exe`/`.msi`/`.zip` chống Zip Slip, sinh `run.sh` + `profile.toml`, hỗ trợ `--reinstall`, luôn `unmount`/`luksClose` và xóa ảnh hỏng khi lỗi giữa chừng).
  - `src/raol/cli.py`: Bổ sung lệnh `raol run <name>` với đầy đủ cờ (`--group`, `--url`, `--app-exe`, `--workspace`, `--size-gib`, `--sha256`, `--allow-insecure-http`, `--auto-setup`, `--reinstall`, `--passphrase-stdin`), tự phân giải workspace theo `SUDO_USER` và quản lý passphrase qua `SecureKeyBuffer` riêng biệt cho bước provision và launch.
  - `scripts/raol-app`: Wrapper Bash (`set -euo pipefail`, `chmod +x`) tự động cấp/thu hồi `xhost +SI:localuser:root` qua `trap`, hỗ trợ `--dry-run` và gọi `sudo -E .venv/bin/raol run "$@"`.
  - `tests/unit/test_provisioner.py` & `tests/unit/test_cli_commands.py`: Bộ unit test TDD kiểm chứng luồng lần 1/lần 2, tái tạo `profile.toml`, `--reinstall`, từ chối `file://`/`http://`, sai SHA-256, Zip Slip, cleanup khi lỗi và `scripts/raol-app --dry-run`.
- **Milestone 8 — Host Setup Script & Encrypted Snapshot Manager**:
  - `src/raol/core/errors.py` & `src/raol/core/__init__.py`: Bổ sung `SnapshotError(RuntimeError)` và export `SnapshotInfo`, `RestoredSnapshot`, `create_snapshot`, `list_snapshots`, `restore_snapshot`.
  - `src/raol/core/snapshot.py`: Triển khai quản lý snapshot dùng thư viện chuẩn (`tarfile`, `hashlib`, `json`, `datetime`, `pathlib`) đóng gói `manifest.json` + `profile.toml` + `image.luks` thành `<profile_name>-<YYYYMMDDTHHMMSSZ>.raol-snap.tar.gz`, liệt kê mới nhất trước, kiểm tra nghiêm ngặt `TarInfo` (chỉ file thường, chặn đường dẫn tuyệt đối, `..`, symlink, hardlink) và xác minh SHA-256 trước khi ghi file đích.
  - `src/raol/cli.py`: Bổ sung nhóm lệnh `raol snapshot {create,list,restore}` trả về exit code `0` khi thành công và `2` khi lỗi validate / tệp tồn tại / sai checksum / archive không hợp lệ.
  - `scripts/setup_host.sh`: Script Bash (`set -euo pipefail`, `chmod +x`) hỗ trợ `--group <core|wine_bottles|proton_lutris|kvm_winapps|all>` và `--dry-run`, cài gói qua `apt-get` và chạy `.venv/bin/raol doctor`.
  - `tests/unit/test_snapshot.py` & `tests/unit/test_cli_commands.py`: Bộ unit test TDD kiểm chứng round-trip snapshot, overwrite guard, phát hiện sai SHA-256, chống Tar Slip, `setup_host.sh --dry-run` và CLI `raol snapshot`.
- **Milestone 7 — Opt-in Loopback Staging Test**:
  - `pyproject.toml`: Khai báo marker `integration` trong `[tool.pytest.ini_options]`.
  - `tests/integration/test_loopback_staging.py`: Bổ sung fixture `luks_staging_env` (ảnh LUKS2 loopback 64 MiB, `ext4`, `staging_marker.txt`, dọn dẹp best-effort trong `finally`) và 2 test end-to-end opt-in (`RAOL_RUN_STAGING=1` + `euid == 0` + `cryptsetup`/`mkfs.ext4`/`mount`/`umount`/`nft`) kiểm chứng happy path và app failure vẫn đảm bảo zero-residue.
  - `scripts/run_loopback_staging.sh`: Script bash chạy `.venv/bin/raol doctor` và bài test staging loopback với quyền root (`sudo ./scripts/run_loopback_staging.sh`).
- **Milestone 6 — Environment Doctor & Profile Scaffolder**:
  - `src/raol/core/doctor.py` & `src/raol/core/__init__.py`: `CheckStatus`, `DoctorCheck`, `DoctorReport` (property `ok`), `EnvironmentProbeProtocol`, `SystemEnvironmentProbe`, `run_doctor`, `format_doctor_report`, và `doctor_report_to_dict` kiểm tra `cryptsetup`, `mount`, `umount`, `nft`, quyền `euid`, và công cụ theo nhóm (`kvm_winapps`: `virsh` + `/dev/kvm` R/W; `wine_bottles`: `wine` hoặc `bottles-cli`; `proton_lutris`: `lutris`).
  - `src/raol/core/scaffold.py` & `src/raol/core/__init__.py`: `build_default_profile` và `render_profile_toml` (escape chuỗi TOML an toàn, nạp lại khớp 100% qua `load_app_profile`).
  - `src/raol/cli.py`: Bổ sung `raol doctor [--group ...] [--json]` (hỗ trợ tiêm `probe`) và `raol init <name> --group ... [--output ...] [--image-path ...] [--mount-point ...] [--executable ...] [--force]` (trả về exit code `2` nếu file tồn tại mà thiếu `--force`).
  - `tests/unit/test_doctor.py`, `test_scaffold.py`, `test_cli_commands.py`: Bộ unit test TDD cho doctor, scaffolder và các subcommand CLI mới.
- **Milestone 5 — System Adapters, TOML Loader, `.desktop` Generator & CLI**:
  - `src/raol/core/config.py` & `src/raol/core/__init__.py`: `load_app_profile(path: Path) -> AppProfile` dùng `tomllib`, kiểm tra chặt kiểu dữ liệu (chặn `bool` cho các trường `int`, parse `ip_address`/`ip_network`, `ExecutionGroup`, `Path`) và bọc lỗi thành `DomainValidationError`.
  - `src/raol/adapters/` (`mount.py`, `firewall.py`, `hypervisor.py`, `runtime.py`, `__init__.py`): `LinuxMountAdapter`, `NftablesFirewallAdapter` (`nft -f -`), `LibvirtHypervisorAdapter` (`virsh`), và `SubprocessRuntimeAdapter` (`subprocess.Popen(..., shell=False)` hỗ trợ tiêm `popen_factory`).
  - `src/raol/core/generators/desktop.py` & `src/raol/core/generators/__init__.py`: `generate_desktop_entry` sinh file XDG `[Desktop Entry]` kiểm tra path tuyệt đối, chặn `..` và ký tự điều khiển, escape `Exec=` bằng `shlex.quote`.
  - `src/raol/cli.py`: Bổ sung `validate`, `export-desktop`, `launch` (không có `--passphrase`, đọc passphrase vào `SecureKeyBuffer` từ `stdin` hoặc `getpass.getpass`, che giấu bí mật trên `stderr`) và `build_lifecycle_manager()`.
  - `tests/unit/test_config_loader.py`, `test_system_adapters.py`, `test_desktop_generator.py`, `test_cli_commands.py`: Bộ unit test TDD kiểm chứng protocol conformance, happy path, security edge cases và non-leakage của passphrase.
- **Milestone 4 — Ephemeral Secure Lifecycle Orchestrator**:
  - `src/raol/core/errors.py`: `LifecycleExecutionError(RuntimeError)` (tuyệt đối không chứa passphrase) và `LifecycleTeardownError(RuntimeError)` lưu `errors: tuple[tuple[str, Exception], ...]`.
  - `src/raol/core/lifecycle.py` & `src/raol/core/__init__.py`: `LifecycleResult` (`@dataclass(frozen=True, slots=True)`) và `SecureLifecycleManager` điều phối 6 Protocol (`luks`, `mount`, `firewall`, `hypervisor`, `runtime`, `cleanup`), zeroize `passphrase` ngay sau `open_volume`, gắn `SIGINT`/`SIGTERM` handler tạm trên main thread và khôi phục trong `finally`, thực thi reverse teardown không ngắt quãng (`runtime.terminate` → `hypervisor.stop` → `firewall.remove` → `drop_page_caches` → `unmount` → `close_volume` → `zeroize_buffer`).
  - `tests/unit/test_lifecycle_manager.py`: Bộ unit test TDD dùng Fake/Spy adapters kiểm chứng happy path (`KVM_WINAPPS`, `WINE_BOTTLES`, `PROTON_LUTRIS`), partial rollback, non-short-circuiting teardown, `KeyboardInterrupt` khôi phục signal handler và không rò rỉ passphrase.
- **Milestone 3 — LUKS Adapter, Command Runner & RAM Zeroization**:
  - `src/raol/adapters/errors.py` & `src/raol/adapters/command.py`: `AdapterExecutionError(RuntimeError)`, `CommandResult`, `CommandRunnerProtocol` và `SubprocessCommandRunner` (`shell=False`, `capture_output=True`, `check=False`, không rò rỉ dữ liệu nhạy cảm).
  - `src/raol/adapters/luks.py`: `CryptsetupLuksAdapter` tuân thủ `LuksAdapterProtocol` (`open_volume`, `close_volume`) truyền khóa `bytearray` qua `stdin` `--key-file=-` và kiểm tra biên `mapper_name`.
  - `src/raol/adapters/cleanup.py`: `SecureKeyBuffer` (context manager tự động zeroize khi thoát và chặn truy cập sau wipe) và `LinuxCleanupAdapter` tuân thủ `CleanupAdapterProtocol` (`zeroize_buffer`, `drop_page_caches`).
  - `src/raol/adapters/__init__.py`: Export các adapter, command runner và exception.
  - `tests/unit/test_command_runner.py`, `tests/unit/test_luks_adapter.py`, `tests/unit/test_cleanup_adapter.py`: Bộ unit test TDD kiểm chứng protocol conformance, không rò rỉ passphrase, zeroize in-place và `drop_page_caches` với `tmp_path`.
- **Milestone 2 — Isolation Generators (`nftables` & `libvirt` XML)**:
  - `src/raol/core/generators/nftables.py`: `generate_nftables_ruleset` (bảng riêng `table inet raol_<network>`, cô lập 2 cổng IN/OUT, hỗ trợ IPv4/IPv6 Address/Network/None, `drop` tường minh theo interface) và `generate_nftables_teardown`.
  - `src/raol/core/generators/libvirt_xml.py`: `generate_isolated_network_xml` (không `<forward>`) và `generate_domain_xml` (KVM/WinApps với `vcpu`, `cputune`, `memtune`, `disk` + `iotune`, `interface` VirtIO) bằng `xml.etree.ElementTree`.
  - `src/raol/core/generators/__init__.py`: Export các hàm generator.
  - `tests/unit/test_nftables_generator.py` & `tests/unit/test_libvirt_xml_generator.py`: Bộ unit test TDD cho ruleset, teardown, XML structure và security edge cases.
- **Milestone 1 — Domain Models, Security Validation & System Protocols**:
  - `src/raol/domain/errors.py`: Ngoại lệ `DomainValidationError(ValueError)`.
  - `src/raol/domain/models.py` & `src/raol/domain/__init__.py`: Các model bất biến (`@dataclass(frozen=True, slots=True)`) gồm `ExecutionGroup`, `FirewallPolicy`, `ResourceLimits`, `LuksVolumeConfig`, `AppProfile` với kiểm tra biên bảo mật tại `__post_init__`.
  - `src/raol/core/protocols.py`: Các `typing.Protocol` cho `LuksAdapterProtocol` (khóa `bytearray`), `MountAdapterProtocol`, `FirewallAdapterProtocol`, `HypervisorAdapterProtocol`, `RuntimeAdapterProtocol`, `CleanupAdapterProtocol`.
  - `tests/unit/test_domain_models.py` & `tests/unit/test_core_protocols.py`: Bộ unit test TDD bao phủ happy path, security edge cases và tính bất biến.
- **ADR 0002** (`docs/vi/adr/0002-product-specification-and-tech-stack.md`, `docs/en/adr/0002-product-specification-and-tech-stack.md`): Chốt đặc tả sản phẩm `raol` (3 nhóm backend: Wine/Bottles, Proton/Lutris, KVM/QEMU + WinApps), mô hình bảo mật (tường lửa `nftables` 2 cổng, giới hạn tài nguyên cứng `libvirt`/Cgroups, mã hóa LUKS giữ khóa chỉ trong RAM, vòng đời tự dọn dẹp ephemeral) và tech stack Python 3.12 (`pyproject.toml`, `pytest`, `ruff`, `mypy`).
- Cấu hình dự án Python tại `pyproject.toml` với `pytest`, `ruff`, `mypy` (strict mode) và entrypoint CLI `raol`.
- Khung thư mục modular `src/raol/` (`domain/`, `core/`, `adapters/`, `cli.py`) và `tests/unit/`.
- Smoke test TDD cho `raol --version` tại `tests/unit/test_cli_smoke.py`.
- File `CHANGELOG.md` và `CHANGELOG.en.md` để lưu vết toàn bộ thay đổi.

### Fixed
- **Truyền mã thoát thực tế của tiến trình con (`fix/propagate-child-exit-code`)**:
  - `src/raol/core/protocols.py` & `src/raol/adapters/runtime.py`: Bổ sung `RuntimeAdapterProtocol.get_exit_code(pid) -> int | None`; `SubprocessRuntimeAdapter` lưu `returncode` khi `is_running(pid)` phát hiện `poll() is not None` hoặc sau `terminate(pid)` và trả về qua `get_exit_code(pid)` (`None` nếu tiến trình còn chạy hoặc `pid` không tồn tại).
  - `src/raol/core/lifecycle.py` & `src/raol/cli.py`: `SecureLifecycleManager.run()` lấy mã thoát từ `runtime.get_exit_code(pid)` (fallback `0` nếu `None`) trả về trong `LifecycleResult.exit_code`, giúp `raol launch` in và trả về đúng mã thoát thực tế của ứng dụng con.
  - `tests/unit/` & `tests/integration/test_loopback_staging.py`: Cập nhật Fake/Spy và unit test cho `RuntimeAdapterProtocol`, `SubprocessRuntimeAdapter`, `SecureLifecycleManager`, `raol launch`, và `test_loopback_staging_app_failure_still_cleans_up` (khẳng định `/bin/false` trả về `exit_code == 1` kèm zero-residue).

### Changed
- Cập nhật đồng bộ `README.md`, `README.en.md`, `docs/vi/architecture.md`, `docs/en/architecture.md`, `docs/vi/development-guide.md`, `docs/en/development-guide.md` bổ sung chi tiết Milestone 6 (`raol doctor`, `raol init`).
- Cập nhật đồng bộ `README.md`, `README.en.md`, `docs/vi/architecture.md`, `docs/en/architecture.md`, `docs/vi/development-guide.md`, `docs/en/development-guide.md` bổ sung chi tiết Milestone 5, file `profile.toml` mẫu và hướng dẫn chạy các lệnh CLI `raol`.
- Cập nhật đồng bộ `docs/vi/architecture.md` và `docs/en/architecture.md` bổ sung chi tiết `SecureLifecycleManager` và error types của Milestone 4.
- Cập nhật `src/raol/core/protocols.py` (`LuksAdapterProtocol.open_volume`/`close_volume` và `CleanupAdapterProtocol.zeroize_buffer`/`drop_page_caches`) cùng `docs/vi/architecture.md` và `docs/en/architecture.md` cho Milestone 3.
- Cập nhật đồng bộ `docs/vi/architecture.md` và `docs/en/architecture.md` bổ sung chi tiết các generator của Milestone 2.
- Cập nhật đồng bộ `docs/vi/architecture.md` và `docs/en/architecture.md` bổ sung chi tiết domain models và system protocols của Milestone 1.
- Cập nhật `.gitignore` bổ sung các artifacts của Python (`.venv/`, `__pycache__/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`, `build/`, `dist/`).
- Cập nhật đồng bộ `README.md`, `README.en.md` và các tài liệu trong `docs/vi/`, `docs/en/` theo ADR 0002 và trạng thái Milestone 0.
- Bổ sung quy định bắt buộc commit theo chuẩn Conventional Commits sau mỗi task và yêu cầu tiêu đề + mô tả khi merge vào `main` (`AGENTS.md`, `docs/vi/development-guide.md`, `docs/en/development-guide.md`).

## [0.0.1] - 2026-12-08

### Added
- Khởi tạo nền tảng quản trị kỹ thuật (`AGENTS.md`, `LICENSE`, `README.md`, `README.en.md`, `.gitignore`).
- Bộ tài liệu kỹ thuật song ngữ ban đầu trong `docs/vi/` và `docs/en/` cùng **ADR 0001**.
