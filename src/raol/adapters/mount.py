from pathlib import Path

from raol.adapters.command import CommandRunnerProtocol
from raol.adapters.errors import AdapterExecutionError
from raol.domain import DomainValidationError, LuksVolumeConfig

_CONTROL_CHARS = ("\n", "\r", "\x00")


def _validate_mount_point(mount_point: Path) -> None:
    if not isinstance(mount_point, Path):
        raise DomainValidationError("mount_point must be a Path")
    if not mount_point.is_absolute():
        raise DomainValidationError("mount_point must be an absolute path")
    if ".." in mount_point.parts:
        raise DomainValidationError("mount_point must not contain '..'")
    if any(ch in str(mount_point) for ch in _CONTROL_CHARS):
        raise DomainValidationError("mount_point must not contain control characters")


class LinuxMountAdapter:
    def __init__(
        self,
        runner: CommandRunnerProtocol,
        mount_bin: str = "mount",
        umount_bin: str = "umount",
        mapper_dir: Path = Path("/dev/mapper"),
    ) -> None:
        self._runner = runner
        self._mount_bin = mount_bin
        self._umount_bin = umount_bin
        self._mapper_dir = mapper_dir

    def mount(self, config: LuksVolumeConfig) -> None:
        device_path = self._mapper_dir / config.mapper_name
        result = self._runner.run([self._mount_bin, str(device_path), str(config.mount_point)])
        if result.returncode != 0:
            raise AdapterExecutionError(
                f"mount failed for '{config.mapper_name}' with exit code {result.returncode}"
            )

    def unmount(self, mount_point: Path) -> None:
        _validate_mount_point(mount_point)
        result = self._runner.run([self._umount_bin, str(mount_point)])
        if result.returncode != 0:
            raise AdapterExecutionError(
                f"umount failed for '{mount_point}' with exit code {result.returncode}"
            )
