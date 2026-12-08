import shlex
from pathlib import Path

from raol.domain import AppProfile, DomainValidationError

_CONTROL_CHARS = ("\n", "\r", "\x00")


def _validate_profile_path(profile_path: Path) -> None:
    if not isinstance(profile_path, Path):
        raise DomainValidationError("profile_path must be a Path")
    if not profile_path.is_absolute():
        raise DomainValidationError("profile_path must be an absolute path")
    if ".." in profile_path.parts:
        raise DomainValidationError("profile_path must not contain '..'")
    if any(ch in str(profile_path) for ch in _CONTROL_CHARS):
        raise DomainValidationError("profile_path must not contain control characters")


def _validate_raol_bin(raol_bin: str) -> None:
    if not isinstance(raol_bin, str) or raol_bin.strip() == "":
        raise DomainValidationError("raol_bin must be a non-empty string")
    if any(ch in raol_bin for ch in _CONTROL_CHARS):
        raise DomainValidationError("raol_bin must not contain control characters")


def generate_desktop_entry(
    profile: AppProfile,
    profile_path: Path,
    *,
    raol_bin: str = "raol",
) -> str:
    if not isinstance(profile, AppProfile):
        raise DomainValidationError("profile must be an AppProfile")
    _validate_profile_path(profile_path)
    _validate_raol_bin(raol_bin)

    exec_command = f"{shlex.quote(raol_bin)} launch {shlex.quote(str(profile_path))}"
    lines = [
        "[Desktop Entry]",
        "Version=1.0",
        "Type=Application",
        f"Name={profile.name}",
        f"Comment=Run {profile.name} in ephemeral RAOL sandbox ({profile.group.value})",
        f"Exec={exec_command}",
        "Terminal=true",
        "Categories=Utility;",
    ]
    return "\n".join(lines) + "\n"
