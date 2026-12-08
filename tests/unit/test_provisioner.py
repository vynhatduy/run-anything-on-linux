import hashlib
import io
import os
import subprocess
import zipfile
from collections.abc import Sequence
from pathlib import Path

import pytest

from raol.adapters.command import CommandResult
from raol.core import (
    AppProvisioner,
    ProvisionConfig,
    ProvisioningError,
    UrllibDownloader,
    load_app_profile,
)
from raol.domain import ExecutionGroup, LuksVolumeConfig


class _FakeProbe:
    def __init__(self, *, has_wine: bool = True, has_cryptsetup: bool = True) -> None:
        self.has_wine = has_wine
        self.has_cryptsetup = has_cryptsetup

    def which(self, command: str) -> str | None:
        if command == "cryptsetup" and not self.has_cryptsetup:
            return None
        if command == "wine":
            return "/usr/bin/wine" if self.has_wine else None
        if command == "bottles-cli":
            return None
        return f"/usr/bin/{command}"

    def path_exists(self, path: Path) -> bool:
        return True

    def path_readable_writable(self, path: Path) -> bool:
        return True

    def geteuid(self) -> int:
        return 0


class _RecordingCommandRunner:
    def __init__(self, *, fail_on_prefix: tuple[str, ...] | None = None) -> None:
        self.calls: list[tuple[list[str], bytes | None]] = []
        self._fail_on_prefix = fail_on_prefix

    def run(
        self,
        args: Sequence[str],
        *,
        input_data: bytearray | bytes | None = None,
    ) -> CommandResult:
        arg_list = list(args)
        copied_input = bytes(input_data) if input_data is not None else None
        self.calls.append((arg_list, copied_input))
        if self._fail_on_prefix is not None:
            prefix_len = len(self._fail_on_prefix)
            if tuple(arg_list[:prefix_len]) == self._fail_on_prefix:
                return CommandResult(returncode=1, stdout=b"", stderr=b"simulated failure")
        return CommandResult(returncode=0, stdout=b"", stderr=b"")


class _FakeLuksAdapter:
    def __init__(self, *, fail_open: bool = False) -> None:
        self.opened: list[tuple[LuksVolumeConfig, bytes]] = []
        self.closed: list[str] = []
        self._fail_open = fail_open

    def open_volume(self, config: LuksVolumeConfig, passphrase: bytearray) -> Path:
        self.opened.append((config, bytes(passphrase)))
        if self._fail_open:
            raise RuntimeError(f"open failed with {passphrase.decode('utf-8', errors='ignore')}")
        return Path("/dev/mapper") / config.mapper_name

    def close_volume(self, mapper_name: str) -> None:
        self.closed.append(mapper_name)


class _FakeMountAdapter:
    def __init__(self, *, fail_mount: bool = False) -> None:
        self.mounted: list[LuksVolumeConfig] = []
        self.unmounted: list[Path] = []
        self._fail_mount = fail_mount

    def mount(self, config: LuksVolumeConfig) -> None:
        self.mounted.append(config)
        if self._fail_mount:
            raise RuntimeError("mount failed")

    def unmount(self, mount_point: Path) -> None:
        self.unmounted.append(mount_point)


class _FakeDownloader:
    def __init__(
        self,
        payload: bytes = b"MZ-FAKE-INSTALLER",
        *,
        error: Exception | None = None,
    ) -> None:
        self.calls: list[tuple[str, Path, str | None, bool]] = []
        self._payload = payload
        self._error = error

    def download(
        self,
        url: str,
        dest_path: Path,
        *,
        expected_sha256: str | None = None,
        allow_insecure_http: bool = False,
    ) -> str:
        self.calls.append((url, dest_path, expected_sha256, allow_insecure_http))
        if self._error is not None:
            raise self._error
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        dest_path.write_bytes(self._payload)
        return hashlib.sha256(self._payload).hexdigest()


def test_provisioner_first_run_creates_image_downloads_installs_and_closes_cleanly(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "myapp"
    runner = _RecordingCommandRunner()
    luks = _FakeLuksAdapter()
    mount = _FakeMountAdapter()
    downloader = _FakeDownloader(b"fake-exe-bytes")
    probe = _FakeProbe()

    provisioner = AppProvisioner(
        runner=runner,
        luks=luks,
        mount=mount,
        downloader=downloader,
        probe=probe,
    )
    config = ProvisionConfig(
        name="myapp",
        workspace_dir=workspace,
        group=ExecutionGroup.WINE_BOTTLES,
        installer_url="https://example.com/setup.exe",
        app_executable="C:\\Program Files\\MyApp\\app.exe",
        size_gib=1,
    )
    secret = bytearray(b"correct-horse-battery")

    result = provisioner.ensure_ready(config, secret)

    assert result.was_provisioned is True
    assert result.profile_created is True
    assert result.reinstalled is False
    assert result.image_path == workspace / "image.luks"
    assert result.image_path.exists()
    assert result.image_path.stat().st_size == 1024 * 1024 * 1024
    assert result.profile_path == workspace / "profile.toml"
    assert result.profile_path.exists()

    loaded = load_app_profile(result.profile_path)
    assert loaded.name == "myapp"
    assert loaded.group is ExecutionGroup.WINE_BOTTLES
    assert loaded.storage.image_path == result.image_path

    luks_format_calls = [
        call for call in runner.calls if call[0][:2] == ["cryptsetup", "luksFormat"]
    ]
    assert len(luks_format_calls) == 1
    assert "--type" in luks_format_calls[0][0]
    assert "luks2" in luks_format_calls[0][0]
    assert "--key-file=-" in luks_format_calls[0][0]
    assert luks_format_calls[0][1] == b"correct-horse-battery"

    mkfs_calls = [call for call in runner.calls if call[0][:2] == ["mkfs.ext4", "-q"]]
    assert len(mkfs_calls) == 1

    wine_calls = [call for call in runner.calls if call[0][0] == "wine"]
    assert len(wine_calls) == 1
    assert wine_calls[0][0][1].endswith("setup.exe")

    assert len(downloader.calls) == 1
    assert downloader.calls[0][0] == "https://example.com/setup.exe"

    run_script = workspace / "mnt" / "run.sh"
    assert run_script.exists()
    assert run_script.stat().st_mode & 0o111 != 0
    run_script_content = run_script.read_text(encoding="utf-8")
    assert "WINEPREFIX" in run_script_content
    assert "exec wine" not in run_script_content
    assert "trap 'wineserver -k >/dev/null 2>&1 || true' EXIT" in run_script_content
    assert (workspace / "mnt" / "wineprefix").is_dir()

    assert len(luks.opened) == 1
    assert len(mount.mounted) == 1
    assert len(mount.unmounted) == 1
    assert len(luks.closed) == 1


def test_provisioner_second_run_is_idempotent_and_skips_provisioning(tmp_path: Path) -> None:
    workspace = tmp_path / "myapp"
    runner = _RecordingCommandRunner()
    luks = _FakeLuksAdapter()
    mount = _FakeMountAdapter()
    downloader = _FakeDownloader()
    probe = _FakeProbe()

    provisioner = AppProvisioner(
        runner=runner,
        luks=luks,
        mount=mount,
        downloader=downloader,
        probe=probe,
    )
    config = ProvisionConfig(
        name="myapp",
        workspace_dir=workspace,
        group=ExecutionGroup.WINE_BOTTLES,
        installer_url="https://example.com/setup.exe",
        size_gib=1,
    )
    first = provisioner.ensure_ready(config, bytearray(b"pw1"))
    assert first.was_provisioned is True

    runner.calls.clear()
    luks.opened.clear()
    luks.closed.clear()
    mount.mounted.clear()
    mount.unmounted.clear()
    downloader.calls.clear()

    second = provisioner.ensure_ready(config, bytearray(b"pw1"))
    assert second.was_provisioned is False
    assert second.profile_created is False
    assert second.reinstalled is False
    assert runner.calls == []
    assert luks.opened == []
    assert luks.closed == []
    assert mount.mounted == []
    assert mount.unmounted == []
    assert downloader.calls == []


def test_provisioner_missing_profile_with_existing_image_only_regenerates_profile(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "myapp"
    workspace.mkdir(parents=True)
    image_path = workspace / "image.luks"
    image_path.write_bytes(b"existing-luks-image")

    runner = _RecordingCommandRunner()
    luks = _FakeLuksAdapter()
    mount = _FakeMountAdapter()
    downloader = _FakeDownloader()
    probe = _FakeProbe()

    provisioner = AppProvisioner(
        runner=runner,
        luks=luks,
        mount=mount,
        downloader=downloader,
        probe=probe,
    )
    config = ProvisionConfig(
        name="myapp",
        workspace_dir=workspace,
        group=ExecutionGroup.WINE_BOTTLES,
        installer_url="https://example.com/setup.exe",
        size_gib=1,
    )

    result = provisioner.ensure_ready(config, bytearray(b"pw1"))
    assert result.was_provisioned is False
    assert result.profile_created is True
    assert (workspace / "profile.toml").exists()
    assert image_path.read_bytes() == b"existing-luks-image"
    assert runner.calls == []
    assert downloader.calls == []


def test_provisioner_reinstall_opens_existing_image_without_luks_format(tmp_path: Path) -> None:
    workspace = tmp_path / "myapp"
    runner = _RecordingCommandRunner()
    luks = _FakeLuksAdapter()
    mount = _FakeMountAdapter()
    downloader = _FakeDownloader()
    probe = _FakeProbe()

    provisioner = AppProvisioner(
        runner=runner,
        luks=luks,
        mount=mount,
        downloader=downloader,
        probe=probe,
    )
    base_config = ProvisionConfig(
        name="myapp",
        workspace_dir=workspace,
        group=ExecutionGroup.WINE_BOTTLES,
        installer_url="https://example.com/setup.msi",
        size_gib=1,
    )
    provisioner.ensure_ready(base_config, bytearray(b"pw1"))

    runner.calls.clear()
    luks.opened.clear()
    luks.closed.clear()
    mount.mounted.clear()
    mount.unmounted.clear()
    downloader.calls.clear()

    reinstall_config = ProvisionConfig(
        name="myapp",
        workspace_dir=workspace,
        group=ExecutionGroup.WINE_BOTTLES,
        installer_url="https://example.com/setup.msi",
        size_gib=1,
        reinstall=True,
    )
    result = provisioner.ensure_ready(reinstall_config, bytearray(b"pw1"))

    assert result.was_provisioned is True
    assert result.reinstalled is True
    luks_format_calls = [
        call for call in runner.calls if call[0][:2] == ["cryptsetup", "luksFormat"]
    ]
    assert luks_format_calls == []
    msi_calls = [call for call in runner.calls if call[0][:3] == ["wine", "msiexec", "/i"]]
    assert len(msi_calls) == 1
    assert len(luks.opened) == 1
    assert len(mount.mounted) == 1
    assert len(mount.unmounted) == 1
    assert len(luks.closed) == 1


def test_provisioner_auto_setup_invokes_callback_and_rechecks_doctor(tmp_path: Path) -> None:
    workspace = tmp_path / "myapp"
    probe = _FakeProbe(has_wine=False)
    setup_called: list[ExecutionGroup] = []

    def _fake_setup(group: ExecutionGroup) -> None:
        setup_called.append(group)
        probe.has_wine = True

    provisioner = AppProvisioner(
        runner=_RecordingCommandRunner(),
        luks=_FakeLuksAdapter(),
        mount=_FakeMountAdapter(),
        downloader=_FakeDownloader(),
        probe=probe,
        setup_callback=_fake_setup,
    )
    config = ProvisionConfig(
        name="myapp",
        workspace_dir=workspace,
        group=ExecutionGroup.WINE_BOTTLES,
        auto_setup=True,
        size_gib=1,
    )

    result = provisioner.ensure_ready(config, bytearray(b"pw1"))
    assert setup_called == [ExecutionGroup.WINE_BOTTLES]
    assert result.was_provisioned is True


def test_provisioner_cleans_up_mount_luks_and_corrupt_image_on_failure_without_leaking_secret(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "myapp"
    secret_str = "ultra-secret-passphrase-999"
    runner = _RecordingCommandRunner(fail_on_prefix=("wine",))
    luks = _FakeLuksAdapter()
    mount = _FakeMountAdapter()
    downloader = _FakeDownloader()
    probe = _FakeProbe()

    provisioner = AppProvisioner(
        runner=runner,
        luks=luks,
        mount=mount,
        downloader=downloader,
        probe=probe,
    )
    config = ProvisionConfig(
        name="myapp",
        workspace_dir=workspace,
        group=ExecutionGroup.WINE_BOTTLES,
        installer_url="https://example.com/setup.exe",
        size_gib=1,
    )

    with pytest.raises(ProvisioningError) as exc_info:
        provisioner.ensure_ready(config, bytearray(secret_str.encode("utf-8")))

    assert secret_str not in str(exc_info.value)
    assert len(mount.unmounted) == 1
    assert len(luks.closed) == 1
    assert not (workspace / "image.luks").exists()


def test_downloader_rejects_file_and_http_urls_unless_allowed(tmp_path: Path) -> None:
    downloader = UrllibDownloader()
    dest = tmp_path / "installer.exe"

    with pytest.raises(ProvisioningError):
        downloader.download("file:///etc/passwd", dest)

    with pytest.raises(ProvisioningError):
        downloader.download("http://example.com/setup.exe", dest)

    with pytest.raises(ProvisioningError):
        downloader.download("https://example.com/setup.exe\n", dest)


def test_downloader_sha256_mismatch_deletes_downloaded_file(tmp_path: Path) -> None:
    payload = b"hello-installer-payload"
    dest = tmp_path / "installer.exe"

    class _FakeResponse(io.BytesIO):
        def __enter__(self) -> "_FakeResponse":
            return self

        def __exit__(self, *args: object) -> None:
            self.close()

    downloader = UrllibDownloader(opener=lambda req, timeout=30: _FakeResponse(payload))

    with pytest.raises(ProvisioningError, match="SHA-256"):
        downloader.download(
            "https://example.com/setup.exe",
            dest,
            expected_sha256="0" * 64,
        )

    assert not dest.exists()


def test_provisioner_rejects_zip_slip_archive(tmp_path: Path) -> None:
    workspace = tmp_path / "myapp"
    zip_bytes = io.BytesIO()
    with zipfile.ZipFile(zip_bytes, "w") as zf:
        zf.writestr("../evil.txt", "pwned")

    provisioner = AppProvisioner(
        runner=_RecordingCommandRunner(),
        luks=_FakeLuksAdapter(),
        mount=_FakeMountAdapter(),
        downloader=_FakeDownloader(zip_bytes.getvalue()),
        probe=_FakeProbe(),
    )
    config = ProvisionConfig(
        name="myapp",
        workspace_dir=workspace,
        group=ExecutionGroup.WINE_BOTTLES,
        installer_url="https://example.com/app.zip",
        size_gib=1,
    )

    with pytest.raises(ProvisioningError, match=r"Zip Slip|unsafe"):
        provisioner.ensure_ready(config, bytearray(b"pw1"))

    assert not (workspace / "evil.txt").exists()


def test_raol_app_wrapper_dry_run_succeeds_without_sudo() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    wrapper = repo_root / "scripts" / "raol-app"
    assert wrapper.exists()
    assert wrapper.stat().st_mode & 0o111 != 0

    proc = subprocess.run(
        [str(wrapper), "--dry-run", "notepad", "--url", "https://example.com/setup.exe"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "xhost +SI:localuser:root" in proc.stdout
    assert "sudo -E" in proc.stdout
    assert "raol" in proc.stdout
    assert "run" in proc.stdout
    assert "notepad" in proc.stdout


def test_provisioner_run_script_cleans_up_wineserver_and_preserves_exit_code(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "myapp"
    provisioner = AppProvisioner(
        runner=_RecordingCommandRunner(),
        luks=_FakeLuksAdapter(),
        mount=_FakeMountAdapter(),
        downloader=_FakeDownloader(),
        probe=_FakeProbe(),
    )
    config = ProvisionConfig(
        name="myapp",
        workspace_dir=workspace,
        group=ExecutionGroup.WINE_BOTTLES,
        size_gib=1,
        app_executable="notepad.exe",
    )
    provisioner.ensure_ready(config, bytearray(b"pw1"))

    run_script = workspace / "mnt" / "run.sh"
    content = run_script.read_text(encoding="utf-8")
    assert "exec wine" not in content
    assert "wineserver -k" in content
    assert "EXIT" in content

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    marker = tmp_path / "wineserver_calls.txt"

    fake_wine = fake_bin / "wine"
    fake_wine.write_text("#!/usr/bin/env bash\nexit 42\n", encoding="utf-8")
    fake_wine.chmod(0o755)

    fake_wineserver = fake_bin / "wineserver"
    fake_wineserver.write_text(
        f'#!/usr/bin/env bash\nprintf "%s\\n" "$*" >> "{marker}"\n',
        encoding="utf-8",
    )
    fake_wineserver.chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env.get('PATH', '')}"
    proc = subprocess.run(
        [str(run_script)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 42
    assert marker.read_text(encoding="utf-8").strip() == "-k"
