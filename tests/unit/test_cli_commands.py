import io
import json
from pathlib import Path

import pytest

from raol.cli import build_lifecycle_manager, build_parser, main
from raol.core import (
    LifecycleExecutionError,
    LifecycleResult,
    ProvisionConfig,
    ProvisionResult,
    SecureLifecycleManager,
    build_default_profile,
    load_app_profile,
)
from raol.domain import AppProfile, ExecutionGroup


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
        exit_code: int = 0,
    ) -> None:
        self.calls: list[tuple[AppProfile, bytes, Path | None]] = []
        self._error_to_raise = error_to_raise
        self._exit_code = exit_code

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
            exit_code=self._exit_code,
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
    assert "Session completed for notepad-plus (exit_code=0)" in captured.out


def test_cli_launch_propagates_nonzero_exit_code(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    profile_path = _write_valid_profile(tmp_path / "app.toml")
    fake_manager = _FakeLifecycleManager(exit_code=42)

    code = main(
        ["launch", str(profile_path), "--passphrase-stdin"],
        manager_factory=lambda: fake_manager,
        stdin=io.StringIO("ultra-secret-pass\n"),
    )
    captured = capsys.readouterr()

    assert code == 42
    assert "Session completed for notepad-plus (exit_code=42)" in captured.out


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


class _FakeCliProbe:
    def __init__(
        self,
        *,
        commands: set[str],
        existing_paths: set[Path] | None = None,
        rw_paths: set[Path] | None = None,
        euid: int = 0,
    ) -> None:
        self._commands = commands
        self._existing_paths = existing_paths if existing_paths is not None else set()
        self._rw_paths = rw_paths if rw_paths is not None else set()
        self._euid = euid

    def which(self, command: str) -> str | None:
        if command in self._commands:
            return f"/usr/bin/{command}"
        return None

    def path_exists(self, path: Path) -> bool:
        return path in self._existing_paths

    def path_readable_writable(self, path: Path) -> bool:
        return path in self._rw_paths

    def geteuid(self) -> int:
        return self._euid


def test_cli_doctor_text_and_json_exit_codes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    healthy_probe = _FakeCliProbe(
        commands={"cryptsetup", "mount", "umount", "nft", "virsh", "wine", "lutris"},
        existing_paths={Path("/dev/kvm")},
        rw_paths={Path("/dev/kvm")},
        euid=0,
    )
    ok_code = main(["doctor"], probe=healthy_probe)
    ok_captured = capsys.readouterr()
    assert ok_code == 0
    assert "cryptsetup" in ok_captured.out

    json_code = main(
        ["doctor", "--group", "kvm_winapps", "--json"],
        probe=healthy_probe,
    )
    json_captured = capsys.readouterr()
    assert json_code == 0
    payload = json.loads(json_captured.out)
    assert payload["ok"] is True
    assert payload["group"] == ExecutionGroup.KVM_WINAPPS.value

    failing_probe = _FakeCliProbe(
        commands={"cryptsetup", "mount", "umount", "nft"},
        euid=0,
    )
    fail_code = main(
        ["doctor", "--group", "kvm_winapps"],
        probe=failing_probe,
    )
    fail_captured = capsys.readouterr()
    assert fail_code == 1
    assert "FAIL" in fail_captured.out


def test_cli_init_stdout_and_output_overwrite_guard(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    stdout_code = main(["init", "my-app", "--group", "wine_bottles"])
    stdout_captured = capsys.readouterr()
    assert stdout_code == 0
    assert 'name = "my-app"' in stdout_captured.out
    assert 'group = "wine_bottles"' in stdout_captured.out

    out_path = tmp_path / "my-app.toml"
    write_code = main(
        [
            "init",
            "my-app",
            "--group",
            "proton_lutris",
            "--output",
            str(out_path),
            "--image-path",
            "/var/lib/raol/custom.img",
            "--mount-point",
            "/mnt/raol/custom",
            "--executable",
            "/mnt/raol/custom/game.exe",
        ]
    )
    write_captured = capsys.readouterr()
    assert write_code == 0
    assert out_path.exists()
    assert str(out_path) in write_captured.out
    loaded = load_app_profile(out_path)
    assert loaded.group is ExecutionGroup.PROTON_LUTRIS
    assert loaded.storage.image_path == Path("/var/lib/raol/custom.img")

    refuse_code = main(["init", "my-app", "--group", "kvm_winapps", "--output", str(out_path)])
    refuse_captured = capsys.readouterr()
    assert refuse_code == 2
    assert refuse_captured.err != ""
    assert load_app_profile(out_path).group is ExecutionGroup.PROTON_LUTRIS

    force_code = main(
        ["init", "my-app", "--group", "kvm_winapps", "--output", str(out_path), "--force"]
    )
    capsys.readouterr()
    assert force_code == 0
    assert load_app_profile(out_path).group is ExecutionGroup.KVM_WINAPPS


def test_cli_snapshot_create_list_and_restore(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    image_path = tmp_path / "app.img"
    image_path.write_bytes(b"LUKS-CLI-TEST-IMAGE")
    profile_path = tmp_path / "app.toml"
    profile_path.write_text(
        (
            'name = "cli-snap-app"\n'
            'group = "wine_bottles"\n'
            'executable = "/mnt/raol/cli-snap-app/app.exe"\n\n'
            "[firewall]\n"
            'isolated_network_name = "raol-cli"\n'
            "inbound_port = 8080\n"
            "outbound_port = 443\n"
            'protocol = "tcp"\n\n'
            "[resources]\n"
            "pinned_vcpus = [0]\n"
            "cpu_quota_us = 100000\n"
            "ram_hard_limit_mib = 1024\n"
            "io_read_bytes_sec = 10485760\n"
            "io_write_bytes_sec = 10485760\n"
            "io_read_iops_sec = 1000\n"
            "io_write_iops_sec = 1000\n\n"
            "[storage]\n"
            f'image_path = "{image_path}"\n'
            'mapper_name = "raol_cli_snap"\n'
            'mount_point = "/mnt/raol/cli-snap-app"\n'
        ),
        encoding="utf-8",
    )

    snap_dir = tmp_path / "snaps"
    create_code = main(["snapshot", "create", str(profile_path), "--output-dir", str(snap_dir)])
    create_out = capsys.readouterr()
    assert create_code == 0
    assert "cli-snap-app" in create_out.out

    list_code = main(["snapshot", "list", str(snap_dir)])
    list_out = capsys.readouterr()
    assert list_code == 0
    assert "cli-snap-app" in list_out.out

    list_json_code = main(["snapshot", "list", str(snap_dir), "--json"])
    list_json_out = capsys.readouterr()
    assert list_json_code == 0
    payload = json.loads(list_json_out.out)
    assert len(payload) == 1
    assert payload[0]["profile_name"] == "cli-snap-app"
    archive_path = Path(payload[0]["archive_path"])

    restore_dir = tmp_path / "restored"
    restore_code = main(
        ["snapshot", "restore", str(archive_path), "--target-dir", str(restore_dir)]
    )
    restore_out = capsys.readouterr()
    assert restore_code == 0
    assert (restore_dir / "profile.toml").exists()
    assert (restore_dir / "image.luks").read_bytes() == b"LUKS-CLI-TEST-IMAGE"
    assert str(restore_dir) in restore_out.out

    refuse_code = main(["snapshot", "restore", str(archive_path), "--target-dir", str(restore_dir)])
    refuse_out = capsys.readouterr()
    assert refuse_code == 2
    assert refuse_out.err != ""

    force_code = main(
        [
            "snapshot",
            "restore",
            str(archive_path),
            "--target-dir",
            str(restore_dir),
            "--force",
        ]
    )
    capsys.readouterr()
    assert force_code == 0

    bad_create = main(
        ["snapshot", "create", str(tmp_path / "missing.toml"), "--output-dir", str(snap_dir)]
    )
    capsys.readouterr()
    assert bad_create == 2

    bad_list = main(["snapshot", "list", str(tmp_path / "missing-dir")])
    capsys.readouterr()
    assert bad_list == 2

    bad_restore = main(
        ["snapshot", "restore", str(tmp_path / "missing.tar.gz"), "--target-dir", str(restore_dir)]
    )
    capsys.readouterr()
    assert bad_restore == 2


class _FakeProvisioner:
    def __init__(
        self,
        *,
        was_provisioned: bool = True,
        error_to_raise: Exception | None = None,
    ) -> None:
        self.calls: list[tuple[object, bytes]] = []
        self._was_provisioned = was_provisioned
        self._error_to_raise = error_to_raise

    def ensure_ready(self, config: ProvisionConfig, passphrase: bytearray) -> ProvisionResult:
        self.calls.append((config, bytes(passphrase)))
        if self._error_to_raise is not None:
            raise self._error_to_raise
        profile = build_default_profile(
            config.name,
            config.group,
            image_path=config.workspace_dir / "image.luks",
            mount_point=config.workspace_dir / "mnt",
            executable=str(config.workspace_dir / "mnt" / "run.sh"),
        )
        return ProvisionResult(
            profile=profile,
            profile_path=config.workspace_dir / "profile.toml",
            image_path=config.workspace_dir / "image.luks",
            was_provisioned=self._was_provisioned,
            profile_created=self._was_provisioned,
            reinstalled=config.reinstall,
        )


def test_cli_run_first_and_second_invocation_provisions_then_launches(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    workspace = tmp_path / "myapp"
    provisioner_first = _FakeProvisioner(was_provisioned=True)
    manager_first = _FakeLifecycleManager(exit_code=0)

    prompts_first: list[str] = []

    def _prompt_twice(msg: str) -> str:
        prompts_first.append(msg)
        return "top-secret-pw"

    code1 = main(
        [
            "run",
            "myapp",
            "--workspace",
            str(workspace),
            "--url",
            "https://example.com/setup.exe",
        ],
        provisioner_factory=lambda: provisioner_first,
        manager_factory=lambda: manager_first,
        passphrase_prompt=_prompt_twice,
    )
    out1 = capsys.readouterr()
    assert code1 == 0
    assert len(prompts_first) == 2
    assert len(provisioner_first.calls) == 1
    assert len(manager_first.calls) == 1
    assert manager_first.calls[0][1] == b"top-secret-pw"
    assert "myapp" in out1.out

    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / "image.luks").write_bytes(b"luks-header")
    provisioner_second = _FakeProvisioner(was_provisioned=False)
    manager_second = _FakeLifecycleManager(exit_code=7)
    prompts_second: list[str] = []

    def _prompt_once(msg: str) -> str:
        prompts_second.append(msg)
        return "top-secret-pw"

    code2 = main(
        [
            "run",
            "myapp",
            "--workspace",
            str(workspace),
        ],
        provisioner_factory=lambda: provisioner_second,
        manager_factory=lambda: manager_second,
        passphrase_prompt=_prompt_once,
    )
    capsys.readouterr()
    assert code2 == 7
    assert len(prompts_second) == 1
    assert len(provisioner_second.calls) == 1
    assert len(manager_second.calls) == 1


def test_cli_run_provisioning_failure_returns_nonzero_and_redacts_passphrase(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from raol.core import ProvisioningError

    secret = "secret-do-not-leak-123"
    provisioner = _FakeProvisioner(error_to_raise=ProvisioningError(f"doctor failed near {secret}"))
    manager = _FakeLifecycleManager()

    code = main(
        [
            "run",
            "myapp",
            "--workspace",
            str(tmp_path / "myapp"),
            "--passphrase-stdin",
        ],
        provisioner_factory=lambda: provisioner,
        manager_factory=lambda: manager,
        stdin=io.StringIO(f"{secret}\n"),
    )
    captured = capsys.readouterr()
    assert code != 0
    assert secret not in captured.err
    assert "[REDACTED]" in captured.err
    assert manager.calls == []
