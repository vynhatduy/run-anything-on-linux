from pathlib import Path
from typing import Protocol, runtime_checkable

from raol.domain import AppProfile, FirewallPolicy, LuksVolumeConfig


@runtime_checkable
class LuksAdapterProtocol(Protocol):
    def open_volume(self, config: LuksVolumeConfig, passphrase: bytearray) -> Path: ...

    def close_volume(self, mapper_name: str) -> None: ...


@runtime_checkable
class MountAdapterProtocol(Protocol):
    def mount(self, config: LuksVolumeConfig) -> None: ...

    def unmount(self, mount_point: Path) -> None: ...


@runtime_checkable
class FirewallAdapterProtocol(Protocol):
    def apply(self, policy: FirewallPolicy) -> None: ...

    def remove(self, isolated_network_name: str) -> None: ...


@runtime_checkable
class HypervisorAdapterProtocol(Protocol):
    def start(self, profile: AppProfile) -> int: ...

    def stop(self, profile_name: str) -> None: ...


@runtime_checkable
class RuntimeAdapterProtocol(Protocol):
    def launch(self, profile: AppProfile) -> int: ...

    def is_running(self, pid: int) -> bool: ...

    def terminate(self, pid: int) -> None: ...

    def get_exit_code(self, pid: int) -> int | None: ...


@runtime_checkable
class CleanupAdapterProtocol(Protocol):
    def zeroize_buffer(self, secret: bytearray) -> None: ...

    def drop_page_caches(self) -> None: ...


__all__ = [
    "CleanupAdapterProtocol",
    "FirewallAdapterProtocol",
    "HypervisorAdapterProtocol",
    "LuksAdapterProtocol",
    "MountAdapterProtocol",
    "RuntimeAdapterProtocol",
]
