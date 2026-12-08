# Chiến lược kiểm thử (Testing Strategy)

## 1. Nguyên tắc cốt lõi: TDD (Red → Green → Refactor)

Mọi tính năng có logic kiểm thử được đều phải tuân thủ đủ 3 bước:

1. **RED**: Viết test kiểm tra hành vi thực tế trước khi viết production code. Chạy test để xác nhận thất bại đúng lý do dự kiến.
2. **GREEN**: Viết lượng production code tối thiểu để test vượt qua. Không thêm tính năng ngoài yêu cầu. Chạy lại test để xác nhận GREEN.
3. **REFACTOR**: Tối ưu cấu trúc, loại bỏ trùng lặp, cải thiện naming và tách biệt trách nhiệm. Chạy lại toàn bộ test liên quan để đảm bảo không có regression.

## 2. Các cấp độ kiểm thử

- **Unit Tests (`tests/unit/`)**: Kiểm tra logic thuần trong `domain/`, `core/` và `cli.py` bằng mock/fake cho các Adapter/Protocol hệ thống (`cryptsetup`, `virsh`, `nft`, `mount`), chạy hoàn toàn không cần quyền root.
- **Integration Tests (`tests/integration/`)**: Kiểm tra end-to-end tương tác thực tế giữa `raol init`, `raol launch` và các công cụ Linux (`cryptsetup`, `mkfs.ext4`, `mount`, `umount`, `nft`) trên ảnh LUKS2 loopback 64 MiB. Bài test được đánh dấu `@pytest.mark.integration` và mặc định **skip** nếu thiếu `RAOL_RUN_STAGING=1`, thiếu quyền root (`euid == 0`) hoặc thiếu công cụ hệ thống.
- **Smoke / CLI Contract Tests**: Kiểm tra hành vi entrypoint `raol` (ví dụ `raol --version`, exit code với tham số không hợp lệ).

## 3. Quy tắc chất lượng test

- Không viết production code trước rồi mới viết test.
- Không sửa test để hợp thức hóa code sai.
- Không disable, skip hoặc xóa test đang thất bại.
- Không viết test rỗng hoặc test giả.
- Ưu tiên kiểm tra hành vi quan sát được thay vì chi tiết nội bộ.

## 4. Công cụ kiểm thử & chất lượng mã nguồn

Dự án sử dụng `pytest`, `ruff` và `mypy` (cấu hình trong `pyproject.toml`):

```bash
.venv/bin/pytest -v
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
.venv/bin/mypy src tests
```

Để chạy bài test staging loopback trên host Linux có quyền root:

```bash
sudo ./scripts/run_loopback_staging.sh
```
