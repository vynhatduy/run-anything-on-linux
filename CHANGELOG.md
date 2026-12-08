# Nhật ký thay đổi (Changelog)

[English Version](CHANGELOG.en.md)

Tất cả các thay đổi đáng chú ý của dự án `run-anything-on-linux` (`raol`) được ghi nhận tại đây theo chuẩn [Keep a Changelog](https://keepachangelog.com/vi/1.1.0/).

## [Unreleased]

### Added
- **ADR 0002** (`docs/vi/adr/0002-product-specification-and-tech-stack.md`, `docs/en/adr/0002-product-specification-and-tech-stack.md`): Chốt đặc tả sản phẩm `raol` (3 nhóm backend: Wine/Bottles, Proton/Lutris, KVM/QEMU + WinApps), mô hình bảo mật (tường lửa `nftables` 2 cổng, giới hạn tài nguyên cứng `libvirt`/Cgroups, mã hóa LUKS giữ khóa chỉ trong RAM, vòng đời tự dọn dẹp ephemeral) và tech stack Python 3.12 (`pyproject.toml`, `pytest`, `ruff`, `mypy`).
- Cấu hình dự án Python tại `pyproject.toml` với `pytest`, `ruff`, `mypy` (strict mode) và entrypoint CLI `raol`.
- Khung thư mục modular `src/raol/` (`domain/`, `core/`, `adapters/`, `cli.py`) và `tests/unit/`.
- Smoke test TDD cho `raol --version` tại `tests/unit/test_cli_smoke.py`.
- File `CHANGELOG.md` và `CHANGELOG.en.md` để lưu vết toàn bộ thay đổi.

### Changed
- Cập nhật `.gitignore` bổ sung các artifacts của Python (`.venv/`, `__pycache__/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`, `build/`, `dist/`).
- Cập nhật đồng bộ `README.md`, `README.en.md` và các tài liệu trong `docs/vi/`, `docs/en/` theo ADR 0002 và trạng thái Milestone 0.
- Bổ sung quy định bắt buộc commit theo chuẩn Conventional Commits sau mỗi task và yêu cầu tiêu đề + mô tả khi merge vào `main` (`AGENTS.md`, `docs/vi/development-guide.md`, `docs/en/development-guide.md`).

## [0.0.1] - 2026-12-08

### Added
- Khởi tạo nền tảng quản trị kỹ thuật (`AGENTS.md`, `LICENSE`, `README.md`, `README.en.md`, `.gitignore`).
- Bộ tài liệu kỹ thuật song ngữ ban đầu trong `docs/vi/` và `docs/en/` cùng **ADR 0001**.
