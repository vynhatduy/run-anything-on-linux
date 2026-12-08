from collections.abc import Sequence
from pathlib import Path

import pytest

from raol.adapters import AdapterExecutionError, CommandResult, CryptsetupLuksAdapter
from raol.core.protocols import LuksAdapterProtocol
from raol.domain import DomainValidationError, LuksVolumeConfig


class RecordingRunner:
    def __init__(self, result: CommandResult) -> None:
        self.result = result
        self.calls: list[tuple[list[str], bytearray | bytes | None]] = []

    def run(
        self,
        args: Sequence[str],
        *,
        input_data: bytearray | bytes | None = None,
    ) -> CommandResult:
        self.calls.append((list(args), input_data))
        return self.result


def make_volume_config() -> LuksVolumeConfig:
    return LuksVolumeConfig(
        image_path=Path("/var/lib/raol/images/app.img"),
        mapper_name="raol_app_vol",
        mount_point=Path("/mnt/raol/app"),
    )


def test_cryptsetup_luks_adapter_conforms_to_protocol() -> None:
    runner = RecordingRunner(CommandResult(returncode=0, stdout=b"", stderr=b""))
    adapter = CryptsetupLuksAdapter(runner=runner)
    assert isinstance(adapter, LuksAdapterProtocol)


def test_open_volume_passes_passphrase_only_via_input_data_and_returns_mapper_path() -> None:
    runner = RecordingRunner(CommandResult(returncode=0, stdout=b"", stderr=b""))
    adapter = CryptsetupLuksAdapter(
        runner=runner,
        cryptsetup_bin="/sbin/cryptsetup",
        mapper_dir=Path("/dev/mapper"),
    )
    config = make_volume_config()
    passphrase = bytearray(b"my-ram-only-passphrase")

    mapper_path = adapter.open_volume(config, passphrase)

    assert mapper_path == Path("/dev/mapper/raol_app_vol")
    assert len(runner.calls) == 1
    args, input_data = runner.calls[0]
    assert args == [
        "/sbin/cryptsetup",
        "luksOpen",
        "--key-file=-",
        "/var/lib/raol/images/app.img",
        "raol_app_vol",
    ]
    assert input_data is passphrase
    assert all("my-ram-only-passphrase" not in arg for arg in args)


def test_open_volume_rejects_empty_or_non_bytearray_passphrase() -> None:
    runner = RecordingRunner(CommandResult(returncode=0, stdout=b"", stderr=b""))
    adapter = CryptsetupLuksAdapter(runner=runner)
    config = make_volume_config()

    with pytest.raises(DomainValidationError):
        adapter.open_volume(config, bytearray())

    with pytest.raises(DomainValidationError):
        adapter.open_volume(config, b"immutable-bytes")  # type: ignore[arg-type]

    assert runner.calls == []


def test_open_volume_failure_does_not_leak_passphrase() -> None:
    runner = RecordingRunner(
        CommandResult(returncode=2, stdout=b"", stderr=b"No key available with this passphrase.")
    )
    adapter = CryptsetupLuksAdapter(runner=runner)
    config = make_volume_config()
    passphrase = bytearray(b"ultra-secret-key-123")

    with pytest.raises(AdapterExecutionError) as exc_info:
        adapter.open_volume(config, passphrase)

    assert "ultra-secret-key-123" not in str(exc_info.value)


def test_close_volume_runs_cryptsetup_luks_close() -> None:
    runner = RecordingRunner(CommandResult(returncode=0, stdout=b"", stderr=b""))
    adapter = CryptsetupLuksAdapter(runner=runner)

    adapter.close_volume("raol_app_vol")

    assert runner.calls == [(["cryptsetup", "luksClose", "raol_app_vol"], None)]


@pytest.mark.parametrize(
    "invalid_mapper",
    [
        "",
        "m" * 65,
        "bad name",
        "bad;rm",
        "bad/name",
        "bad\nname",
        "bad.name",
    ],
)
def test_close_volume_rejects_invalid_mapper_name(invalid_mapper: str) -> None:
    runner = RecordingRunner(CommandResult(returncode=0, stdout=b"", stderr=b""))
    adapter = CryptsetupLuksAdapter(runner=runner)

    with pytest.raises(DomainValidationError):
        adapter.close_volume(invalid_mapper)

    assert runner.calls == []


def test_close_volume_raises_adapter_execution_error_on_nonzero_exit() -> None:
    runner = RecordingRunner(CommandResult(returncode=1, stdout=b"", stderr=b"Device busy"))
    adapter = CryptsetupLuksAdapter(runner=runner)

    with pytest.raises(AdapterExecutionError):
        adapter.close_volume("raol_app_vol")
