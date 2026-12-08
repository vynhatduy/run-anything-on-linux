import hashlib
import os
import pwd
import shlex
import shutil
import stat
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Protocol, runtime_checkable

from raol.adapters.command import CommandRunnerProtocol, SubprocessCommandRunner
from raol.adapters.luks import CryptsetupLuksAdapter
from raol.adapters.mount import LinuxMountAdapter
from raol.core.config import load_app_profile
from raol.core.doctor import EnvironmentProbeProtocol, SystemEnvironmentProbe, run_doctor
from raol.core.errors import ProvisioningError
from raol.core.protocols import LuksAdapterProtocol, MountAdapterProtocol
from raol.core.scaffold import build_default_profile, render_profile_toml
from raol.domain import AppProfile, ExecutionGroup, LuksVolumeConfig

_CHUNK_SIZE = 65536
_GIB_BYTES = 1024 * 1024 * 1024
_CONTROL_CHARS = ("\n", "\r", "\x00")
_DEFAULT_WINE_EXE = "app.exe"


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


def resolve_default_workspace(app_name: str) -> Path:
    sudo_user = os.environ.get("SUDO_USER", "").strip()
    if sudo_user and sudo_user != "root":
        try:
            home_dir = Path(pwd.getpwnam(sudo_user).pw_dir)
        except KeyError:
            home_dir = Path("/home") / sudo_user
    else:
        home_dir = Path.home()
    return home_dir / ".local" / "share" / "raol" / app_name


@dataclass(frozen=True, slots=True)
class ProvisionConfig:
    name: str
    workspace_dir: Path
    group: ExecutionGroup = ExecutionGroup.WINE_BOTTLES
    installer_url: str | None = None
    app_executable: str | None = None
    size_gib: int = 10
    expected_sha256: str | None = None
    allow_insecure_http: bool = False
    auto_setup: bool = False
    reinstall: bool = False
    mount_point: Path | None = None


@dataclass(frozen=True, slots=True)
class ProvisionResult:
    profile: AppProfile
    profile_path: Path
    image_path: Path
    was_provisioned: bool
    profile_created: bool = False
    reinstalled: bool = False


@runtime_checkable
class DownloaderProtocol(Protocol):
    def download(
        self,
        url: str,
        dest_path: Path,
        *,
        expected_sha256: str | None = None,
        allow_insecure_http: bool = False,
    ) -> str: ...


@runtime_checkable
class ProvisionerProtocol(Protocol):
    def ensure_ready(
        self,
        config: ProvisionConfig,
        passphrase: bytearray,
    ) -> ProvisionResult: ...


def _validate_url(url: str, *, allow_insecure_http: bool) -> urllib.parse.ParseResult:
    if not isinstance(url, str) or not url.strip():
        raise ProvisioningError("Installer URL must be a non-empty string")
    if any(ch in url for ch in _CONTROL_CHARS):
        raise ProvisioningError("Installer URL must not contain control characters")
    parsed = urllib.parse.urlparse(url)
    scheme = parsed.scheme.lower()
    if scheme == "https":
        pass
    elif scheme == "http":
        if not allow_insecure_http:
            raise ProvisioningError(
                "Insecure HTTP URL is not allowed unless allow_insecure_http=True"
            )
    else:
        raise ProvisioningError(f"Unsupported URL scheme '{parsed.scheme}'")
    if not parsed.netloc:
        raise ProvisioningError("Installer URL must include a host")
    return parsed


class UrllibDownloader:
    def __init__(
        self,
        opener: Callable[..., Any] | None = None,
        *,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._opener = opener if opener is not None else urllib.request.urlopen
        self._timeout_seconds = timeout_seconds

    def download(
        self,
        url: str,
        dest_path: Path,
        *,
        expected_sha256: str | None = None,
        allow_insecure_http: bool = False,
    ) -> str:
        _validate_url(url, allow_insecure_http=allow_insecure_http)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        request = urllib.request.Request(url, headers={"User-Agent": "raol/0.1"})

        try:
            with (
                self._opener(request, timeout=self._timeout_seconds) as response,
                dest_path.open("wb") as out_file,
            ):
                while True:
                    chunk = response.read(_CHUNK_SIZE)
                    if not chunk:
                        break
                    digest.update(chunk)
                    out_file.write(chunk)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            dest_path.unlink(missing_ok=True)
            raise ProvisioningError(f"Failed to download '{url}': {exc}") from exc

        actual_sha256 = digest.hexdigest().lower()
        if expected_sha256 is not None:
            normalized_expected = expected_sha256.strip().lower()
            if actual_sha256 != normalized_expected:
                dest_path.unlink(missing_ok=True)
                raise ProvisioningError(
                    f"SHA-256 mismatch for '{url}': "
                    f"expected {normalized_expected}, got {actual_sha256}"
                )
        return actual_sha256


def _safe_extract_zip(archive_path: Path, target_dir: Path) -> None:
    resolved_root = target_dir.resolve()
    resolved_root.mkdir(parents=True, exist_ok=True)

    try:
        with zipfile.ZipFile(archive_path, "r") as zf:
            for info in zf.infolist():
                mode = (info.external_attr >> 16) & 0o170000
                if stat.S_ISLNK(mode):
                    raise ProvisioningError(f"Unsafe symlink in zip archive: {info.filename}")

                member_posix = PurePosixPath(info.filename)
                if member_posix.is_absolute() or ".." in member_posix.parts:
                    raise ProvisioningError(f"Unsafe Zip Slip path in archive: {info.filename}")

                dest_path = (resolved_root / member_posix).resolve()
                if not dest_path.is_relative_to(resolved_root):
                    raise ProvisioningError(f"Unsafe Zip Slip path in archive: {info.filename}")

                if info.is_dir():
                    dest_path.mkdir(parents=True, exist_ok=True)
                    continue

                dest_path.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as src_stream, dest_path.open("wb") as dst_stream:
                    shutil.copyfileobj(src_stream, dst_stream, length=_CHUNK_SIZE)
    except zipfile.BadZipFile as exc:
        raise ProvisioningError(f"Invalid zip archive '{archive_path}': {exc}") from exc


def _installer_filename_from_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    name = PurePosixPath(parsed.path).name
    return name or "installer"


def _render_run_script(app_executable: str | None) -> str:
    target = app_executable if app_executable else _DEFAULT_WINE_EXE
    quoted_target = shlex.quote(target)
    return "\n".join(
        [
            "#!/usr/bin/env bash",
            "set -euo pipefail",
            'export WINEPREFIX="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/wineprefix"',
            "trap 'wineserver -k >/dev/null 2>&1 || true' EXIT",
            f'wine {quoted_target} "$@"',
            "",
        ]
    )


class AppProvisioner:
    def __init__(
        self,
        *,
        runner: CommandRunnerProtocol | None = None,
        luks: LuksAdapterProtocol | None = None,
        mount: MountAdapterProtocol | None = None,
        downloader: DownloaderProtocol | None = None,
        probe: EnvironmentProbeProtocol | None = None,
        setup_callback: Callable[[ExecutionGroup], None] | None = None,
        cryptsetup_bin: str = "cryptsetup",
        mkfs_bin: str = "mkfs.ext4",
        wine_bin: str = "wine",
    ) -> None:
        effective_runner = runner if runner is not None else SubprocessCommandRunner()
        self._runner = effective_runner
        self._luks = luks if luks is not None else CryptsetupLuksAdapter(effective_runner)
        self._mount = mount if mount is not None else LinuxMountAdapter(effective_runner)
        self._downloader = downloader if downloader is not None else UrllibDownloader()
        self._probe = probe if probe is not None else SystemEnvironmentProbe()
        self._setup_callback = setup_callback
        self._cryptsetup_bin = cryptsetup_bin
        self._mkfs_bin = mkfs_bin
        self._wine_bin = wine_bin

    def ensure_ready(
        self,
        config: ProvisionConfig,
        passphrase: bytearray,
    ) -> ProvisionResult:
        if not isinstance(passphrase, bytearray) or len(passphrase) == 0:
            raise ProvisioningError("Passphrase must be a non-empty bytearray")
        if config.size_gib <= 0:
            raise ProvisioningError("size_gib must be a positive integer")

        self._ensure_host_ready(config)

        workspace_dir = config.workspace_dir.resolve()
        workspace_dir.mkdir(parents=True, exist_ok=True)
        image_path = workspace_dir / "image.luks"
        profile_path = workspace_dir / "profile.toml"
        mount_point = (
            config.mount_point.resolve()
            if config.mount_point is not None
            else workspace_dir / "mnt"
        )
        mapper_name = f"raol_{config.name}"[:64]
        volume_config = LuksVolumeConfig(
            image_path=image_path,
            mapper_name=mapper_name,
            mount_point=mount_point,
        )

        was_provisioned = False
        reinstalled = False
        if not image_path.exists():
            self._create_and_provision_image(config, volume_config, passphrase)
            was_provisioned = True
        elif config.reinstall:
            self._reinstall_existing_image(config, volume_config, passphrase)
            was_provisioned = True
            reinstalled = True

        profile_created = False
        if not profile_path.exists():
            run_script_path = mount_point / "run.sh"
            profile = build_default_profile(
                config.name,
                config.group,
                image_path=image_path,
                mount_point=mount_point,
                executable=str(run_script_path),
            )
            profile_path.write_text(render_profile_toml(profile), encoding="utf-8")
            profile_created = True
        else:
            profile = load_app_profile(profile_path)

        return ProvisionResult(
            profile=profile,
            profile_path=profile_path,
            image_path=image_path,
            was_provisioned=was_provisioned,
            profile_created=profile_created,
            reinstalled=reinstalled,
        )

    def _ensure_host_ready(self, config: ProvisionConfig) -> None:
        report = run_doctor(group=config.group, probe=self._probe)
        if report.ok:
            return
        if config.auto_setup and self._setup_callback is not None:
            self._setup_callback(config.group)
            report = run_doctor(group=config.group, probe=self._probe)
            if report.ok:
                return
        failed = ", ".join(
            f"{chk.name}: {chk.message}" for chk in report.checks if chk.status.value == "fail"
        )
        raise ProvisioningError(f"Host environment check failed: {failed}")

    def _create_and_provision_image(
        self,
        config: ProvisionConfig,
        volume_config: LuksVolumeConfig,
        passphrase: bytearray,
    ) -> None:
        image_path = volume_config.image_path
        try:
            with image_path.open("wb") as handle:
                handle.truncate(config.size_gib * _GIB_BYTES)

            format_result = self._runner.run(
                [
                    self._cryptsetup_bin,
                    "luksFormat",
                    "--batch-mode",
                    "--type",
                    "luks2",
                    "--key-file=-",
                    str(image_path),
                ],
                input_data=passphrase,
            )
            if format_result.returncode != 0:
                raise ProvisioningError(
                    f"cryptsetup luksFormat failed with exit code {format_result.returncode}"
                )

            self._open_format_mount_and_install(
                config,
                volume_config,
                passphrase,
                format_ext4=True,
            )
        except Exception as exc:
            image_path.unlink(missing_ok=True)
            if isinstance(exc, ProvisioningError):
                raise
            sanitized = _redact_secret(str(exc), passphrase)
            raise ProvisioningError(f"Provisioning failed: {sanitized}") from None

    def _reinstall_existing_image(
        self,
        config: ProvisionConfig,
        volume_config: LuksVolumeConfig,
        passphrase: bytearray,
    ) -> None:
        try:
            self._open_format_mount_and_install(
                config,
                volume_config,
                passphrase,
                format_ext4=False,
            )
        except Exception as exc:
            if isinstance(exc, ProvisioningError):
                raise
            sanitized = _redact_secret(str(exc), passphrase)
            raise ProvisioningError(f"Reinstall failed: {sanitized}") from None

    def _open_format_mount_and_install(
        self,
        config: ProvisionConfig,
        volume_config: LuksVolumeConfig,
        passphrase: bytearray,
        *,
        format_ext4: bool,
    ) -> None:
        opened = False
        mounted = False
        primary_error: Exception | None = None
        teardown_errors: list[str] = []

        try:
            mapper_device = self._luks.open_volume(volume_config, passphrase)
            opened = True

            if format_ext4:
                mkfs_result = self._runner.run([self._mkfs_bin, "-q", str(mapper_device)])
                if mkfs_result.returncode != 0:
                    raise ProvisioningError(
                        f"mkfs.ext4 failed with exit code {mkfs_result.returncode}"
                    )

            volume_config.mount_point.mkdir(parents=True, exist_ok=True)
            self._mount.mount(volume_config)
            mounted = True

            self._install_into_mount(config, volume_config.mount_point)
        except Exception as exc:
            primary_error = exc
        finally:
            if mounted:
                try:
                    self._mount.unmount(volume_config.mount_point)
                except Exception as exc:
                    teardown_errors.append(f"unmount: {_redact_secret(str(exc), passphrase)}")
            if opened:
                try:
                    self._luks.close_volume(volume_config.mapper_name)
                except Exception as exc:
                    teardown_errors.append(f"luksClose: {_redact_secret(str(exc), passphrase)}")

        if primary_error is not None:
            if isinstance(primary_error, ProvisioningError):
                raise primary_error
            sanitized = _redact_secret(str(primary_error), passphrase)
            raise ProvisioningError(f"Provisioning step failed: {sanitized}") from None

        if teardown_errors:
            raise ProvisioningError(f"Provisioning teardown failed: {', '.join(teardown_errors)}")

    def _install_into_mount(self, config: ProvisionConfig, mount_point: Path) -> None:
        wineprefix = mount_point / "wineprefix"
        wineprefix.mkdir(parents=True, exist_ok=True)

        if config.installer_url is not None:
            filename = _installer_filename_from_url(config.installer_url)
            installer_dir = mount_point / ".raol-installer"
            installer_dir.mkdir(parents=True, exist_ok=True)
            installer_path = installer_dir / filename
            self._downloader.download(
                config.installer_url,
                installer_path,
                expected_sha256=config.expected_sha256,
                allow_insecure_http=config.allow_insecure_http,
            )
            self._run_installer(installer_path, mount_point)

        run_script = mount_point / "run.sh"
        run_script.write_text(_render_run_script(config.app_executable), encoding="utf-8")
        run_script.chmod(0o755)

    def _run_installer(self, installer_path: Path, mount_point: Path) -> None:
        suffix = installer_path.suffix.lower()
        if suffix == ".exe":
            result = self._runner.run([self._wine_bin, str(installer_path)])
            if result.returncode != 0:
                raise ProvisioningError(
                    f"Installer '{installer_path.name}' failed with exit code {result.returncode}"
                )
            return
        if suffix == ".msi":
            result = self._runner.run([self._wine_bin, "msiexec", "/i", str(installer_path)])
            if result.returncode != 0:
                raise ProvisioningError(
                    f"MSI installer '{installer_path.name}' failed "
                    f"with exit code {result.returncode}"
                )
            return
        if suffix == ".zip":
            _safe_extract_zip(installer_path, mount_point / "app")
            return
        raise ProvisioningError(f"Unsupported installer format '{suffix}'")
