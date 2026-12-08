from pathlib import Path

from raol.core.protocols import (
    CleanupAdapterProtocol,
    FirewallAdapterProtocol,
    HypervisorAdapterProtocol,
    LuksAdapterProtocol,
    MountAdapterProtocol,
    RuntimeAdapterProtocol,
)
from raol.domain import (
    AppProfile,
    ExecutionGroup,
    FirewallPolicy,
    LuksVolumeConfig,
    ResourceLimits,
)


class FakeLuksAdapter:
    def open_volume(self, config: LuksVolumeConfig, passphrase: bytearray) -> Path:
        return Path("/dev/mapper") / config.mapper_name

    def close_volume(self, mapper_name: str) -> None:
        return None


class FakeMountAdapter:
    def mount(self, config: LuksVolumeConfig) -> None:
        return None

    def unmount(self, mount_point: Path) -> None:
        return None


class FakeFirewallAdapter:
    def apply(self, policy: FirewallPolicy) -> None:
        return None

    def remove(self, isolated_network_name: str) -> None:
        return None


class FakeHypervisorAdapter:
    def start(self, profile: AppProfile) -> int:
        return 100

    def stop(self, profile_name: str) -> None:
        return None


class FakeRuntimeAdapter:
    def launch(self, profile: AppProfile) -> int:
        return 200

    def is_running(self, pid: int) -> bool:
        return False

    def terminate(self, pid: int) -> None:
        return None

    def get_exit_code(self, pid: int) -> int | None:
        return 0


class FakeCleanupAdapter:
    def zeroize_buffer(self, secret: bytearray) -> None:
        return None

    def drop_page_caches(self) -> None:
        return None


def test_system_protocols_accept_conforming_adapters() -> None:
    luks: LuksAdapterProtocol = FakeLuksAdapter()
    mount: MountAdapterProtocol = FakeMountAdapter()
    firewall: FirewallAdapterProtocol = FakeFirewallAdapter()
    hypervisor: HypervisorAdapterProtocol = FakeHypervisorAdapter()
    runtime: RuntimeAdapterProtocol = FakeRuntimeAdapter()
    cleanup: CleanupAdapterProtocol = FakeCleanupAdapter()

    storage = LuksVolumeConfig(
        image_path=Path("/var/lib/raol/app.img"),
        mapper_name="raol_vol",
        mount_point=Path("/mnt/raol"),
    )
    policy = FirewallPolicy(
        isolated_network_name="raol-net",
        inbound_port=8080,
        outbound_port=443,
        allowed_outbound_ip=None,
    )
    resources = ResourceLimits(
        pinned_vcpus=(0,),
        cpu_quota_us=100_000,
        ram_hard_limit_mib=512,
        io_read_bytes_sec=1024,
        io_write_bytes_sec=1024,
        io_read_iops_sec=100,
        io_write_iops_sec=100,
    )
    profile = AppProfile(
        name="demo",
        group=ExecutionGroup.WINE_BOTTLES,
        executable="/mnt/raol/app.exe",
        firewall=policy,
        resources=resources,
        storage=storage,
    )

    assert luks.open_volume(storage, bytearray(b"secret")) == Path("/dev/mapper/raol_vol")
    luks.close_volume(storage.mapper_name)
    mount.mount(storage)
    mount.unmount(storage.mount_point)
    firewall.apply(policy)
    firewall.remove(policy.isolated_network_name)
    assert hypervisor.start(profile) == 100
    hypervisor.stop(profile.name)
    assert runtime.launch(profile) == 200
    assert runtime.is_running(200) is False
    assert runtime.get_exit_code(200) == 0
    runtime.terminate(200)
    cleanup.zeroize_buffer(bytearray(b"secret"))
    cleanup.drop_page_caches()
