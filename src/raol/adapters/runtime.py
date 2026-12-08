import os
import signal
import subprocess
from collections.abc import Callable
from typing import Any

from raol.adapters.errors import AdapterExecutionError
from raol.domain import AppProfile, DomainValidationError

_DEFAULT_TERMINATE_TIMEOUT_SECONDS = 5.0


def _validate_pid(pid: int) -> None:
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        raise DomainValidationError("pid must be a positive integer")


class SubprocessRuntimeAdapter:
    def __init__(
        self,
        popen_factory: Callable[..., Any] = subprocess.Popen,
        terminate_timeout_seconds: float = _DEFAULT_TERMINATE_TIMEOUT_SECONDS,
    ) -> None:
        self._popen_factory = popen_factory
        self._terminate_timeout_seconds = terminate_timeout_seconds
        self._processes: dict[int, Any] = {}
        self._exit_codes: dict[int, int] = {}

    def launch(self, profile: AppProfile) -> int:
        try:
            proc = self._popen_factory([profile.executable], shell=False)
        except OSError as exc:
            raise AdapterExecutionError(f"Failed to launch runtime for '{profile.name}'") from exc
        pid = getattr(proc, "pid", None)
        if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
            raise AdapterExecutionError("Spawned process did not provide a valid positive PID")
        self._exit_codes.pop(pid, None)
        self._processes[pid] = proc
        return pid

    def is_running(self, pid: int) -> bool:
        _validate_pid(pid)
        proc = self._processes.get(pid)
        if proc is not None:
            status = proc.poll()
            if status is None:
                return True
            self._exit_codes[pid] = int(status)
            self._processes.pop(pid, None)
            return False
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True

    def terminate(self, pid: int) -> None:
        _validate_pid(pid)
        proc = self._processes.pop(pid, None)
        if proc is not None:
            proc.terminate()
            try:
                returncode = proc.wait(timeout=self._terminate_timeout_seconds)
            except subprocess.TimeoutExpired:
                proc.kill()
                returncode = proc.wait()
            self._exit_codes[pid] = int(returncode)
            return
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        except OSError as exc:
            raise AdapterExecutionError(f"Failed to terminate process {pid}") from exc

    def get_exit_code(self, pid: int) -> int | None:
        _validate_pid(pid)
        if pid in self._exit_codes:
            return self._exit_codes[pid]
        proc = self._processes.get(pid)
        if proc is not None:
            status = proc.poll()
            if status is None:
                return None
            exit_code = int(status)
            self._exit_codes[pid] = exit_code
            self._processes.pop(pid, None)
            return exit_code
        return None
