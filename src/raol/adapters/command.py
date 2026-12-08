import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from raol.adapters.errors import AdapterExecutionError


@dataclass(frozen=True, slots=True)
class CommandResult:
    returncode: int
    stdout: bytes
    stderr: bytes


@runtime_checkable
class CommandRunnerProtocol(Protocol):
    def run(
        self,
        args: Sequence[str],
        *,
        input_data: bytearray | bytes | None = None,
    ) -> CommandResult: ...


class SubprocessCommandRunner:
    def run(
        self,
        args: Sequence[str],
        *,
        input_data: bytearray | bytes | None = None,
    ) -> CommandResult:
        arg_list = list(args)
        try:
            completed = subprocess.run(
                arg_list,
                input=input_data,
                shell=False,
                capture_output=True,
                check=False,
            )
        except OSError as exc:
            command_name = arg_list[0] if arg_list else "<empty>"
            raise AdapterExecutionError(f"Failed to execute command '{command_name}'") from exc
        return CommandResult(
            returncode=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
        )
