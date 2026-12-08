from pathlib import Path

import pytest

from raol.adapters import AdapterExecutionError, LinuxCleanupAdapter, SecureKeyBuffer
from raol.core.protocols import CleanupAdapterProtocol
from raol.domain import DomainValidationError


def test_linux_cleanup_adapter_conforms_to_protocol(tmp_path: Path) -> None:
    adapter = LinuxCleanupAdapter(drop_caches_path=tmp_path / "drop_caches")
    assert isinstance(adapter, CleanupAdapterProtocol)


def test_zeroize_buffer_overwrites_bytes_in_place() -> None:
    adapter = LinuxCleanupAdapter()
    secret = bytearray(b"sensitive-luks-key")
    original_id = id(secret)

    adapter.zeroize_buffer(secret)

    assert id(secret) == original_id
    assert secret == bytearray(len(b"sensitive-luks-key"))
    assert all(byte == 0 for byte in secret)


def test_zeroize_buffer_rejects_non_bytearray() -> None:
    adapter = LinuxCleanupAdapter()

    with pytest.raises(DomainValidationError):
        adapter.zeroize_buffer(b"immutable")  # type: ignore[arg-type]


def test_secure_key_buffer_zeroizes_on_normal_exit_and_blocks_post_wipe_access() -> None:
    raw = bytearray(b"passphrase-value")
    original_id = id(raw)

    with SecureKeyBuffer(raw) as key_buf:
        assert key_buf.buffer == bytearray(b"passphrase-value")

    assert id(raw) == original_id
    assert all(byte == 0 for byte in raw)
    with pytest.raises(RuntimeError):
        _ = key_buf.buffer


def test_secure_key_buffer_zeroizes_even_when_exception_occurs() -> None:
    raw = bytearray(b"passphrase-on-error")

    with pytest.raises(ValueError, match="boom"), SecureKeyBuffer(raw) as key_buf:
        assert len(key_buf.buffer) == len(b"passphrase-on-error")
        raise ValueError("boom")

    assert all(byte == 0 for byte in raw)
    with pytest.raises(RuntimeError):
        _ = key_buf.buffer


def test_drop_page_caches_writes_three_to_configured_path(tmp_path: Path) -> None:
    drop_caches_file = tmp_path / "drop_caches"
    adapter = LinuxCleanupAdapter(drop_caches_path=drop_caches_file)

    adapter.drop_page_caches()

    assert drop_caches_file.read_bytes() == b"3\n"


def test_drop_page_caches_wraps_os_error_into_adapter_execution_error(tmp_path: Path) -> None:
    missing_dir_target = tmp_path / "missing_dir" / "drop_caches"
    adapter = LinuxCleanupAdapter(drop_caches_path=missing_dir_target)

    with pytest.raises(AdapterExecutionError):
        adapter.drop_page_caches()
