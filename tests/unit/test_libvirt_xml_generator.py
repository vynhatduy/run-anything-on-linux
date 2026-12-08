import xml.etree.ElementTree as ET
from ipaddress import IPv4Address
from pathlib import Path
from typing import Any

import pytest

from raol.core.generators import generate_domain_xml, generate_isolated_network_xml
from raol.domain import (
    AppProfile,
    DomainValidationError,
    ExecutionGroup,
    FirewallPolicy,
    LuksVolumeConfig,
    ResourceLimits,
)


def make_policy(**overrides: Any) -> FirewallPolicy:
    defaults: dict[str, Any] = {
        "isolated_network_name": "raol-net0",
        "inbound_port": 3389,
        "outbound_port": 443,
        "allowed_outbound_ip": IPv4Address("192.0.2.10"),
        "protocol": "tcp",
    }
    defaults.update(overrides)
    return FirewallPolicy(**defaults)


def make_profile(**overrides: Any) -> AppProfile:
    defaults: dict[str, Any] = {
        "name": "winapps-office",
        "group": ExecutionGroup.KVM_WINAPPS,
        "executable": "C:\\Program Files\\App\\app.exe",
        "firewall": make_policy(),
        "resources": ResourceLimits(
            pinned_vcpus=(2, 3),
            cpu_period_us=100_000,
            cpu_quota_us=150_000,
            ram_hard_limit_mib=4096,
            io_read_bytes_sec=100_000_000,
            io_write_bytes_sec=50_000_000,
            io_read_iops_sec=2000,
            io_write_iops_sec=1000,
        ),
        "storage": LuksVolumeConfig(
            image_path=Path("/var/lib/raol/images/win.img"),
            mapper_name="raol_win_vol",
            mount_point=Path("/mnt/raol/win"),
        ),
    }
    defaults.update(overrides)
    return AppProfile(**defaults)


def test_generate_isolated_network_xml_has_bridge_and_no_forward() -> None:
    xml_text = generate_isolated_network_xml(make_policy())
    root = ET.fromstring(xml_text)

    assert root.tag == "network"
    name_el = root.find("name")
    assert name_el is not None
    assert name_el.text == "raol-net0"

    bridge_el = root.find("bridge")
    assert bridge_el is not None
    assert bridge_el.attrib["name"] == "raol-net0"
    assert bridge_el.attrib["stp"] == "on"
    assert bridge_el.attrib["delay"] == "0"

    assert root.find("forward") is None


def test_generate_domain_xml_includes_cpu_mem_io_and_isolated_network() -> None:
    disk_source = Path("/mnt/raol/win/disk.qcow2")
    xml_text = generate_domain_xml(make_profile(), disk_source)
    root = ET.fromstring(xml_text)

    assert root.tag == "domain"
    assert root.attrib["type"] == "kvm"
    assert root.findtext("name") == "winapps-office"

    vcpu_el = root.find("vcpu")
    assert vcpu_el is not None
    assert vcpu_el.attrib["placement"] == "static"
    assert vcpu_el.text == "2"

    cputune = root.find("cputune")
    assert cputune is not None
    pins = cputune.findall("vcpupin")
    assert [(pin.attrib["vcpu"], pin.attrib["cpuset"]) for pin in pins] == [
        ("0", "2"),
        ("1", "3"),
    ]
    assert cputune.findtext("period") == "100000"
    assert cputune.findtext("quota") == "150000"

    memory_el = root.find("memory")
    current_memory_el = root.find("currentMemory")
    hard_limit_el = root.find("memtune/hard_limit")
    assert memory_el is not None and memory_el.text == "4096"
    assert memory_el.attrib["unit"] == "MiB"
    assert current_memory_el is not None and current_memory_el.text == "4096"
    assert hard_limit_el is not None and hard_limit_el.text == "4096"

    disk_source_el = root.find("devices/disk/source")
    disk_target_el = root.find("devices/disk/target")
    iotune_el = root.find("devices/disk/iotune")
    assert disk_source_el is not None
    assert disk_source_el.attrib["file"] == str(disk_source)
    assert disk_target_el is not None
    assert disk_target_el.attrib["bus"] == "virtio"
    assert iotune_el is not None
    assert iotune_el.findtext("read_bytes_sec") == "100000000"
    assert iotune_el.findtext("write_bytes_sec") == "50000000"
    assert iotune_el.findtext("read_iops_sec") == "2000"
    assert iotune_el.findtext("write_iops_sec") == "1000"

    iface_el = root.find("devices/interface")
    assert iface_el is not None
    assert iface_el.attrib["type"] == "network"
    iface_source_el = iface_el.find("source")
    iface_model_el = iface_el.find("model")
    assert iface_source_el is not None
    assert iface_source_el.attrib["network"] == "raol-net0"
    assert iface_model_el is not None
    assert iface_model_el.attrib["type"] == "virtio"


@pytest.mark.parametrize(
    "group",
    [ExecutionGroup.WINE_BOTTLES, ExecutionGroup.PROTON_LUTRIS],
)
def test_generate_domain_xml_rejects_non_kvm_execution_group(group: ExecutionGroup) -> None:
    profile = make_profile(group=group)
    with pytest.raises(DomainValidationError):
        generate_domain_xml(profile, Path("/mnt/raol/win/disk.qcow2"))


@pytest.mark.parametrize(
    "disk_source",
    [
        Path("relative/disk.qcow2"),
        Path("/mnt/raol/win/../escape.qcow2"),
        Path("/mnt/raol/win/disk\x00.qcow2"),
        Path("/mnt/raol/win/disk\n.qcow2"),
    ],
)
def test_generate_domain_xml_rejects_unsafe_disk_source(disk_source: Path) -> None:
    with pytest.raises(DomainValidationError):
        generate_domain_xml(make_profile(), disk_source)
