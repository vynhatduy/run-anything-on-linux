import subprocess
from collections.abc import Sequence
from ipaddress import IPv4Address
from pathlib import Path

import pytest

from raol.adapters import (
    AdapterExecutionError,
    CommandResult,
    LibvirtHypervisorAdapter,
    LinuxMountAdapter,
    NftablesFirewallAdapter,
    SubprocessRuntimeAdapter,
)
from raol.core.protocols import (
    FirewallAdapterProtocol,
    HypervisorAdapterProtocol,
    MountAdapterProtocol,
    RuntimeAdapterProtocol,
)
from raol.domain import (
    AppProfile,
    DomainValidationError,
    ExecutionGroup,
    FirewallPolicy,
    LuksVolumeConfig,
    ResourceLimits,
)


class _RecordingRunner:
    def __init__(self, returncodes: Sequence[int] | None = None) -> None:
        self.calls: list[tuple[list[str], bytearray | bytes | None]] = []
        self._returncodes = list(returncodes) if returncodes is not None else []

    def run(
        self,
        args: Sequence[str],
        *,
        input_data: bytearray | bytes | None = None,
    ) -> CommandResult:
        self.calls.append((list(args), input_data))
        code = self._returncodes.pop(0) if self._returncodes else 0
        return CommandResult(returncode=code, stdout=b"", stderr=b"")


class _FakeProcess:
    def __init__(
        self,
        pid: int,
        *,
        poll_sequence: list[int | None] | None = None,
        wait_returncode: int = 0,
    ) -> None:
        self.pid = pid
        self._poll_sequence = list(poll_sequence) if poll_sequence is not None else [None]
        self._wait_returncode = wait_returncode
        self.terminated = False
        self.killed = False
        self.wait_calls = 0

    def poll(self) -> int | None:
        if len(self._poll_sequence) > 1:
            return self._poll_sequence.pop(0)
        return self._poll_sequence[0]

    def terminate(self) -> None:
        self.terminated = True

    def kill(self) -> None:
        self.killed = True

    def wait(self, timeout: float | None = None) -> int:
        self.wait_calls += 1
        return self._wait_returncode


def _sample_profile(group: ExecutionGroup = ExecutionGroup.WINE_BOTTLES) -> AppProfile:
    return AppProfile(
        name="notepad-plus",
        group=group,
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


def test_adapters_conform_to_core_protocols() -> None:
    runner = _RecordingRunner()
    assert isinstance(LinuxMountAdapter(runner), MountAdapterProtocol)
    assert isinstance(NftablesFirewallAdapter(runner), FirewallAdapterProtocol)
    assert isinstance(LibvirtHypervisorAdapter(runner), HypervisorAdapterProtocol)
    assert isinstance(SubprocessRuntimeAdapter(), RuntimeAdapterProtocol)


def test_linux_mount_adapter_mount_and_unmount() -> None:
    runner = _RecordingRunner()
    adapter = LinuxMountAdapter(runner)
    profile = _sample_profile()

    adapter.mount(profile.storage)
    adapter.unmount(profile.storage.mount_point)

    assert runner.calls == [
        (["mount", "/dev/mapper/raol_notepad", "/mnt/raol/notepad"], None),
        (["umount", "/mnt/raol/notepad"], None),
    ]


def test_linux_mount_adapter_failure_and_validation() -> None:
    runner = _RecordingRunner([1])
    adapter = LinuxMountAdapter(runner)
    profile = _sample_profile()

    with pytest.raises(AdapterExecutionError, match="mount failed"):
        adapter.mount(profile.storage)

    with pytest.raises(DomainValidationError, match="mount_point"):
        adapter.unmount(Path("relative/path"))

    failing_umount = LinuxMountAdapter(_RecordingRunner([32]))
    with pytest.raises(AdapterExecutionError, match="umount failed"):
        failing_umount.unmount(Path("/mnt/raol/notepad"))


def test_nftables_firewall_adapter_apply_and_remove() -> None:
    runner = _RecordingRunner()
    adapter = NftablesFirewallAdapter(runner)
    policy = _sample_profile().firewall

    adapter.apply(policy)
    adapter.remove(policy.isolated_network_name)

    assert len(runner.calls) == 2
    apply_args, apply_input = runner.calls[0]
    remove_args, remove_input = runner.calls[1]
    assert apply_args == ["nft", "-f", "-"]
    assert isinstance(apply_input, bytes)
    assert b"raol-net0" in apply_input
    assert remove_args == ["nft", "-f", "-"]
    assert isinstance(remove_input, bytes)
    assert b"delete table inet raol_raol-net0" in remove_input


def test_nftables_firewall_adapter_errors() -> None:
    adapter = NftablesFirewallAdapter(_RecordingRunner([1]))
    with pytest.raises(AdapterExecutionError, match="nft apply failed"):
        adapter.apply(_sample_profile().firewall)

    with pytest.raises(DomainValidationError, match="isolated_network_name"):
        adapter.remove("invalid network!")

    failing_remove = NftablesFirewallAdapter(_RecordingRunner([2]))
    with pytest.raises(AdapterExecutionError, match="nft remove failed"):
        failing_remove.remove("raol-net0")


def test_libvirt_hypervisor_adapter_start_and_stop() -> None:
    runner = _RecordingRunner()
    adapter = LibvirtHypervisorAdapter(runner)
    profile = _sample_profile(group=ExecutionGroup.KVM_WINAPPS)

    domain_id = adapter.start(profile)
    adapter.stop(profile.name)

    assert isinstance(domain_id, int)
    assert len(runner.calls) == 3
    assert runner.calls[0][0] == ["virsh", "net-create", "/dev/stdin"]
    assert isinstance(runner.calls[0][1], bytes)
    assert b"<network>" in runner.calls[0][1]
    assert runner.calls[1][0] == ["virsh", "create", "/dev/stdin"]
    assert isinstance(runner.calls[1][1], bytes)
    assert b"<domain" in runner.calls[1][1]
    assert runner.calls[2][0] == ["virsh", "destroy", "notepad-plus"]


def test_libvirt_hypervisor_adapter_errors() -> None:
    adapter = LibvirtHypervisorAdapter(_RecordingRunner([1]))
    with pytest.raises(AdapterExecutionError, match="virsh"):
        adapter.start(_sample_profile(group=ExecutionGroup.KVM_WINAPPS))

    with pytest.raises(DomainValidationError, match="profile_name"):
        adapter.stop("INVALID_NAME")

    failing_stop = LibvirtHypervisorAdapter(_RecordingRunner([1]))
    with pytest.raises(AdapterExecutionError, match="virsh destroy failed"):
        failing_stop.stop("notepad-plus")


def test_subprocess_runtime_adapter_lifecycle_with_injected_popen() -> None:
    spawned: list[tuple[list[str], dict[str, object]]] = []
    fake_proc = _FakeProcess(pid=4242, poll_sequence=[None, None, 0])

    def fake_popen(args: list[str], **kwargs: object) -> _FakeProcess:
        spawned.append((args, kwargs))
        return fake_proc

    adapter = SubprocessRuntimeAdapter(popen_factory=fake_popen)
    profile = _sample_profile()

    pid = adapter.launch(profile)
    assert pid == 4242
    assert spawned[0][0] == ["/mnt/raol/notepad/notepad++.exe"]
    assert spawned[0][1]["shell"] is False

    assert adapter.is_running(pid) is True
    assert adapter.get_exit_code(pid) is None
    assert adapter.is_running(pid) is False
    assert adapter.get_exit_code(pid) == 0

    failing_proc = _FakeProcess(pid=4343, poll_sequence=[None, None, 42])
    failing_adapter = SubprocessRuntimeAdapter(popen_factory=lambda args, **kwargs: failing_proc)
    failing_pid = failing_adapter.launch(profile)
    assert failing_adapter.is_running(failing_pid) is True
    assert failing_adapter.get_exit_code(failing_pid) is None
    assert failing_adapter.is_running(failing_pid) is False
    assert failing_adapter.get_exit_code(failing_pid) == 42

    term_proc = _FakeProcess(pid=4444, wait_returncode=143)
    term_adapter = SubprocessRuntimeAdapter(popen_factory=lambda args, **kwargs: term_proc)
    pid_two = term_adapter.launch(profile)
    term_adapter.terminate(pid_two)
    assert term_proc.terminated is True
    assert term_proc.wait_calls >= 1
    assert term_adapter.get_exit_code(pid_two) == 143
    assert term_adapter.get_exit_code(999999) is None


def test_subprocess_runtime_adapter_handles_timeout_and_os_error() -> None:
    class _StubbornProcess(_FakeProcess):
        def wait(self, timeout: float | None = None) -> int:
            self.wait_calls += 1
            if self.wait_calls == 1 and timeout is not None:
                raise subprocess.TimeoutExpired(cmd="app", timeout=timeout)
            return 0

    stubborn = _StubbornProcess(pid=5151)
    adapter = SubprocessRuntimeAdapter(popen_factory=lambda args, **kwargs: stubborn)
    pid = adapter.launch(_sample_profile())
    adapter.terminate(pid)
    assert stubborn.terminated is True
    assert stubborn.killed is True

    def failing_popen(args: list[str], **kwargs: object) -> _FakeProcess:
        raise OSError("No such file")

    failing_adapter = SubprocessRuntimeAdapter(popen_factory=failing_popen)
    with pytest.raises(AdapterExecutionError, match="Failed to launch"):
        failing_adapter.launch(_sample_profile())

    with pytest.raises(DomainValidationError, match="pid"):
        failing_adapter.is_running(0)

    with pytest.raises(DomainValidationError, match="pid"):
        failing_adapter.terminate(-1)

    with pytest.raises(DomainValidationError, match="pid"):
        failing_adapter.get_exit_code(0)
