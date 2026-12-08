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

- `src/raol/domain/`: Mô hình dữ liệu miền, quy tắc validation, cấu hình 3 nhóm backend (Wine/Bottles, Proton/Lutris, KVM/QEMU + WinApps) và chính sách tài nguyên/tường lửa.
- `src/raol/core/`: Điều phối vòng đời ephemeral (Unlock → Mount → Apply Firewall → Start VM/App → Monitor PID → Teardown) dựa trên các Protocol.
- `src/raol/adapters/`: Các adapter thực thi lệnh hệ thống (`cryptsetup`, `virsh`, `nft`, `mount`).
- `src/raol/cli.py` & `src/raol/__main__.py`: Tầng giao diện dòng lệnh (`raol`), không chứa logic nghiệp vụ.
- `tests/unit/`: Unit test chạy bằng `pytest` với mock/fake cho các Protocol hệ thống, không yêu cầu quyền root.

## 4. Chiến lược xử lý lỗi & logging

- Phân biệt rõ **Validation Error**, **Business Error** và **Infrastructure Error**.
- Lỗi nội bộ không được làm rò rỉ stack trace hoặc thông tin nhạy cảm ra ngoài giao diện người dùng cuối.
- Logging có cấu trúc tuyệt đối không ghi khóa LUKS, mật khẩu, token hoặc bí mật hệ thống.
