from dataclasses import FrozenInstanceError
from ipaddress import IPv4Address, IPv4Network, IPv6Address, IPv6Network
from pathlib import Path
from typing import Any

import pytest

from raol.domain import (
    AppProfile,
    DomainValidationError,
    ExecutionGroup,
    FirewallPolicy,
    LuksVolumeConfig,
    ResourceLimits,
)


def make_valid_firewall(**overrides: Any) -> FirewallPolicy:
    defaults: dict[str, Any] = {
        "isolated_network_name": "raol-net0",
        "inbound_port": 8080,
        "outbound_port": 443,
        "allowed_outbound_ip": IPv4Address("192.0.2.10"),
        "protocol": "tcp",
    }
    defaults.update(overrides)
    return FirewallPolicy(**defaults)


def make_valid_resources(**overrides: Any) -> ResourceLimits:
    defaults: dict[str, Any] = {
        "pinned_vcpus": (0, 1),
        "cpu_period_us": 100_000,
        "cpu_quota_us": 150_000,
        "ram_hard_limit_mib": 2048,
        "io_read_bytes_sec": 50_000_000,
        "io_write_bytes_sec": 25_000_000,
        "io_read_iops_sec": 1000,
        "io_write_iops_sec": 500,
    }
    defaults.update(overrides)
    return ResourceLimits(**defaults)


def make_valid_storage(**overrides: Any) -> LuksVolumeConfig:
    defaults: dict[str, Any] = {
        "image_path": Path("/var/lib/raol/images/app.img"),
        "mapper_name": "raol_app_vol",
        "mount_point": Path("/mnt/raol/app"),
    }
    defaults.update(overrides)
    return LuksVolumeConfig(**defaults)


def make_valid_profile(**overrides: Any) -> AppProfile:
    defaults: dict[str, Any] = {
        "name": "win-app_01",
        "group": ExecutionGroup.WINE_BOTTLES,
        "executable": "/mnt/raol/app/app.exe",
        "firewall": make_valid_firewall(),
        "resources": make_valid_resources(),
        "storage": make_valid_storage(),
    }
    defaults.update(overrides)
    return AppProfile(**defaults)


def test_domain_validation_error_inherits_from_value_error() -> None:
    assert issubclass(DomainValidationError, ValueError)


def test_execution_group_contains_expected_members() -> None:
    assert {
        ExecutionGroup.WINE_BOTTLES,
        ExecutionGroup.PROTON_LUTRIS,
        ExecutionGroup.KVM_WINAPPS,
    } == set(ExecutionGroup)


def test_firewall_policy_valid_cases() -> None:
    policy_ipv4 = make_valid_firewall(allowed_outbound_ip=IPv4Address("10.0.0.1"))
    assert policy_ipv4.protocol == "tcp"

    policy_ipv6 = make_valid_firewall(
        allowed_outbound_ip=IPv6Address("2001:db8::1"),
        protocol="udp",
    )
    assert policy_ipv6.protocol == "udp"

    policy_net4 = make_valid_firewall(allowed_outbound_ip=IPv4Network("192.0.2.0/24"))
    assert policy_net4.allowed_outbound_ip == IPv4Network("192.0.2.0/24")

    policy_net6 = make_valid_firewall(allowed_outbound_ip=IPv6Network("2001:db8::/32"))
    assert policy_net6.allowed_outbound_ip == IPv6Network("2001:db8::/32")

    policy_none = make_valid_firewall(allowed_outbound_ip=None)
    assert policy_none.allowed_outbound_ip is None


@pytest.mark.parametrize(
    "network_name",
    [
        "",
        "a" * 16,
        "net name",
        "net;rm",
        "net/0",
        "net0\n",
        "net.0",
    ],
)
def test_firewall_policy_rejects_invalid_network_name(network_name: str) -> None:
    with pytest.raises(DomainValidationError):
        make_valid_firewall(isolated_network_name=network_name)


@pytest.mark.parametrize("port", [0, -1, 65536, True, False])
def test_firewall_policy_rejects_invalid_ports(port: Any) -> None:
    with pytest.raises(DomainValidationError):
        make_valid_firewall(inbound_port=port)

    with pytest.raises(DomainValidationError):
        make_valid_firewall(outbound_port=port)


def test_firewall_policy_rejects_invalid_protocol_and_ip() -> None:
    with pytest.raises(DomainValidationError):
        make_valid_firewall(protocol="icmp")

    with pytest.raises(DomainValidationError):
        make_valid_firewall(allowed_outbound_ip="192.0.2.1")


def test_resource_limits_valid_boundary() -> None:
    limits = make_valid_resources(
        pinned_vcpus=(0, 2),
        cpu_period_us=100_000,
        cpu_quota_us=200_000,
        ram_hard_limit_mib=256,
        io_read_bytes_sec=1,
        io_write_bytes_sec=1,
        io_read_iops_sec=1,
        io_write_iops_sec=1,
    )
    assert limits.ram_hard_limit_mib == 256


@pytest.mark.parametrize(
    "pinned_vcpus",
    [
        (),
        (-1,),
        (0, -2),
        (1, 1),
        (True,),
    ],
)
def test_resource_limits_rejects_invalid_vcpus(pinned_vcpus: tuple[Any, ...]) -> None:
    with pytest.raises(DomainValidationError):
        make_valid_resources(pinned_vcpus=pinned_vcpus)


@pytest.mark.parametrize("cpu_period_us", [999, 1_000_001, 0, -100, True])
def test_resource_limits_rejects_invalid_cpu_period(cpu_period_us: Any) -> None:
    with pytest.raises(DomainValidationError):
        make_valid_resources(cpu_period_us=cpu_period_us)


@pytest.mark.parametrize("cpu_quota_us", [0, -1, 200_001, True])
def test_resource_limits_rejects_invalid_cpu_quota(cpu_quota_us: Any) -> None:
    with pytest.raises(DomainValidationError):
        make_valid_resources(
            pinned_vcpus=(0, 1),
            cpu_period_us=100_000,
            cpu_quota_us=cpu_quota_us,
        )


@pytest.mark.parametrize("ram_mib", [0, 255, -512, True])
def test_resource_limits_rejects_low_ram(ram_mib: Any) -> None:
    with pytest.raises(DomainValidationError):
        make_valid_resources(ram_hard_limit_mib=ram_mib)


@pytest.mark.parametrize(
    "field",
    [
        "io_read_bytes_sec",
        "io_write_bytes_sec",
        "io_read_iops_sec",
        "io_write_iops_sec",
    ],
)
@pytest.mark.parametrize("value", [0, -1, False])
def test_resource_limits_rejects_non_positive_io(field: str, value: Any) -> None:
    with pytest.raises(DomainValidationError):
        make_valid_resources(**{field: value})


def test_luks_volume_config_valid() -> None:
    config = make_valid_storage()
    assert config.mapper_name == "raol_app_vol"


@pytest.mark.parametrize(
    "image_path",
    [
        Path("relative/app.img"),
        Path("/var/lib/raol/../escape.img"),
        Path("/var/lib/raol/app\x00.img"),
    ],
)
def test_luks_volume_config_rejects_invalid_image_path(image_path: Path) -> None:
    with pytest.raises(DomainValidationError):
        make_valid_storage(image_path=image_path)


@pytest.mark.parametrize(
    "mapper_name",
    [
        "",
        "m" * 65,
        "bad name",
        "bad/name",
        "bad;cmd",
        "bad\nname",
        "bad.name",
    ],
)
def test_luks_volume_config_rejects_invalid_mapper_name(mapper_name: str) -> None:
    with pytest.raises(DomainValidationError):
        make_valid_storage(mapper_name=mapper_name)


@pytest.mark.parametrize(
    "mount_point",
    [
        Path("relative/mount"),
        Path("/mnt/raol/../etc"),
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
        Path("/mnt/raol\n"),
    ],
)
def test_luks_volume_config_rejects_invalid_or_system_mount_point(mount_point: Path) -> None:
    with pytest.raises(DomainValidationError):
        make_valid_storage(mount_point=mount_point)


def test_app_profile_valid() -> None:
    profile = make_valid_profile()
    assert profile.name == "win-app_01"


@pytest.mark.parametrize(
    "name",
    [
        "",
        "A" * 1,
        "UpperCase",
        "a" * 65,
        "app name",
        "app;id",
        "app\n",
    ],
)
def test_app_profile_rejects_invalid_name(name: str) -> None:
    with pytest.raises(DomainValidationError):
        make_valid_profile(name=name)


@pytest.mark.parametrize(
    "executable",
    [
        "",
        "   ",
        "/mnt/raol/app\n.exe",
        "/mnt/raol/app\r.exe",
        "/mnt/raol/app\x00.exe",
    ],
)
def test_app_profile_rejects_invalid_executable(executable: str) -> None:
    with pytest.raises(DomainValidationError):
        make_valid_profile(executable=executable)


def test_domain_models_are_immutable() -> None:
    firewall = make_valid_firewall()
    resources = make_valid_resources()
    storage = make_valid_storage()
    profile = make_valid_profile(firewall=firewall, resources=resources, storage=storage)

    mutations: tuple[tuple[object, str, object], ...] = (
        (firewall, "inbound_port", 9000),
        (resources, "ram_hard_limit_mib", 4096),
        (storage, "mapper_name", "other"),
        (profile, "name", "other"),
    )
    for instance, attr_name, new_value in mutations:
        with pytest.raises(FrozenInstanceError):
            setattr(instance, attr_name, new_value)
