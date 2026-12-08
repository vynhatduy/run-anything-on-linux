import xml.etree.ElementTree as ET
from pathlib import Path

from raol.domain import AppProfile, DomainValidationError, ExecutionGroup, FirewallPolicy

_CONTROL_CHARS = ("\n", "\r", "\x00")


def _append_text_element(
    parent: ET.Element,
    tag: str,
    text: str,
    attrib: dict[str, str] | None = None,
) -> ET.Element:
    element = ET.SubElement(parent, tag, attrib or {})
    element.text = text
    return element


def _validate_disk_source(disk_source: Path) -> Path:
    if not isinstance(disk_source, Path):
        raise DomainValidationError("disk_source must be a Path")
    if not disk_source.is_absolute():
        raise DomainValidationError("disk_source must be an absolute path")
    if ".." in disk_source.parts:
        raise DomainValidationError("disk_source must not contain '..'")
    raw = str(disk_source)
    if any(ch in raw for ch in _CONTROL_CHARS):
        raise DomainValidationError("disk_source must not contain control characters")
    return disk_source


def generate_isolated_network_xml(policy: FirewallPolicy) -> str:
    root = ET.Element("network")
    _append_text_element(root, "name", policy.isolated_network_name)
    ET.SubElement(
        root,
        "bridge",
        {
            "name": policy.isolated_network_name,
            "stp": "on",
            "delay": "0",
        },
    )
    return ET.tostring(root, encoding="unicode")


def generate_domain_xml(profile: AppProfile, disk_source: Path) -> str:
    if profile.group != ExecutionGroup.KVM_WINAPPS:
        raise DomainValidationError("generate_domain_xml requires ExecutionGroup.KVM_WINAPPS")
    validated_disk = _validate_disk_source(disk_source)
    resources = profile.resources

    root = ET.Element("domain", {"type": "kvm"})
    _append_text_element(root, "name", profile.name)

    ram_text = str(resources.ram_hard_limit_mib)
    _append_text_element(root, "memory", ram_text, {"unit": "MiB"})
    _append_text_element(root, "currentMemory", ram_text, {"unit": "MiB"})

    memtune = ET.SubElement(root, "memtune")
    _append_text_element(memtune, "hard_limit", ram_text, {"unit": "MiB"})

    _append_text_element(
        root,
        "vcpu",
        str(len(resources.pinned_vcpus)),
        {"placement": "static"},
    )

    cputune = ET.SubElement(root, "cputune")
    for guest_vcpu, host_cpu in enumerate(resources.pinned_vcpus):
        ET.SubElement(
            cputune,
            "vcpupin",
            {"vcpu": str(guest_vcpu), "cpuset": str(host_cpu)},
        )
    _append_text_element(cputune, "period", str(resources.cpu_period_us))
    _append_text_element(cputune, "quota", str(resources.cpu_quota_us))

    os_el = ET.SubElement(root, "os")
    _append_text_element(os_el, "type", "hvm", {"arch": "x86_64", "machine": "q35"})

    devices = ET.SubElement(root, "devices")

    disk = ET.SubElement(devices, "disk", {"type": "file", "device": "disk"})
    ET.SubElement(disk, "driver", {"name": "qemu", "type": "qcow2"})
    ET.SubElement(disk, "source", {"file": str(validated_disk)})
    ET.SubElement(disk, "target", {"dev": "vda", "bus": "virtio"})
    iotune = ET.SubElement(disk, "iotune")
    _append_text_element(iotune, "read_bytes_sec", str(resources.io_read_bytes_sec))
    _append_text_element(iotune, "write_bytes_sec", str(resources.io_write_bytes_sec))
    _append_text_element(iotune, "read_iops_sec", str(resources.io_read_iops_sec))
    _append_text_element(iotune, "write_iops_sec", str(resources.io_write_iops_sec))

    interface = ET.SubElement(devices, "interface", {"type": "network"})
    ET.SubElement(interface, "source", {"network": profile.firewall.isolated_network_name})
    ET.SubElement(interface, "model", {"type": "virtio"})

    return ET.tostring(root, encoding="unicode")
