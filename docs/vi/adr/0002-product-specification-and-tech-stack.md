# ADR 0002: Đặc tả sản phẩm, Kiến trúc bảo mật và Tech Stack Python

- **Trạng thái**: Đã chấp nhận (Accepted)
- **Ngày**: 2026-12-08
- **Thay thế phần trì hoãn tại**: [ADR 0001](0001-repository-initialization-and-engineering-baseline.md)

## Bối cảnh

Sau khi thiết lập nền tảng quản trị và kỹ thuật ở ADR 0001, chủ dự án đã xác nhận đặc tả sản phẩm, mô hình bảo mật và tech stack mục tiêu cho `run-anything-on-linux` (`raol`).

Việc chạy ứng dụng Windows trên Linux bao gồm nhiều backend tương thích và ảo hóa khác nhau — Wine/Bottles, Proton/Lutris, và KVM/QEMU + WinApps — mỗi nhóm có rủi ro vận hành, cô lập và bảo mật riêng. Nếu không có cô lập mạng nghiêm ngặt, giới hạn tài nguyên cứng, mã hóa lưu trữ và dọn dẹp tức thời, việc thực thi phần mềm Windows có thể làm lộ hệ thống tập tin, mạng hoặc tài nguyên phần cứng của máy chủ.

## Quyết định

### 1. Đặc tả sản phẩm (`raol` - Run Anything On Linux)
- **Loại ứng dụng**: Linux CLI & Ephemeral Secure Sandbox Launcher (`raol`).
- **3 nhóm backend thực thi**:
  1. **Nhóm 1**: Wine / Bottles.
  2. **Nhóm 2**: Proton / Lutris.
  3. **Nhóm 3**: KVM / QEMU + WinApps.

### 2. Kiến trúc bảo mật cốt lõi & Vòng đời tự dọn dẹp
1. **Tường lửa cô lập 2 cổng (`nftables`)**:
   - Mạng ảo cô lập (Isolated Network), mặc định `DROP` toàn bộ lưu lượng.
   - Chỉ mở duy nhất 1 cổng IN (ví dụ: RDP từ host) và 1 cổng OUT (tùy chọn giới hạn Destination IP) thông qua `nftables`.
2. **Giới hạn tài nguyên cứng (`libvirt` + Linux Cgroups)**:
   - Áp dụng CPU pinning & quota (`<cputune>`), giới hạn RAM cứng (`<memtune>` `hard_limit`), và giới hạn băng thông/IOPS đọc ghi (`<iotune>`).
3. **Mã hóa toàn phần (LUKS)**:
   - Dữ liệu máy ảo/sandbox nằm trong phân vùng mã hóa LUKS.
   - Chỉ Secure Launcher giữ khóa trong RAM và truyền qua `stdin` pipe tới `cryptsetup`; tuyệt đối không ghi khóa xuống ổ cứng.
4. **Vòng đời tự dọn dẹp (Ephemeral Lifecycle)**:
   - Trình tự xác định: Unlock → Mount → Apply Firewall → Start VM/App → Giám sát PID.
   - Ngay khi ứng dụng tắt, nhận tín hiệu dừng hoặc gặp lỗi: ép tắt tiến trình/VM, xóa cache RAM, unmount, chạy `cryptsetup luksClose` và hủy khóa trong RAM.

### 3. Tech Stack & Kiến trúc Modular
- **Ngôn ngữ & Runtime**: Python 3.12 (sử dụng runtime `3.12.3` có sẵn trên máy).
- **Công cụ đóng gói & chất lượng mã nguồn**: `pyproject.toml`, `pytest` (unit/integration test), `ruff` (lint & format), `mypy` (kiểm tra kiểu tĩnh nghiêm ngặt).
- **Cấu trúc module (Separation of Concerns & Dependency Inversion)**:
  - `src/raol/domain/`: Mô hình miền thuần túy, quy tắc kiểm tra dữ liệu và chính sách backend/bảo mật.
  - `src/raol/core/`: Điều phối vòng đời ephemeral và các use-case, chỉ phụ thuộc vào Protocol/abstraction.
  - `src/raol/adapters/`: Các adapter hệ thống cụ thể (`cryptsetup`, `virsh`, `nft`, `mount`) triển khai các Protocol của core.
  - `src/raol/cli.py`: Tầng giao diện CLI không chứa logic nghiệp vụ.
  - `tests/unit/`: Unit test sử dụng mock/fake cho các Protocol hệ thống để chạy kiểm thử mà không cần quyền root.

## Hệ quả

- **Tích cực**:
  - Phân tách trách nhiệm rõ ràng và Dependency Inversion cho phép unit test toàn bộ vòng đời, chính sách bảo mật và xử lý lỗi mà không cần quyền root hay máy ảo thật.
  - Bộ công cụ chuẩn Python 3.12 (`pyproject.toml`, `pytest`, `ruff`, `mypy`) mang lại phản hồi nhanh, an toàn kiểu tĩnh và định dạng nhất quán.
- **Đánh đổi / Ràng buộc**:
  - Các adapter hệ thống (`cryptsetup`, `virsh`, `nft`, `mount`) vẫn cần được kiểm thử tích hợp trên môi trường Linux có quyền phù hợp ở các milestone sau.
  - Tuân thủ nghiêm ngặt quy tắc không viết comment trong mã nguồn và TDD (`RED → GREEN → REFACTOR`) là bắt buộc cho mọi module.
