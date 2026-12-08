from ipaddress import IPv4Address
from pathlib import Path

import pytest

from raol.core.generators import generate_desktop_entry
from raol.domain import (
    AppProfile,
    DomainValidationError,
    ExecutionGroup,
    FirewallPolicy,
    LuksVolumeConfig,
    ResourceLimits,
)


def _sample_profile() -> AppProfile:
    return AppProfile(
        name="notepad-plus",
        group=ExecutionGroup.WINE_BOTTLES,
        executable="/mnt/raol/notepad/notepad++.exe",
        firewall=FirewallPolicy(
            isolated_network_name="raol-net0",
            inbound_port=8080,
            outbound_port=443,
            allowed_outbound_ip=IPv4Address("93.184.216.34"),
            protocol="tcp",
        ),
        resources=ResourceLimits(
            pinned_vcpus=(0, 1),
            cpu_quota_us=150000,
            ram_hard_limit_mib=2048,
            io_read_bytes_sec=104857600,
            io_write_bytes_sec=52428800,
            io_read_iops_sec=2000,
            io_write_iops_sec=1000,
        ),
        storage=LuksVolumeConfig(
            image_path=Path("/var/lib/raol/notepad.img"),
            mapper_name="raol_notepad",
            mount_point=Path("/mnt/raol/notepad"),
        ),
    )


def test_generate_desktop_entry_happy_path() -> None:
    content = generate_desktop_entry(
        _sample_profile(),
        Path("/etc/raol/profiles/notepad.toml"),
    )

    lines = content.splitlines()
    assert lines[0] == "[Desktop Entry]"
    assert "Version=1.0" in lines
    assert "Type=Application" in lines
    assert "Name=notepad-plus" in lines
    assert "Exec=raol launch /etc/raol/profiles/notepad.toml" in lines
    assert "Terminal=true" in lines


def test_generate_desktop_entry_quotes_paths_with_spaces_and_special_chars() -> None:
    content = generate_desktop_entry(
        _sample_profile(),
        Path("/home/user/My Profiles/app;id=1.toml"),
        raol_bin="/opt/raol bin/raol",
    )

    assert "Exec='/opt/raol bin/raol' launch '/home/user/My Profiles/app;id=1.toml'" in content


def test_generate_desktop_entry_rejects_relative_path() -> None:
    with pytest.raises(DomainValidationError, match="profile_path"):
        generate_desktop_entry(_sample_profile(), Path("profiles/notepad.toml"))


def test_generate_desktop_entry_rejects_parent_traversal() -> None:
    with pytest.raises(DomainValidationError, match="profile_path"):
        generate_desktop_entry(_sample_profile(), Path("/etc/raol/../secret.toml"))


def test_generate_desktop_entry_rejects_control_characters() -> None:
    with pytest.raises(DomainValidationError, match="profile_path"):
        generate_desktop_entry(_sample_profile(), Path("/etc/raol/app\nExec=evil.toml"))

    with pytest.raises(DomainValidationError, match="raol_bin"):
        generate_desktop_entry(
            _sample_profile(),
            Path("/etc/raol/app.toml"),
            raol_bin="raol\nEvil=1",
        )
