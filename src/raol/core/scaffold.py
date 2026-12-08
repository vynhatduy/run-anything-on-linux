from pathlib import Path

from raol.domain import (
    AppProfile,
    DomainValidationError,
    ExecutionGroup,
    FirewallPolicy,
    LuksVolumeConfig,
    ResourceLimits,
)

_DEFAULT_INBOUND_PORT = 8080
_DEFAULT_OUTBOUND_PORT = 443
_DEFAULT_VCPUS = (0, 1)
_DEFAULT_CPU_PERIOD_US = 100_000
_DEFAULT_CPU_QUOTA_US = 150_000
_DEFAULT_RAM_MIB = 2048
_DEFAULT_KVM_RAM_MIB = 4096
_DEFAULT_IO_READ_BYTES_SEC = 104_857_600
_DEFAULT_IO_WRITE_BYTES_SEC = 52_428_800
_DEFAULT_IO_READ_IOPS_SEC = 2000
_DEFAULT_IO_WRITE_IOPS_SEC = 1000


def _escape_toml_string(value: str) -> str:
    escaped: list[str] = []
    for ch in value:
        if ch == "\\":
            escaped.append("\\\\")
        elif ch == '"':
            escaped.append('\\"')
        elif ch == "\b":
            escaped.append("\\b")
        elif ch == "\t":
            escaped.append("\\t")
        elif ch == "\n":
            escaped.append("\\n")
        elif ch == "\f":
            escaped.append("\\f")
        elif ch == "\r":
            escaped.append("\\r")
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            escaped.append(f"\\u{ord(ch):04x}")
        else:
            escaped.append(ch)
    return "".join(escaped)


def _format_toml_string(value: str) -> str:
    return f'"{_escape_toml_string(value)}"'


def _default_executable(name: str, group: ExecutionGroup, mount_point: Path) -> str:
    if group is ExecutionGroup.WINE_BOTTLES:
        return f"{mount_point}/app.exe"
    if group is ExecutionGroup.PROTON_LUTRIS:
        return f"lutris:rungameid/{name}"
    return f"winapps://{name}"


def build_default_profile(
    name: str,
    group: ExecutionGroup,
    *,
    image_path: Path | None = None,
    mount_point: Path | None = None,
    executable: str | None = None,
) -> AppProfile:
    if not isinstance(group, ExecutionGroup):
        raise DomainValidationError("group must be an ExecutionGroup")
    if not isinstance(name, str) or name == "":
        raise DomainValidationError("name must be a non-empty string")

    effective_mount_point = mount_point if mount_point is not None else Path(f"/mnt/raol/{name}")
    effective_image_path = (
        image_path if image_path is not None else Path(f"/var/lib/raol/{name}.img")
    )
    effective_executable = (
        executable
        if executable is not None
        else _default_executable(name, group, effective_mount_point)
    )
    ram_mib = _DEFAULT_KVM_RAM_MIB if group is ExecutionGroup.KVM_WINAPPS else _DEFAULT_RAM_MIB
    network_name = f"raol-{name[:10]}"
    mapper_name = f"raol_{name}"[:64]

    storage = LuksVolumeConfig(
        image_path=effective_image_path,
        mapper_name=mapper_name,
        mount_point=effective_mount_point,
    )
    firewall = FirewallPolicy(
        isolated_network_name=network_name,
        inbound_port=_DEFAULT_INBOUND_PORT,
        outbound_port=_DEFAULT_OUTBOUND_PORT,
        allowed_outbound_ip=None,
        protocol="tcp",
    )
    resources = ResourceLimits(
        pinned_vcpus=_DEFAULT_VCPUS,
        cpu_period_us=_DEFAULT_CPU_PERIOD_US,
        cpu_quota_us=_DEFAULT_CPU_QUOTA_US,
        ram_hard_limit_mib=ram_mib,
        io_read_bytes_sec=_DEFAULT_IO_READ_BYTES_SEC,
        io_write_bytes_sec=_DEFAULT_IO_WRITE_BYTES_SEC,
        io_read_iops_sec=_DEFAULT_IO_READ_IOPS_SEC,
        io_write_iops_sec=_DEFAULT_IO_WRITE_IOPS_SEC,
    )

    return AppProfile(
        name=name,
        group=group,
        executable=effective_executable,
        firewall=firewall,
        resources=resources,
        storage=storage,
    )


def render_profile_toml(profile: AppProfile) -> str:
    vcpus_list = ", ".join(str(vcpu) for vcpu in profile.resources.pinned_vcpus)
    lines = [
        f"name = {_format_toml_string(profile.name)}",
        f"group = {_format_toml_string(profile.group.value)}",
        f"executable = {_format_toml_string(profile.executable)}",
        "",
        "[firewall]",
        f"isolated_network_name = {_format_toml_string(profile.firewall.isolated_network_name)}",
        f"inbound_port = {profile.firewall.inbound_port}",
        f"outbound_port = {profile.firewall.outbound_port}",
    ]
    if profile.firewall.allowed_outbound_ip is not None:
        allowed_ip = _format_toml_string(str(profile.firewall.allowed_outbound_ip))
        lines.append(f"allowed_outbound_ip = {allowed_ip}")
    lines.extend(
        [
            f"protocol = {_format_toml_string(profile.firewall.protocol)}",
            "",
            "[resources]",
            f"pinned_vcpus = [{vcpus_list}]",
            f"cpu_period_us = {profile.resources.cpu_period_us}",
            f"cpu_quota_us = {profile.resources.cpu_quota_us}",
            f"ram_hard_limit_mib = {profile.resources.ram_hard_limit_mib}",
            f"io_read_bytes_sec = {profile.resources.io_read_bytes_sec}",
            f"io_write_bytes_sec = {profile.resources.io_write_bytes_sec}",
            f"io_read_iops_sec = {profile.resources.io_read_iops_sec}",
            f"io_write_iops_sec = {profile.resources.io_write_iops_sec}",
            "",
            "[storage]",
            f"image_path = {_format_toml_string(str(profile.storage.image_path))}",
            f"mapper_name = {_format_toml_string(profile.storage.mapper_name)}",
            f"mount_point = {_format_toml_string(str(profile.storage.mount_point))}",
            "",
        ]
    )
    return "\n".join(lines)
