from pathlib import Path

from raol.adapters.errors import AdapterExecutionError
from raol.domain import DomainValidationError

_DROP_CACHES_PAYLOAD = b"3\n"


def _zeroize_bytearray(secret: bytearray) -> None:
    if not isinstance(secret, bytearray):
        raise DomainValidationError("secret must be a bytearray")
    for idx in range(len(secret)):
        secret[idx] = 0


class SecureKeyBuffer:
    def __init__(self, secret: bytearray) -> None:
        if not isinstance(secret, bytearray):
            raise DomainValidationError("secret must be a bytearray")
        self._buffer = secret
        self._wiped = False

    @property
    def buffer(self) -> bytearray:
        if self._wiped:
            raise RuntimeError("SecureKeyBuffer has already been wiped")
        return self._buffer

    def __enter__(self) -> "SecureKeyBuffer":
        if self._wiped:
            raise RuntimeError("SecureKeyBuffer has already been wiped")
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        _zeroize_bytearray(self._buffer)
        self._wiped = True


class LinuxCleanupAdapter:
    def __init__(self, drop_caches_path: Path = Path("/proc/sys/vm/drop_caches")) -> None:
        self._drop_caches_path = drop_caches_path

    def zeroize_buffer(self, secret: bytearray) -> None:
        _zeroize_bytearray(secret)

    def drop_page_caches(self) -> None:
        try:
            self._drop_caches_path.write_bytes(_DROP_CACHES_PAYLOAD)
        except OSError as exc:
            raise AdapterExecutionError(
                f"Failed to write page cache drop to '{self._drop_caches_path}'"
            ) from exc
