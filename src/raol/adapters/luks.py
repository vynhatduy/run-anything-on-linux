import re
from pathlib import Path

from raol.adapters.command import CommandRunnerProtocol
from raol.adapters.errors import AdapterExecutionError
from raol.domain import DomainValidationError, LuksVolumeConfig

_MAPPER_NAME_PATTERN = re.compile(r"[a-zA-Z0-9_-]{1,64}")


class CryptsetupLuksAdapter:
    def __init__(
        self,
        runner: CommandRunnerProtocol,
        cryptsetup_bin: str = "cryptsetup",
        mapper_dir: Path = Path("/dev/mapper"),
    ) -> None:
        self._runner = runner
        self._cryptsetup_bin = cryptsetup_bin
        self._mapper_dir = mapper_dir

    def open_volume(self, config: LuksVolumeConfig, passphrase: bytearray) -> Path:
        if not isinstance(passphrase, bytearray) or len(passphrase) == 0:
            raise DomainValidationError("passphrase must be a non-empty bytearray")

        result = self._runner.run(
            [
                self._cryptsetup_bin,
                "luksOpen",
                "--key-file=-",
                str(config.image_path),
                config.mapper_name,
            ],
            input_data=passphrase,
        )
        if result.returncode != 0:
            raise AdapterExecutionError(
                f"cryptsetup luksOpen failed for mapper '{config.mapper_name}' "
                f"with exit code {result.returncode}"
            )
        return self._mapper_dir / config.mapper_name

    def close_volume(self, mapper_name: str) -> None:
        if not isinstance(mapper_name, str) or _MAPPER_NAME_PATTERN.fullmatch(mapper_name) is None:
            raise DomainValidationError("mapper_name does not match required pattern")

        result = self._runner.run([self._cryptsetup_bin, "luksClose", mapper_name])
        if result.returncode != 0:
            raise AdapterExecutionError(
                f"cryptsetup luksClose failed for mapper '{mapper_name}' "
                f"with exit code {result.returncode}"
            )
