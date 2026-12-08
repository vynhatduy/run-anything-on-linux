import signal
from pathlib import Path
from types import FrameType

import pytest

from raol.core import (
    LifecycleExecutionError,
    LifecycleResult,
    LifecycleTeardownError,
    SecureLifecycleManager,
)
from raol.domain import (
    AppProfile,
    ExecutionGroup,
    FirewallPolicy,
    LuksVolumeConfig,
    ResourceLimits,
)


def _make_profile(group: ExecutionGroup) -> AppProfile:
    return AppProfile(
        name="winapp-test",
        group=group,
        executable="/mnt/raol/app.exe",
        firewall=FirewallPolicy(
            isolated_network_name="raol-net0",
            inbound_port=3389,
            outbound_port=443,
            allowed_outbound_ip=None,
        ),
        resources=ResourceLimits(
            pinned_vcpus=(0, 1),
            cpu_quota_us=150_000,
            ram_hard_limit_mib=2048,
            io_read_bytes_sec=10_485_760,
            io_write_bytes_sec=10_485_760,
            io_read_iops_sec=1000,
            io_write_iops_sec=1000,
        ),
        storage=LuksVolumeConfig(
            image_path=Path("/var/lib/raol/winapp.img"),
            mapper_name="raol_winapp",
            mount_point=Path("/mnt/raol"),
        ),
    )


class SpyLuksAdapter:
    def __init__(self, call_log: list[str], fail_open_error: Exception | None = None) -> None:
        self._call_log = call_log
        self._fail_open_error = fail_open_error

    def open_volume(self, config: LuksVolumeConfig, passphrase: bytearray) -> Path:
        self._call_log.append("luks.open_volume")
        if self._fail_open_error is not None:
            raise self._fail_open_error
        return Path("/dev/mapper") / config.mapper_name

    def close_volume(self, mapper_name: str) -> None:
        self._call_log.append("luks.close_volume")


class SpyMountAdapter:
    def __init__(
        self,
        call_log: list[str],
        fail_mount: bool = False,
        fail_unmount: bool = False,
    ) -> None:
        self._call_log = call_log
        self._fail_mount = fail_mount
        self._fail_unmount = fail_unmount

    def mount(self, config: LuksVolumeConfig) -> None:
        self._call_log.append("mount.mount")
        if self._fail_mount:
            raise RuntimeError("mount failed")

    def unmount(self, mount_point: Path) -> None:
        self._call_log.append("mount.unmount")
        if self._fail_unmount:
            raise RuntimeError("unmount failed")


class SpyFirewallAdapter:
    def __init__(self, call_log: list[str], fail_apply: bool = False) -> None:
        self._call_log = call_log
        self._fail_apply = fail_apply

    def apply(self, policy: FirewallPolicy) -> None:
        self._call_log.append("firewall.apply")
        if self._fail_apply:
            raise RuntimeError("firewall apply failed")

    def remove(self, isolated_network_name: str) -> None:
        self._call_log.append("firewall.remove")


class SpyHypervisorAdapter:
    def __init__(
        self,
        call_log: list[str],
        fail_start: bool = False,
        fail_stop: bool = False,
    ) -> None:
        self._call_log = call_log
        self._fail_start = fail_start
        self._fail_stop = fail_stop

    def start(self, profile: AppProfile) -> int:
        self._call_log.append("hypervisor.start")
        if self._fail_start:
            raise RuntimeError("hypervisor start failed")
        return 4242

    def stop(self, profile_name: str) -> None:
        self._call_log.append("hypervisor.stop")
        if self._fail_stop:
            raise RuntimeError("hypervisor stop failed")


class SpyRuntimeAdapter:
    def __init__(
        self,
        call_log: list[str],
        *,
        running_states: list[bool] | None = None,
        exit_code: int | None = 0,
        fail_launch: bool = False,
        interrupt_on_poll: bool = False,
    ) -> None:
        self._call_log = call_log
        self._running_states = list(running_states) if running_states is not None else [False]
        self._exit_code = exit_code
        self._fail_launch = fail_launch
        self._interrupt_on_poll = interrupt_on_poll
        self._still_alive = False

    def launch(self, profile: AppProfile) -> int:
        self._call_log.append("runtime.launch")
        if self._fail_launch:
            raise RuntimeError("runtime launch failed")
        self._still_alive = True
        return 9001

    def is_running(self, pid: int) -> bool:
        self._call_log.append("runtime.is_running")
        if self._interrupt_on_poll:
            self._interrupt_on_poll = False
            raise KeyboardInterrupt("user interrupted")
        if self._running_states:
            state = self._running_states.pop(0)
            self._still_alive = state
            return state
        return self._still_alive

    def terminate(self, pid: int) -> None:
        self._call_log.append("runtime.terminate")
        self._still_alive = False

    def get_exit_code(self, pid: int) -> int | None:
        self._call_log.append("runtime.get_exit_code")
        return self._exit_code


class SpyCleanupAdapter:
    def __init__(self, call_log: list[str], fail_drop_caches: bool = False) -> None:
        self._call_log = call_log
        self._fail_drop_caches = fail_drop_caches

    def zeroize_buffer(self, secret: bytearray) -> None:
        self._call_log.append("cleanup.zeroize_buffer")
        for index in range(len(secret)):
            secret[index] = 0

    def drop_page_caches(self) -> None:
        self._call_log.append("cleanup.drop_page_caches")
        if self._fail_drop_caches:
            raise RuntimeError("drop caches failed")


def _build_manager(
    call_log: list[str],
    *,
    luks: SpyLuksAdapter | None = None,
    mount: SpyMountAdapter | None = None,
    firewall: SpyFirewallAdapter | None = None,
    hypervisor: SpyHypervisorAdapter | None = None,
    runtime: SpyRuntimeAdapter | None = None,
    cleanup: SpyCleanupAdapter | None = None,
) -> SecureLifecycleManager:
    return SecureLifecycleManager(
        luks=luks or SpyLuksAdapter(call_log),
        mount=mount or SpyMountAdapter(call_log),
        firewall=firewall or SpyFirewallAdapter(call_log),
        hypervisor=hypervisor or SpyHypervisorAdapter(call_log),
        runtime=runtime or SpyRuntimeAdapter(call_log),
        cleanup=cleanup or SpyCleanupAdapter(call_log),
        poll_interval_seconds=0.0,
    )


def test_kvm_winapps_happy_path_and_immediate_zeroization() -> None:
    call_log: list[str] = []
    manager = _build_manager(
        call_log,
        runtime=SpyRuntimeAdapter(call_log, running_states=[True, False, False]),
    )
    profile = _make_profile(ExecutionGroup.KVM_WINAPPS)
    passphrase = bytearray(b"super-secret-passphrase")

    result = manager.run(
        profile,
        passphrase,
        disk_source=Path("/var/lib/raol/win11.qcow2"),
    )

    assert isinstance(result, LifecycleResult)
    assert result.profile_name == "winapp-test"
    assert result.exit_code == 0
    assert result.pid == 9001
    assert all(byte == 0 for byte in passphrase)

    assert call_log == [
        "luks.open_volume",
        "cleanup.zeroize_buffer",
        "mount.mount",
        "firewall.apply",
        "hypervisor.start",
        "runtime.launch",
        "runtime.is_running",
        "runtime.is_running",
        "runtime.get_exit_code",
        "runtime.is_running",
        "hypervisor.stop",
        "firewall.remove",
        "cleanup.drop_page_caches",
        "mount.unmount",
        "luks.close_volume",
        "cleanup.zeroize_buffer",
    ]
    assert call_log.index("cleanup.zeroize_buffer") < call_log.index("mount.mount")


@pytest.mark.parametrize(
    "group",
    [ExecutionGroup.WINE_BOTTLES, ExecutionGroup.PROTON_LUTRIS],
)
def test_non_kvm_groups_skip_hypervisor(group: ExecutionGroup) -> None:
    call_log: list[str] = []
    manager = _build_manager(call_log)
    profile = _make_profile(group)
    passphrase = bytearray(b"wine-proton-secret")

    result = manager.run(profile, passphrase)

    assert result.profile_name == "winapp-test"
    assert result.exit_code == 0
    assert result.pid == 9001
    assert "hypervisor.start" not in call_log
    assert "hypervisor.stop" not in call_log
    assert call_log == [
        "luks.open_volume",
        "cleanup.zeroize_buffer",
        "mount.mount",
        "firewall.apply",
        "runtime.launch",
        "runtime.is_running",
        "runtime.get_exit_code",
        "runtime.is_running",
        "firewall.remove",
        "cleanup.drop_page_caches",
        "mount.unmount",
        "luks.close_volume",
        "cleanup.zeroize_buffer",
    ]


def test_rollback_when_open_volume_fails_and_no_passphrase_leak() -> None:
    call_log: list[str] = []
    secret_text = "top-secret-password-123"
    passphrase = bytearray(secret_text.encode("utf-8"))
    manager = _build_manager(
        call_log,
        luks=SpyLuksAdapter(
            call_log,
            fail_open_error=RuntimeError(f"cryptsetup failed for {secret_text}"),
        ),
    )

    with pytest.raises(LifecycleExecutionError) as exc_info:
        manager.run(_make_profile(ExecutionGroup.WINE_BOTTLES), passphrase)

    assert secret_text not in str(exc_info.value)
    assert exc_info.value.__cause__ is None
    assert all(byte == 0 for byte in passphrase)
    assert call_log == [
        "luks.open_volume",
        "cleanup.zeroize_buffer",
        "cleanup.zeroize_buffer",
    ]


def test_partial_rollback_when_mount_fails() -> None:
    call_log: list[str] = []
    manager = _build_manager(call_log, mount=SpyMountAdapter(call_log, fail_mount=True))

    with pytest.raises(LifecycleExecutionError):
        manager.run(_make_profile(ExecutionGroup.WINE_BOTTLES), bytearray(b"secret"))

    assert call_log == [
        "luks.open_volume",
        "cleanup.zeroize_buffer",
        "mount.mount",
        "luks.close_volume",
        "cleanup.zeroize_buffer",
    ]


def test_partial_rollback_when_firewall_fails() -> None:
    call_log: list[str] = []
    manager = _build_manager(call_log, firewall=SpyFirewallAdapter(call_log, fail_apply=True))

    with pytest.raises(LifecycleExecutionError):
        manager.run(_make_profile(ExecutionGroup.WINE_BOTTLES), bytearray(b"secret"))

    assert call_log == [
        "luks.open_volume",
        "cleanup.zeroize_buffer",
        "mount.mount",
        "firewall.apply",
        "cleanup.drop_page_caches",
        "mount.unmount",
        "luks.close_volume",
        "cleanup.zeroize_buffer",
    ]


def test_partial_rollback_when_hypervisor_fails() -> None:
    call_log: list[str] = []
    manager = _build_manager(
        call_log,
        hypervisor=SpyHypervisorAdapter(call_log, fail_start=True),
    )

    with pytest.raises(LifecycleExecutionError):
        manager.run(_make_profile(ExecutionGroup.KVM_WINAPPS), bytearray(b"secret"))

    assert call_log == [
        "luks.open_volume",
        "cleanup.zeroize_buffer",
        "mount.mount",
        "firewall.apply",
        "hypervisor.start",
        "firewall.remove",
        "cleanup.drop_page_caches",
        "mount.unmount",
        "luks.close_volume",
        "cleanup.zeroize_buffer",
    ]


def test_partial_rollback_when_runtime_launch_fails() -> None:
    call_log: list[str] = []
    manager = _build_manager(call_log, runtime=SpyRuntimeAdapter(call_log, fail_launch=True))

    with pytest.raises(LifecycleExecutionError):
        manager.run(_make_profile(ExecutionGroup.KVM_WINAPPS), bytearray(b"secret"))

    assert call_log == [
        "luks.open_volume",
        "cleanup.zeroize_buffer",
        "mount.mount",
        "firewall.apply",
        "hypervisor.start",
        "runtime.launch",
        "hypervisor.stop",
        "firewall.remove",
        "cleanup.drop_page_caches",
        "mount.unmount",
        "luks.close_volume",
        "cleanup.zeroize_buffer",
    ]


def test_non_short_circuiting_teardown_collects_all_errors() -> None:
    call_log: list[str] = []
    manager = _build_manager(
        call_log,
        hypervisor=SpyHypervisorAdapter(call_log, fail_stop=True),
        cleanup=SpyCleanupAdapter(call_log, fail_drop_caches=True),
    )

    with pytest.raises(LifecycleTeardownError) as exc_info:
        manager.run(_make_profile(ExecutionGroup.KVM_WINAPPS), bytearray(b"secret"))

    error_steps = [step for step, _ in exc_info.value.errors]
    assert error_steps == ["hypervisor_stop", "drop_page_caches"]
    assert "firewall.remove" in call_log
    assert "mount.unmount" in call_log
    assert "luks.close_volume" in call_log
    assert call_log[-1] == "cleanup.zeroize_buffer"


def test_keyboard_interrupt_terminates_app_and_restores_signal_handlers() -> None:
    call_log: list[str] = []

    def custom_sigint(signum: int, frame: FrameType | None) -> None:
        return None

    def custom_sigterm(signum: int, frame: FrameType | None) -> None:
        return None

    previous_int = signal.signal(signal.SIGINT, custom_sigint)
    previous_term = signal.signal(signal.SIGTERM, custom_sigterm)
    try:
        manager = _build_manager(
            call_log,
            runtime=SpyRuntimeAdapter(
                call_log,
                running_states=[True, True],
                interrupt_on_poll=True,
            ),
        )

        with pytest.raises(KeyboardInterrupt):
            manager.run(_make_profile(ExecutionGroup.KVM_WINAPPS), bytearray(b"secret"))

        assert signal.getsignal(signal.SIGINT) is custom_sigint
        assert signal.getsignal(signal.SIGTERM) is custom_sigterm
        assert "runtime.terminate" in call_log
        assert "hypervisor.stop" in call_log
        assert "firewall.remove" in call_log
        assert "mount.unmount" in call_log
        assert "luks.close_volume" in call_log
    finally:
        signal.signal(signal.SIGINT, previous_int)
        signal.signal(signal.SIGTERM, previous_term)


def test_nonzero_child_exit_code_propagates_with_full_teardown() -> None:
    call_log: list[str] = []
    manager = _build_manager(
        call_log,
        runtime=SpyRuntimeAdapter(call_log, running_states=[True, False], exit_code=42),
    )
    profile = _make_profile(ExecutionGroup.KVM_WINAPPS)

    result = manager.run(profile, bytearray(b"secret"))

    assert result.exit_code == 42
    assert call_log == [
        "luks.open_volume",
        "cleanup.zeroize_buffer",
        "mount.mount",
        "firewall.apply",
        "hypervisor.start",
        "runtime.launch",
        "runtime.is_running",
        "runtime.is_running",
        "runtime.get_exit_code",
        "runtime.is_running",
        "hypervisor.stop",
        "firewall.remove",
        "cleanup.drop_page_caches",
        "mount.unmount",
        "luks.close_volume",
        "cleanup.zeroize_buffer",
    ]


def test_none_child_exit_code_falls_back_to_zero() -> None:
    call_log: list[str] = []
    manager = _build_manager(
        call_log,
        runtime=SpyRuntimeAdapter(call_log, running_states=[False], exit_code=None),
    )

    result = manager.run(_make_profile(ExecutionGroup.WINE_BOTTLES), bytearray(b"secret"))

    assert result.exit_code == 0
