import signal
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import FrameType
from typing import Any

from raol.core.errors import LifecycleExecutionError, LifecycleTeardownError
from raol.core.generators import (
    generate_domain_xml,
    generate_isolated_network_xml,
    generate_nftables_ruleset,
    generate_nftables_teardown,
)
from raol.core.protocols import (
    CleanupAdapterProtocol,
    FirewallAdapterProtocol,
    HypervisorAdapterProtocol,
    LuksAdapterProtocol,
    MountAdapterProtocol,
    RuntimeAdapterProtocol,
)
from raol.domain import AppProfile, ExecutionGroup

_SignalHandler = Callable[[int, FrameType | None], Any] | int | None


def _redact_secret(message: str, secret: bytearray) -> str:
    if not secret:
        return message
    sanitized = message
    decoded = secret.decode("utf-8", errors="ignore")
    if decoded and decoded in sanitized:
        sanitized = sanitized.replace(decoded, "[REDACTED]")
    raw_repr = repr(bytes(secret))
    if raw_repr in sanitized:
        sanitized = sanitized.replace(raw_repr, "[REDACTED]")
    return sanitized


@dataclass(frozen=True, slots=True)
class LifecycleResult:
    profile_name: str
    exit_code: int
    pid: int
    completed_steps: tuple[str, ...]
    teardown_steps: tuple[str, ...]


class SecureLifecycleManager:
    def __init__(
        self,
        luks: LuksAdapterProtocol,
        mount: MountAdapterProtocol,
        firewall: FirewallAdapterProtocol,
        hypervisor: HypervisorAdapterProtocol,
        runtime: RuntimeAdapterProtocol,
        cleanup: CleanupAdapterProtocol,
        *,
        poll_interval_seconds: float = 0.01,
    ) -> None:
        if poll_interval_seconds < 0:
            raise ValueError("poll_interval_seconds must be >= 0")
        self._luks = luks
        self._mount = mount
        self._firewall = firewall
        self._hypervisor = hypervisor
        self._runtime = runtime
        self._cleanup = cleanup
        self._poll_interval_seconds = poll_interval_seconds

    def run(
        self,
        profile: AppProfile,
        passphrase: bytearray,
        *,
        disk_source: Path | None = None,
    ) -> LifecycleResult:
        completed_steps: list[str] = []
        teardown_steps: list[str] = []
        teardown_errors: list[tuple[str, Exception]] = []

        luks_opened = False
        mounted = False
        firewall_applied = False
        vm_started = False
        pid: int | None = None
        exit_code = 0

        previous_handlers = self._install_signal_handlers()

        try:
            self._open_luks_and_zeroize(profile, passphrase)
            luks_opened = True
            completed_steps.extend(("luks_open", "zeroize_buffer"))

            self._run_step("mount", lambda: self._mount.mount(profile.storage))
            mounted = True
            completed_steps.append("mount")

            self._run_step(
                "firewall_apply",
                lambda: self._apply_firewall(profile),
            )
            firewall_applied = True
            completed_steps.append("firewall_apply")

            if profile.group == ExecutionGroup.KVM_WINAPPS:
                self._run_step(
                    "hypervisor_start",
                    lambda: self._start_hypervisor(profile, disk_source),
                )
                vm_started = True
                completed_steps.append("hypervisor_start")

            pid = self._launch_runtime(profile)
            completed_steps.append("runtime_launch")
            self._monitor_runtime(pid)
            completed_steps.append("runtime_wait")
            child_exit_code = self._runtime.get_exit_code(pid)
            exit_code = child_exit_code if child_exit_code is not None else 0
        finally:
            self._execute_teardown(
                profile=profile,
                passphrase=passphrase,
                pid=pid,
                vm_started=vm_started,
                firewall_applied=firewall_applied,
                mounted=mounted,
                luks_opened=luks_opened,
                teardown_steps=teardown_steps,
                teardown_errors=teardown_errors,
            )
            self._restore_signal_handlers(previous_handlers)

        if teardown_errors:
            raise LifecycleTeardownError(tuple(teardown_errors))

        return LifecycleResult(
            profile_name=profile.name,
            exit_code=exit_code,
            pid=pid,
            completed_steps=tuple(completed_steps),
            teardown_steps=tuple(teardown_steps),
        )

    def _open_luks_and_zeroize(self, profile: AppProfile, passphrase: bytearray) -> None:
        try:
            self._luks.open_volume(profile.storage, passphrase)
        except Exception as exc:
            sanitized = _redact_secret(str(exc), passphrase)
            raise LifecycleExecutionError(
                f"Lifecycle step 'luks_open' failed: {sanitized}"
            ) from None
        finally:
            self._cleanup.zeroize_buffer(passphrase)

    def _run_step(self, step_name: str, action: Callable[[], object]) -> None:
        try:
            action()
        except Exception as exc:
            raise LifecycleExecutionError(f"Lifecycle step '{step_name}' failed: {exc}") from exc

    def _apply_firewall(self, profile: AppProfile) -> None:
        generate_nftables_ruleset(profile.firewall)
        self._firewall.apply(profile.firewall)

    def _start_hypervisor(self, profile: AppProfile, disk_source: Path | None) -> None:
        effective_disk = disk_source if disk_source is not None else profile.storage.image_path
        generate_isolated_network_xml(profile.firewall)
        generate_domain_xml(profile, effective_disk)
        self._hypervisor.start(profile)

    def _launch_runtime(self, profile: AppProfile) -> int:
        try:
            return self._runtime.launch(profile)
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            raise LifecycleExecutionError(f"Lifecycle step 'runtime' failed: {exc}") from exc

    def _monitor_runtime(self, pid: int) -> None:
        try:
            while self._runtime.is_running(pid):
                if self._poll_interval_seconds > 0:
                    time.sleep(self._poll_interval_seconds)
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            raise LifecycleExecutionError(f"Lifecycle step 'runtime' failed: {exc}") from exc

    def _execute_teardown(
        self,
        *,
        profile: AppProfile,
        passphrase: bytearray,
        pid: int | None,
        vm_started: bool,
        firewall_applied: bool,
        mounted: bool,
        luks_opened: bool,
        teardown_steps: list[str],
        teardown_errors: list[tuple[str, Exception]],
    ) -> None:
        if pid is not None:
            self._run_teardown_step(
                "runtime_terminate",
                lambda: self._terminate_if_running(pid, teardown_steps),
                teardown_errors,
            )

        if vm_started:
            self._run_teardown_step(
                "hypervisor_stop",
                lambda: self._hypervisor.stop(profile.name),
                teardown_errors,
                teardown_steps=teardown_steps,
            )

        if firewall_applied:
            self._run_teardown_step(
                "firewall_remove",
                lambda: self._remove_firewall(profile),
                teardown_errors,
                teardown_steps=teardown_steps,
            )

        if mounted:
            self._run_teardown_step(
                "drop_page_caches",
                self._cleanup.drop_page_caches,
                teardown_errors,
                teardown_steps=teardown_steps,
            )
            self._run_teardown_step(
                "unmount",
                lambda: self._mount.unmount(profile.storage.mount_point),
                teardown_errors,
                teardown_steps=teardown_steps,
            )

        if luks_opened:
            self._run_teardown_step(
                "luks_close",
                lambda: self._luks.close_volume(profile.storage.mapper_name),
                teardown_errors,
                teardown_steps=teardown_steps,
            )

        self._run_teardown_step(
            "zeroize_buffer",
            lambda: self._cleanup.zeroize_buffer(passphrase),
            teardown_errors,
            teardown_steps=teardown_steps,
        )

    def _terminate_if_running(self, pid: int, teardown_steps: list[str]) -> None:
        if self._runtime.is_running(pid):
            self._runtime.terminate(pid)
            teardown_steps.append("runtime_terminate")

    def _remove_firewall(self, profile: AppProfile) -> None:
        generate_nftables_teardown(profile.firewall.isolated_network_name)
        self._firewall.remove(profile.firewall.isolated_network_name)

    def _run_teardown_step(
        self,
        step_name: str,
        action: Callable[[], object],
        teardown_errors: list[tuple[str, Exception]],
        *,
        teardown_steps: list[str] | None = None,
    ) -> None:
        try:
            action()
            if teardown_steps is not None:
                teardown_steps.append(step_name)
        except Exception as exc:
            teardown_errors.append((step_name, exc))

    def _install_signal_handlers(self) -> dict[int, _SignalHandler]:
        if threading.current_thread() is not threading.main_thread():
            return {}

        def _handle_signal(signum: int, frame: FrameType | None) -> None:
            raise KeyboardInterrupt(f"Interrupted by signal {signum}")

        previous: dict[int, _SignalHandler] = {}
        for sig in (signal.SIGINT, signal.SIGTERM):
            previous[sig] = signal.signal(sig, _handle_signal)
        return previous

    def _restore_signal_handlers(self, previous: dict[int, _SignalHandler]) -> None:
        if not previous or threading.current_thread() is not threading.main_thread():
            return
        for sig, handler in previous.items():
            signal.signal(sig, handler)
