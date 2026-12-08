import io
from pathlib import Path

import pytest

from raol.cli import build_lifecycle_manager, build_parser, main
from raol.core import LifecycleExecutionError, LifecycleResult, SecureLifecycleManager
from raol.domain import AppProfile


def _write_valid_profile(path: Path) -> Path:
    content = """
name = "notepad-plus"
group = "wine_bottles"
executable = "/mnt/raol/notepad/notepad++.exe"

[firewall]
isolated_network_name = "raol-net0"
inbound_port = 8080
outbound_port = 443
allowed_outbound_ip = "93.184.216.34"
protocol = "tcp"

[resources]
pinned_vcpus = [0, 1]
cpu_quota_us = 150000
ram_hard_limit_mib = 2048
io_read_bytes_sec = 104857600
io_write_bytes_sec = 52428800
io_read_iops_sec = 2000
io_write_iops_sec = 1000

[storage]
image_path = "/var/lib/raol/notepad.img"
mapper_name = "raol_notepad"
mount_point = "/mnt/raol/notepad"
""".strip()
    path.write_text(content, encoding="utf-8")
    return path


class _FakeLifecycleManager:
    def __init__(
        self,
        *,
        error_to_raise: Exception | None = None,
    ) -> None:
        self.calls: list[tuple[AppProfile, bytes, Path | None]] = []
        self._error_to_raise = error_to_raise

    def run(
        self,
        profile: AppProfile,
        passphrase: bytearray,
        *,
        disk_source: Path | None = None,
    ) -> LifecycleResult:
        self.calls.append((profile, bytes(passphrase), disk_source))
        if self._error_to_raise is not None:
            raise self._error_to_raise
        return LifecycleResult(
            profile_name=profile.name,
            exit_code=0,
            pid=9999,
            completed_steps=("luks_open", "runtime_wait"),
            teardown_steps=("unmount", "luks_close"),
        )


def test_build_lifecycle_manager_returns_secure_lifecycle_manager() -> None:
    manager = build_lifecycle_manager()
    assert isinstance(manager, SecureLifecycleManager)


def test_cli_does_not_expose_passphrase_flag() -> None:
    parser = build_parser()
    with pytest.raises(SystemExit) as exc_info:
        parser.parse_args(["launch", "app.toml", "--passphrase", "secret"])
    assert exc_info.value.code == 2


def test_cli_validate_success_and_failure(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    profile_path = _write_valid_profile(tmp_path / "app.toml")
    code = main(["validate", str(profile_path)])
    captured = capsys.readouterr()
    assert code == 0
    assert "notepad-plus" in captured.out

    bad_path = tmp_path / "bad.toml"
    bad_path.write_text("name = 123\n", encoding="utf-8")
    bad_code = main(["validate", str(bad_path)])
    bad_captured = capsys.readouterr()
    assert bad_code == 1
    assert bad_captured.err != ""


def test_cli_export_desktop_stdout_and_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    profile_path = _write_valid_profile(tmp_path / "app.toml")
    code = main(["export-desktop", str(profile_path)])
    captured = capsys.readouterr()
    assert code == 0
    assert "[Desktop Entry]" in captured.out
    assert "Name=notepad-plus" in captured.out

    desktop_out = tmp_path / "notepad.desktop"
    file_code = main(["export-desktop", str(profile_path), "--output", str(desktop_out)])
    file_captured = capsys.readouterr()
    assert file_code == 0
    assert desktop_out.exists()
    assert "[Desktop Entry]" in desktop_out.read_text(encoding="utf-8")
    assert str(desktop_out) in file_captured.out


def test_cli_launch_with_passphrase_stdin_and_disk_source(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    profile_path = _write_valid_profile(tmp_path / "app.toml")
    disk_path = tmp_path / "win11.qcow2"
    fake_manager = _FakeLifecycleManager()

    code = main(
        ["launch", str(profile_path), "--disk-source", str(disk_path), "--passphrase-stdin"],
        manager_factory=lambda: fake_manager,
        stdin=io.StringIO("ultra-secret-pass\n"),
    )
    captured = capsys.readouterr()

    assert code == 0
    assert len(fake_manager.calls) == 1
    profile, seen_secret, seen_disk = fake_manager.calls[0]
    assert profile.name == "notepad-plus"
    assert seen_secret == b"ultra-secret-pass"
    assert seen_disk == disk_path
    assert "ultra-secret-pass" not in captured.out
    assert "ultra-secret-pass" not in captured.err


def test_cli_launch_with_prompt_and_zero_leak_on_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    profile_path = _write_valid_profile(tmp_path / "app.toml")
    secret = "TopSecret#991"
    fake_manager = _FakeLifecycleManager(
        error_to_raise=LifecycleExecutionError(f"failed with secret {secret}"),
    )

    code = main(
        ["launch", str(profile_path)],
        manager_factory=lambda: fake_manager,
        passphrase_prompt=lambda _prompt: secret,
    )
    captured = capsys.readouterr()

    assert code == 1
    assert secret not in captured.out
    assert secret not in captured.err
    assert "[REDACTED]" in captured.err


def test_cli_launch_rejects_empty_passphrase(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    profile_path = _write_valid_profile(tmp_path / "app.toml")
    fake_manager = _FakeLifecycleManager()

    code = main(
        ["launch", str(profile_path), "--passphrase-stdin"],
        manager_factory=lambda: fake_manager,
        stdin=io.StringIO("\n"),
    )
    captured = capsys.readouterr()

    assert code == 1
    assert len(fake_manager.calls) == 0
    assert "Passphrase must not be empty" in captured.err
