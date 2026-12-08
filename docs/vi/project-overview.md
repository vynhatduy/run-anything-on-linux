# Tổng quan dự án & Phân tích yêu cầu

## 1. Thông tin chung

- **Tên dự án**: `run-anything-on-linux` (`raol`)
- **Giấy phép**: MIT License (`LICENSE`, Copyright (c) 2026 Duy)
- **Trạng thái hiện tại**: Đã chốt đặc tả sản phẩm & tech stack (ADR 0002) và hoàn thành Milestone 0 (Engineering & Test Foundation với `pyproject.toml`, `pytest`, `ruff`, `mypy`, CLI entrypoint `raol --version`).

## 2. Đặc tả sản phẩm đã xác nhận

- **Loại ứng dụng**: Linux CLI & Ephemeral Secure Sandbox Launcher (`raol`).
- **3 nhóm backend thực thi ứng dụng Windows trên Linux**:
  1. **Nhóm 1**: Wine / Bottles.
  2. **Nhóm 2**: Proton / Lutris.
  3. **Nhóm 3**: KVM / QEMU + WinApps.
- **Yêu cầu cốt lõi & Bảo mật**:
  1. **Tường lửa cô lập 2 cổng (`nftables`)**: Mạng ảo cô lập, mặc định `DROP` toàn bộ, chỉ mở duy nhất 1 cổng IN (vd: RDP từ host) và 1 cổng OUT (tùy chọn giới hạn Destination IP).
  2. **Giới hạn tài nguyên cứng (`libvirt` + Linux Cgroups)**: Áp dụng `<cputune>` pinning & quota, `<memtune>` `hard_limit`, `<iotune>` read/write/IOPS throttling.
  3. **Mã hóa toàn phần (LUKS)**: Dữ liệu máy ảo/sandbox nằm trong phân vùng mã hóa LUKS; chỉ Secure Launcher giữ khóa trong RAM và truyền qua `stdin` pipe tới `cryptsetup`, tuyệt đối không ghi khóa xuống ổ cứng.
  4. **Vòng đời tự dọn dẹp (Ephemeral Lifecycle)**: Unlock → Mount → Apply Firewall → Start VM/App → Giám sát PID → Ngay khi ứng dụng tắt (hoặc nhận tín hiệu dừng/lỗi), tự động ép tắt tiến trình/VM, xóa cache RAM, unmount, `cryptsetup luksClose` và hủy khóa trong RAM.

## 3. Tech Stack & Quy chuẩn kỹ thuật

- **Ngôn ngữ & Runtime**: Python `3.12.3` (`>= 3.12`).
- **Công cụ**: `pyproject.toml`, `pytest`, `ruff`, `mypy` (strict mode).
- **Quy chuẩn bắt buộc**:
  - Tuân thủ TDD (Red → Green → Refactor).
  - Nghiêm cấm comment trong mã nguồn (ngoại trừ license header hoặc chỉ thị bắt buộc của compiler/tooling).
  - Tài liệu kỹ thuật song ngữ đồng bộ tại `docs/vi/` và `docs/en/` (kèm `README.md`, `README.en.md`, `CHANGELOG.md`, `CHANGELOG.en.md`).
  - Phát triển song song bằng `git worktree` với nhánh và phạm vi file tách biệt.
