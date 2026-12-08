from pathlib import Path

import pytest

from raol.core import load_app_profile
from raol.core.scaffold import build_default_profile, render_profile_toml
from raol.domain import DomainValidationError, ExecutionGroup


@pytest.mark.parametrize(
    "group",
    [
        ExecutionGroup.WINE_BOTTLES,
        ExecutionGroup.PROTON_LUTRIS,
        ExecutionGroup.KVM_WINAPPS,
    ],
)
def test_scaffold_roundtrip_all_execution_groups(tmp_path: Path, group: ExecutionGroup) -> None:
    profile = build_default_profile("my-app", group)
    toml_text = render_profile_toml(profile)
    profile_path = tmp_path / f"{group.value}.toml"
    profile_path.write_text(toml_text, encoding="utf-8")

    loaded = load_app_profile(profile_path)
    assert loaded == profile


def test_scaffold_custom_overrides_and_safe_escaping(tmp_path: Path) -> None:
    profile = build_default_profile(
        "excel-app",
        ExecutionGroup.WINE_BOTTLES,
        image_path=Path("/data/images/excel.img"),
        mount_point=Path("/mnt/raol/excel"),
        executable='C:\\Program Files\\App\\"run".exe',
    )
    toml_text = render_profile_toml(profile)
    profile_path = tmp_path / "excel.toml"
    profile_path.write_text(toml_text, encoding="utf-8")

    loaded = load_app_profile(profile_path)
    assert loaded == profile
    assert loaded.storage.image_path == Path("/data/images/excel.img")
    assert loaded.storage.mount_point == Path("/mnt/raol/excel")
    assert loaded.executable == 'C:\\Program Files\\App\\"run".exe'


def test_scaffold_rejects_invalid_inputs() -> None:
    with pytest.raises(DomainValidationError):
        build_default_profile("Invalid Name!", ExecutionGroup.WINE_BOTTLES)

    with pytest.raises(DomainValidationError):
        build_default_profile(
            "valid-app",
            ExecutionGroup.WINE_BOTTLES,
            image_path=Path("relative/path.img"),
        )

    with pytest.raises(DomainValidationError):
        build_default_profile(
            "valid-app",
            ExecutionGroup.WINE_BOTTLES,
            mount_point=Path("/etc"),
        )

    with pytest.raises(DomainValidationError):
        build_default_profile(
            "valid-app",
            ExecutionGroup.WINE_BOTTLES,
            executable="   ",
        )
