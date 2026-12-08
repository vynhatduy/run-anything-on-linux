from ipaddress import IPv4Address, IPv4Network, IPv6Address
from pathlib import Path

import pytest

from raol.core import load_app_profile
from raol.domain import AppProfile, DomainValidationError, ExecutionGroup


def _valid_toml_content() -> str:
    return """
name = "notepad-plus"
group = "wine_bottles"
executable = "/mnt/raol/notepad/drive_c/Program Files/Notepad++/notepad++.exe"

[firewall]
isolated_network_name = "raol-net0"
inbound_port = 8080
outbound_port = 443
allowed_outbound_ip = "93.184.216.34"
protocol = "tcp"

[resources]
pinned_vcpus = [0, 1]
cpu_period_us = 100000
cpu_quota_us = 150000
ram_hard_limit_mib = 2048
io_read_bytes_sec = 104857600
io_write_bytes_sec = 52428800
io_read_iops_sec = 2000
io_write_iops_sec = 1000

[storage]
image_path = "/var/lib/raol/images/notepad.img"
mapper_name = "raol_notepad"
mount_point = "/mnt/raol/notepad"
""".strip()


def test_load_app_profile_happy_path_with_ip_address(tmp_path: Path) -> None:
    profile_path = tmp_path / "notepad.toml"
    profile_path.write_text(_valid_toml_content(), encoding="utf-8")

    profile = load_app_profile(profile_path)

    assert isinstance(profile, AppProfile)
    assert profile.name == "notepad-plus"
    assert profile.group == ExecutionGroup.WINE_BOTTLES
    assert profile.executable == "/mnt/raol/notepad/drive_c/Program Files/Notepad++/notepad++.exe"
    assert profile.firewall.isolated_network_name == "raol-net0"
    assert profile.firewall.inbound_port == 8080
    assert profile.firewall.outbound_port == 443
    assert profile.firewall.allowed_outbound_ip == IPv4Address("93.184.216.34")
    assert profile.firewall.protocol == "tcp"
    assert profile.resources.pinned_vcpus == (0, 1)
    assert profile.resources.cpu_period_us == 100000
    assert profile.resources.cpu_quota_us == 150000
    assert profile.resources.ram_hard_limit_mib == 2048
    assert profile.storage.image_path == Path("/var/lib/raol/images/notepad.img")
    assert profile.storage.mapper_name == "raol_notepad"
    assert profile.storage.mount_point == Path("/mnt/raol/notepad")


def test_load_app_profile_supports_cidr_network_and_optional_defaults(tmp_path: Path) -> None:
    content = """
name = "winbox"
group = "kvm_winapps"
executable = "C:\\\\winbox.exe"

[firewall]
isolated_network_name = "raol-kvm0"
inbound_port = 5900
outbound_port = 8443
allowed_outbound_ip = "10.20.0.0/16"

[resources]
pinned_vcpus = [2]
cpu_quota_us = 50000
ram_hard_limit_mib = 4096
io_read_bytes_sec = 1048576
io_write_bytes_sec = 1048576
io_read_iops_sec = 500
io_write_iops_sec = 500

[storage]
image_path = "/var/lib/raol/images/winbox.img"
mapper_name = "raol_winbox"
mount_point = "/mnt/raol/winbox"
""".strip()
    profile_path = tmp_path / "winbox.toml"
    profile_path.write_text(content, encoding="utf-8")

    profile = load_app_profile(profile_path)

    assert profile.group == ExecutionGroup.KVM_WINAPPS
    assert profile.firewall.allowed_outbound_ip == IPv4Network("10.20.0.0/16")
    assert profile.firewall.protocol == "tcp"
    assert profile.resources.cpu_period_us == 100000


def test_load_app_profile_supports_ipv6_and_omitted_allowed_ip(tmp_path: Path) -> None:
    content = """
name = "offline-app"
group = "proton_lutris"
executable = "/mnt/raol/game/game.exe"

[firewall]
isolated_network_name = "raol-net1"
inbound_port = 7000
outbound_port = 7001
protocol = "udp"

[resources]
pinned_vcpus = [0]
cpu_quota_us = 100000
ram_hard_limit_mib = 1024
io_read_bytes_sec = 1000
io_write_bytes_sec = 1000
io_read_iops_sec = 100
io_write_iops_sec = 100

[storage]
image_path = "/var/lib/raol/images/game.img"
mapper_name = "raol_game"
mount_point = "/mnt/raol/game"
""".strip()
    profile_path = tmp_path / "offline.toml"
    profile_path.write_text(content, encoding="utf-8")

    profile = load_app_profile(profile_path)
    assert profile.firewall.allowed_outbound_ip is None
    assert profile.firewall.protocol == "udp"

    ipv6_content = content.replace('protocol = "udp"', 'allowed_outbound_ip = "2001:db8::1"')
    profile_v6_path = tmp_path / "v6.toml"
    profile_v6_path.write_text(ipv6_content, encoding="utf-8")
    profile_v6 = load_app_profile(profile_v6_path)
    assert profile_v6.firewall.allowed_outbound_ip == IPv6Address("2001:db8::1")


def test_load_app_profile_missing_file_raises_domain_validation_error(tmp_path: Path) -> None:
    with pytest.raises(DomainValidationError, match="Cannot read profile"):
        load_app_profile(tmp_path / "missing.toml")


def test_load_app_profile_directory_raises_domain_validation_error(tmp_path: Path) -> None:
    with pytest.raises(DomainValidationError, match="Cannot read profile"):
        load_app_profile(tmp_path)


def test_load_app_profile_invalid_toml_raises_domain_validation_error(tmp_path: Path) -> None:
    bad_path = tmp_path / "bad.toml"
    bad_path.write_text("name = [unclosed", encoding="utf-8")

    with pytest.raises(DomainValidationError, match="Invalid TOML"):
        load_app_profile(bad_path)


def test_load_app_profile_rejects_bool_for_int_fields(tmp_path: Path) -> None:
    bad_port = _valid_toml_content().replace("inbound_port = 8080", "inbound_port = true")
    path_port = tmp_path / "bool_port.toml"
    path_port.write_text(bad_port, encoding="utf-8")

    with pytest.raises(DomainValidationError, match="inbound_port"):
        load_app_profile(path_port)

    bad_vcpu = _valid_toml_content().replace("pinned_vcpus = [0, 1]", "pinned_vcpus = [true, 1]")
    path_vcpu = tmp_path / "bool_vcpu.toml"
    path_vcpu.write_text(bad_vcpu, encoding="utf-8")

    with pytest.raises(DomainValidationError, match="pinned_vcpus"):
        load_app_profile(path_vcpu)


def test_load_app_profile_rejects_invalid_group_and_invalid_ip(tmp_path: Path) -> None:
    bad_group = _valid_toml_content().replace('group = "wine_bottles"', 'group = "docker"')
    path_group = tmp_path / "bad_group.toml"
    path_group.write_text(bad_group, encoding="utf-8")

    with pytest.raises(DomainValidationError, match="group"):
        load_app_profile(path_group)

    bad_ip = _valid_toml_content().replace(
        'allowed_outbound_ip = "93.184.216.34"',
        'allowed_outbound_ip = "not-an-ip"',
    )
    path_ip = tmp_path / "bad_ip.toml"
    path_ip.write_text(bad_ip, encoding="utf-8")

    with pytest.raises(DomainValidationError, match="allowed_outbound_ip"):
        load_app_profile(path_ip)


def test_load_app_profile_rejects_missing_section_and_unknown_key(tmp_path: Path) -> None:
    no_storage = _valid_toml_content().split("[storage]")[0]
    path_missing = tmp_path / "missing_storage.toml"
    path_missing.write_text(no_storage, encoding="utf-8")

    with pytest.raises(DomainValidationError, match="storage"):
        load_app_profile(path_missing)

    with_unknown = _valid_toml_content() + '\nextra_field = "oops"\n'
    path_unknown = tmp_path / "unknown.toml"
    path_unknown.write_text(with_unknown, encoding="utf-8")

    with pytest.raises(DomainValidationError, match="Unknown"):
        load_app_profile(path_unknown)


def test_load_app_profile_rejects_relative_storage_path(tmp_path: Path) -> None:
    rel_img = _valid_toml_content().replace(
        'image_path = "/var/lib/raol/images/notepad.img"',
        'image_path = "relative/notepad.img"',
    )
    path_rel = tmp_path / "rel.toml"
    path_rel.write_text(rel_img, encoding="utf-8")

    with pytest.raises(DomainValidationError, match="image_path"):
        load_app_profile(path_rel)
