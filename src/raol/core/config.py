import tomllib
from ipaddress import (
    IPv4Address,
    IPv4Network,
    IPv6Address,
    IPv6Network,
    ip_address,
    ip_network,
)
from pathlib import Path
from typing import Any, Literal, cast

from raol.domain import (
    AppProfile,
    DomainValidationError,
    ExecutionGroup,
    FirewallPolicy,
    LuksVolumeConfig,
    ResourceLimits,
)

_TOP_LEVEL_KEYS = frozenset({"name", "group", "executable", "firewall", "resources", "storage"})
_FIREWALL_KEYS = frozenset(
    {
        "isolated_network_name",
        "inbound_port",
        "outbound_port",
        "allowed_outbound_ip",
        "protocol",
    }
)
_RESOURCE_KEYS = frozenset(
    {
        "pinned_vcpus",
        "cpu_period_us",
        "cpu_quota_us",
        "ram_hard_limit_mib",
        "io_read_bytes_sec",
        "io_write_bytes_sec",
        "io_read_iops_sec",
        "io_write_iops_sec",
    }
)
_STORAGE_KEYS = frozenset({"image_path", "mapper_name", "mount_point"})
_DEFAULT_CPU_PERIOD_US = 100_000


def _reject_unknown_keys(table: dict[str, Any], allowed: frozenset[str], context: str) -> None:
    unknown = set(table.keys()) - allowed
    if unknown:
        joined = ", ".join(sorted(unknown))
        raise DomainValidationError(f"Unknown keys in {context}: {joined}")


def _require_table(data: dict[str, Any], key: str, allowed_keys: frozenset[str]) -> dict[str, Any]:
    if key not in data:
        raise DomainValidationError(f"Missing required section '{key}'")
    value = data[key]
    if not isinstance(value, dict):
        raise DomainValidationError(f"Section '{key}' must be a table")
    _reject_unknown_keys(value, allowed_keys, f"[{key}]")
    return value


def _require_str(data: dict[str, Any], key: str) -> str:
    if key not in data:
        raise DomainValidationError(f"Missing required field '{key}'")
    value = data[key]
    if not isinstance(value, str):
        raise DomainValidationError(f"{key} must be a string")
    return value


def _require_int(data: dict[str, Any], key: str) -> int:
    if key not in data:
        raise DomainValidationError(f"Missing required field '{key}'")
    value = data[key]
    if not isinstance(value, int) or isinstance(value, bool):
        raise DomainValidationError(f"{key} must be an integer")
    return value


def _require_path(data: dict[str, Any], key: str) -> Path:
    raw = _require_str(data, key)
    if raw.strip() == "":
        raise DomainValidationError(f"{key} must be a non-empty path string")
    return Path(raw)


def _parse_execution_group(raw: str) -> ExecutionGroup:
    try:
        return ExecutionGroup(raw)
    except ValueError as exc:
        raise DomainValidationError(f"Invalid group '{raw}'") from exc


def _parse_allowed_ip(
    raw: object,
) -> IPv4Address | IPv6Address | IPv4Network | IPv6Network | None:
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise DomainValidationError("allowed_outbound_ip must be a string")
    try:
        if "/" in raw:
            return ip_network(raw, strict=True)
        return ip_address(raw)
    except ValueError as exc:
        raise DomainValidationError(f"Invalid allowed_outbound_ip '{raw}'") from exc


def _parse_protocol(raw: object) -> Literal["tcp", "udp"]:
    if raw is None:
        return "tcp"
    if not isinstance(raw, str) or raw not in ("tcp", "udp"):
        raise DomainValidationError("protocol must be 'tcp' or 'udp'")
    return cast(Literal["tcp", "udp"], raw)


def _parse_vcpus(data: dict[str, Any]) -> tuple[int, ...]:
    if "pinned_vcpus" not in data:
        raise DomainValidationError("Missing required field 'pinned_vcpus'")
    raw = data["pinned_vcpus"]
    if not isinstance(raw, list):
        raise DomainValidationError("pinned_vcpus must be a list of integers")
    parsed: list[int] = []
    for item in raw:
        if not isinstance(item, int) or isinstance(item, bool):
            raise DomainValidationError("pinned_vcpus elements must be integers")
        parsed.append(item)
    return tuple(parsed)


def _parse_firewall(table: dict[str, Any]) -> FirewallPolicy:
    return FirewallPolicy(
        isolated_network_name=_require_str(table, "isolated_network_name"),
        inbound_port=_require_int(table, "inbound_port"),
        outbound_port=_require_int(table, "outbound_port"),
        allowed_outbound_ip=_parse_allowed_ip(table.get("allowed_outbound_ip")),
        protocol=_parse_protocol(table.get("protocol")),
    )


def _parse_resources(table: dict[str, Any]) -> ResourceLimits:
    cpu_period_us = _DEFAULT_CPU_PERIOD_US
    if "cpu_period_us" in table:
        cpu_period_us = _require_int(table, "cpu_period_us")
    return ResourceLimits(
        pinned_vcpus=_parse_vcpus(table),
        cpu_period_us=cpu_period_us,
        cpu_quota_us=_require_int(table, "cpu_quota_us"),
        ram_hard_limit_mib=_require_int(table, "ram_hard_limit_mib"),
        io_read_bytes_sec=_require_int(table, "io_read_bytes_sec"),
        io_write_bytes_sec=_require_int(table, "io_write_bytes_sec"),
        io_read_iops_sec=_require_int(table, "io_read_iops_sec"),
        io_write_iops_sec=_require_int(table, "io_write_iops_sec"),
    )


def _parse_storage(table: dict[str, Any]) -> LuksVolumeConfig:
    return LuksVolumeConfig(
        image_path=_require_path(table, "image_path"),
        mapper_name=_require_str(table, "mapper_name"),
        mount_point=_require_path(table, "mount_point"),
    )


def load_app_profile(path: Path) -> AppProfile:
    if not isinstance(path, Path):
        raise DomainValidationError("profile path must be a Path")
    try:
        with path.open("rb") as handle:
            raw_data = tomllib.load(handle)
    except OSError as exc:
        raise DomainValidationError(f"Cannot read profile file '{path}'") from exc
    except tomllib.TOMLDecodeError as exc:
        raise DomainValidationError(f"Invalid TOML syntax in '{path}'") from exc

    _reject_unknown_keys(raw_data, _TOP_LEVEL_KEYS, "profile root")

    name = _require_str(raw_data, "name")
    group = _parse_execution_group(_require_str(raw_data, "group"))
    executable = _require_str(raw_data, "executable")
    firewall = _parse_firewall(_require_table(raw_data, "firewall", _FIREWALL_KEYS))
    resources = _parse_resources(_require_table(raw_data, "resources", _RESOURCE_KEYS))
    storage = _parse_storage(_require_table(raw_data, "storage", _STORAGE_KEYS))

    return AppProfile(
        name=name,
        group=group,
        executable=executable,
        firewall=firewall,
        resources=resources,
        storage=storage,
    )
