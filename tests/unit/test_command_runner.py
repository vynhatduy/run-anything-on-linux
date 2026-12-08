import subprocess
from typing import Any

import pytest

from raol.adapters import (
    AdapterExecutionError,
    CommandResult,
    CommandRunnerProtocol,
    SubprocessCommandRunner,
)


def test_subprocess_command_runner_conforms_to_protocol() -> None:
    runner = SubprocessCommandRunner()
    assert isinstance(runner, CommandRunnerProtocol)


def test_subprocess_command_runner_executes_without_shell(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorded: dict[str, Any] = {}

    def fake_run(
        args: list[str],
        *,
        input: bytearray | bytes | None = None,
        shell: bool = True,
        capture_output: bool = False,
        check: bool = True,
    ) -> subprocess.CompletedProcess[bytes]:
        recorded["args"] = args
        recorded["input"] = input
        recorded["shell"] = shell
        recorded["capture_output"] = capture_output
        recorded["check"] = check
        return subprocess.CompletedProcess(args=args, returncode=0, stdout=b"ok", stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)

    runner = SubprocessCommandRunner()
    secret = bytearray(b"super-secret")
    result = runner.run(["cryptsetup", "luksOpen", "--key-file=-"], input_data=secret)

    assert result == CommandResult(returncode=0, stdout=b"ok", stderr=b"")
    assert recorded["args"] == ["cryptsetup", "luksOpen", "--key-file=-"]
    assert recorded["input"] == secret
    assert recorded["shell"] is False
    assert recorded["capture_output"] is True
    assert recorded["check"] is False


def test_subprocess_command_runner_wraps_os_error_without_leaking_input(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_run(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        raise FileNotFoundError("cryptsetup not found")

    monkeypatch.setattr(subprocess, "run", fake_run)

    runner = SubprocessCommandRunner()
    secret = bytearray(b"top-secret-passphrase")

    with pytest.raises(AdapterExecutionError) as exc_info:
        runner.run(["cryptsetup", "luksOpen"], input_data=secret)

    assert "top-secret-passphrase" not in str(exc_info.value)
