# Kiến trúc hệ thống

## 1. Trạng thái kiến trúc

Kiến trúc triển khai của `raol` được chốt trong [ADR 0002](adr/0002-product-specification-and-tech-stack.md), tuân thủ Separation of Concerns và Dependency Inversion trên nền tảng Python 3.12.

## 2. Nguyên tắc kiến trúc bắt buộc

- **Separation of Concerns**: Tách biệt rõ ràng tầng CLI (`cli.py`), tầng miền (`domain/`), tầng điều phối vòng đời (`core/`) và tầng adapter hệ thống (`adapters/`).
- **High Cohesion & Low Coupling**: Nhóm logic liên quan chặt chẽ với nhau; giao tiếp giữa các tầng qua Protocol/interface tường minh.
- **Dependency Inversion**: Logic nghiệp vụ ở `core/` và `domain/` không phụ thuộc trực tiếp vào chi tiết hệ thống (`cryptsetup`, `virsh`, `nft`, `mount`). Mọi lời gọi hệ thống phải đi qua Adapter/Protocol để có thể unit test bằng mock mà không cần quyền root.
- **No Over-Engineering**: Chỉ thêm abstraction khi phục vụ rõ ràng cho khả năng kiểm thử, cô lập bảo mật hoặc bảo trì.
- **Security by Design**: Kiểm tra đầu vào tại boundary; truyền khóa LUKS chỉ qua RAM và `stdin` pipe; dọn dẹp tức thời ngay cả khi có lỗi hoặc tín hiệu dừng.

## 3. Cấu trúc module (`src/raol/` & `tests/`)

- `src/raol/domain/`: Mô hình dữ liệu miền (`ExecutionGroup`, `FirewallPolicy`, `ResourceLimits`, `LuksVolumeConfig`, `AppProfile`), ngoại lệ `DomainValidationError` và các quy tắc kiểm tra tính hợp lệ tại `__post_init__` (bất biến với `@dataclass(frozen=True, slots=True)`).
- `src/raol/core/`: Điều phối vòng đời ephemeral (Unlock & Immediate Zeroize → Mount → Apply Firewall → Start VM/App → Monitor PID → Non-short-circuiting Reverse Teardown) dựa trên các `Protocol` trong `src/raol/core/protocols.py` (`LuksAdapterProtocol`, `MountAdapterProtocol`, `FirewallAdapterProtocol`, `HypervisorAdapterProtocol`, `RuntimeAdapterProtocol`, `CleanupAdapterProtocol`, sử dụng `bytearray` cho khóa LUKS để hỗ trợ xóa an toàn trên RAM), triển khai tại `lifecycle.py` (`SecureLifecycleManager`, `LifecycleResult`), `errors.py` (`LifecycleExecutionError`, `LifecycleTeardownError`, `SnapshotError`, `ProvisioningError`), `config.py` (`load_app_profile` dùng `tomllib` với kiểm tra kiểu chặt chẽ), `doctor.py` (`run_doctor`, `EnvironmentProbeProtocol`, `SystemEnvironmentProbe`, `format_doctor_report`, `doctor_report_to_dict`), `scaffold.py` (`build_default_profile`, `render_profile_toml`), `snapshot.py` (`SnapshotInfo`, `RestoredSnapshot`, `create_snapshot`, `list_snapshots`, `restore_snapshot` dùng thư viện chuẩn `tarfile`/`hashlib`/`json`/`datetime` với xác minh SHA-256 và kiểm tra `TarInfo` chống Tar Slip), `provisioner.py` (`AppProvisioner`, `UrllibDownloader`, `ProvisionConfig`, `ProvisionResult`, `DownloaderProtocol`, `ProvisionerProtocol`, `resolve_default_workspace` hỗ trợ cấp phát ảnh LUKS2 + tải/cài `.exe`/`.msi`/`.zip` lũy đẳng và chống Zip Slip), cùng các bộ sinh cấu hình cô lập trong `src/raol/core/generators/` (`nftables.py` sinh ruleset/teardown bảng riêng `raol_<network>`, `libvirt_xml.py` sinh XML mạng cô lập không `<forward>` và XML domain KVM với `cputune`, `memtune`, `iotune` bằng `xml.etree.ElementTree`, và `desktop.py` sinh file XDG `.desktop` với `shlex.quote`).
- `src/raol/adapters/`: Các adapter thực thi lệnh hệ thống (`cryptsetup`, `virsh`, `nft`, `mount`), bao gồm `command.py` (`SubprocessCommandRunner` chạy `shell=False` với `CommandRunnerProtocol` và `CommandResult`), `errors.py` (`AdapterExecutionError` không rò rỉ bí mật), `luks.py` (`CryptsetupLuksAdapter` truyền khóa `bytearray` qua `stdin` `--key-file=-`), `mount.py` (`LinuxMountAdapter` gọi `mount`/`umount`), `firewall.py` (`NftablesFirewallAdapter` chạy `nft -f -` qua `input_data`), `hypervisor.py` (`LibvirtHypervisorAdapter` gọi `virsh net-create`/`create`/`destroy`), `runtime.py` (`SubprocessRuntimeAdapter` dùng `subprocess.Popen(..., shell=False)` hỗ trợ tiêm `popen_factory` và lưu/trả về mã thoát qua `get_exit_code`), và `cleanup.py` (`SecureKeyBuffer` tự động ghi đè byte `0` khi thoát context và `LinuxCleanupAdapter` zeroize RAM/drop page caches).
- `src/raol/cli.py` & `src/raol/__main__.py`: Tầng giao diện dòng lệnh (`raol`), cung cấp `--version`, `doctor`, `init`, `validate`, `export-desktop`, `launch` (đọc passphrase vào `SecureKeyBuffer` từ `stdin` hoặc `getpass.getpass`, không có flag `--passphrase`, che giấu bí mật trên `stderr`), `run` (quy trình 1 lệnh lũy đẳng kết hợp `AppProvisioner` và `SecureLifecycleManager` với `SecureKeyBuffer` tách biệt), `snapshot {create,list,restore}` và hàm dựng `build_lifecycle_manager()` / `build_provisioner()`, không chứa logic nghiệp vụ.
- `tests/unit/`: Unit test chạy bằng `pytest` với mock/fake cho các Protocol hệ thống, không yêu cầu quyền root.

## 4. Chiến lược xử lý lỗi & logging

- Phân biệt rõ **Validation Error**, **Business Error** và **Infrastructure Error**.
- Lỗi nội bộ không được làm rò rỉ stack trace hoặc thông tin nhạy cảm ra ngoài giao diện người dùng cuối.
- Logging có cấu trúc tuyệt đối không ghi khóa LUKS, mật khẩu, token hoặc bí mật hệ thống.
