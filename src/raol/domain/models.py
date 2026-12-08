import re
from dataclasses import dataclass
from enum import Enum
from ipaddress import IPv4Address, IPv4Network, IPv6Address, IPv6Network
from pathlib import Path
from typing import Literal

from raol.domain.errors import DomainValidationError

_NETWORK_NAME_PATTERN = re.compile(r"[a-zA-Z0-9_-]{1,15}")
_MAPPER_NAME_PATTERN = re.compile(r"[a-zA-Z0-9_-]{1,64}")
_APP_NAME_PATTERN = re.compile(r"[a-z0-9_-]{1,64}")

_MIN_PORT = 1
_MAX_PORT = 65535
_MIN_CPU_PERIOD_US = 1_000
_MAX_CPU_PERIOD_US = 1_000_000
_DEFAULT_CPU_PERIOD_US = 100_000
_MIN_RAM_MIB = 256
_CONTROL_CHARS = ("\n", "\r", "\x00")
_ALLOWED_PROTOCOLS = ("tcp", "udp")

_FORBIDDEN_MOUNT_POINTS = frozenset(
    {
        Path("/"),
        Path("/bin"),
        Path("/boot"),
        Path("/dev"),
        Path("/etc"),
        Path("/lib"),
        Path("/proc"),
        Path("/root"),
        Path("/sbin"),
        Path("/sys"),
        Path("/usr"),
        Path("/var"),
    }
)


def _require_int(value: object, field_name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise DomainValidationError(f"{field_name} must be an integer")
    return value


def _require_int_in_range(value: object, field_name: str, min_value: int, max_value: int) -> None:
    number = _require_int(value, field_name)
    if number < min_value or number > max_value:
        raise DomainValidationError(f"{field_name} must be between {min_value} and {max_value}")


def _require_positive_int(value: object, field_name: str) -> None:
    number = _require_int(value, field_name)
    if number <= 0:
        raise DomainValidationError(f"{field_name} must be greater than 0")


def _require_pattern(value: object, field_name: str, pattern: re.Pattern[str]) -> None:
    if not isinstance(value, str) or pattern.fullmatch(value) is None:
        raise DomainValidationError(f"{field_name} does not match required pattern")


def _require_safe_absolute_path(value: object, field_name: str) -> Path:
    if not isinstance(value, Path):
        raise DomainValidationError(f"{field_name} must be a Path")
    if not value.is_absolute():
        raise DomainValidationError(f"{field_name} must be an absolute path")
    if ".." in value.parts:
        raise DomainValidationError(f"{field_name} must not contain '..'")
    raw = str(value)
    if any(ch in raw for ch in _CONTROL_CHARS):
        raise DomainValidationError(f"{field_name} must not contain control characters")
    return value


class ExecutionGroup(Enum):
    WINE_BOTTLES = "wine_bottles"
    PROTON_LUTRIS = "proton_lutris"
    KVM_WINAPPS = "kvm_winapps"


@dataclass(frozen=True, slots=True)
class FirewallPolicy:
    isolated_network_name: str
    inbound_port: int
    outbound_port: int
    allowed_outbound_ip: IPv4Address | IPv6Address | IPv4Network | IPv6Network | None = None
    protocol: Literal["tcp", "udp"] = "tcp"

    def __post_init__(self) -> None:
        _require_pattern(
            self.isolated_network_name,
            "isolated_network_name",
            _NETWORK_NAME_PATTERN,
        )
        _require_int_in_range(self.inbound_port, "inbound_port", _MIN_PORT, _MAX_PORT)
        _require_int_in_range(self.outbound_port, "outbound_port", _MIN_PORT, _MAX_PORT)
        if self.allowed_outbound_ip is not None and not isinstance(
            self.allowed_outbound_ip,
            (IPv4Address, IPv6Address, IPv4Network, IPv6Network),
        ):
            raise DomainValidationError(
                "allowed_outbound_ip must be an IPv4/IPv6 address, network, or None"
            )
        if self.protocol not in _ALLOWED_PROTOCOLS:
            raise DomainValidationError("protocol must be 'tcp' or 'udp'")


@dataclass(frozen=True, slots=True)
class ResourceLimits:
    pinned_vcpus: tuple[int, ...]
    cpu_quota_us: int
    ram_hard_limit_mib: int
    io_read_bytes_sec: int
    io_write_bytes_sec: int
    io_read_iops_sec: int
    io_write_iops_sec: int
    cpu_period_us: int = _DEFAULT_CPU_PERIOD_US

    def __post_init__(self) -> None:
        if not isinstance(self.pinned_vcpus, tuple) or len(self.pinned_vcpus) == 0:
            raise DomainValidationError("pinned_vcpus must be a non-empty tuple")
        for vcpu in self.pinned_vcpus:
            parsed_vcpu = _require_int(vcpu, "pinned_vcpus element")
            if parsed_vcpu < 0:
                raise DomainValidationError("pinned_vcpus elements must be >= 0")
        if len(set(self.pinned_vcpus)) != len(self.pinned_vcpus):
            raise DomainValidationError("pinned_vcpus must not contain duplicates")

        _require_int_in_range(
            self.cpu_period_us,
            "cpu_period_us",
            _MIN_CPU_PERIOD_US,
            _MAX_CPU_PERIOD_US,
        )
        max_quota = len(self.pinned_vcpus) * self.cpu_period_us
        _require_int_in_range(self.cpu_quota_us, "cpu_quota_us", 1, max_quota)

        ram_mib = _require_int(self.ram_hard_limit_mib, "ram_hard_limit_mib")
        if ram_mib < _MIN_RAM_MIB:
            raise DomainValidationError(f"ram_hard_limit_mib must be >= {_MIN_RAM_MIB}")

        _require_positive_int(self.io_read_bytes_sec, "io_read_bytes_sec")
        _require_positive_int(self.io_write_bytes_sec, "io_write_bytes_sec")
        _require_positive_int(self.io_read_iops_sec, "io_read_iops_sec")
        _require_positive_int(self.io_write_iops_sec, "io_write_iops_sec")


@dataclass(frozen=True, slots=True)
class LuksVolumeConfig:
    image_path: Path
    mapper_name: str
    mount_point: Path

    def __post_init__(self) -> None:
        _require_safe_absolute_path(self.image_path, "image_path")
        _require_pattern(self.mapper_name, "mapper_name", _MAPPER_NAME_PATTERN)
        mount_point = _require_safe_absolute_path(self.mount_point, "mount_point")
        if mount_point in _FORBIDDEN_MOUNT_POINTS:
            raise DomainValidationError("mount_point must not target a system directory")


@dataclass(frozen=True, slots=True)
class AppProfile:
    name: str
    group: ExecutionGroup
    executable: str
    firewall: FirewallPolicy
    resources: ResourceLimits
    storage: LuksVolumeConfig

    def __post_init__(self) -> None:
        _require_pattern(self.name, "name", _APP_NAME_PATTERN)
        if not isinstance(self.group, ExecutionGroup):
            raise DomainValidationError("group must be an ExecutionGroup")
        if not isinstance(self.executable, str) or self.executable.strip() == "":
            raise DomainValidationError("executable must be a non-empty string")
        if any(ch in self.executable for ch in _CONTROL_CHARS):
            raise DomainValidationError("executable must not contain control characters")
        if not isinstance(self.firewall, FirewallPolicy):
            raise DomainValidationError("firewall must be a FirewallPolicy")
        if not isinstance(self.resources, ResourceLimits):
            raise DomainValidationError("resources must be a ResourceLimits")
        if not isinstance(self.storage, LuksVolumeConfig):
            raise DomainValidationError("storage must be a LuksVolumeConfig")
