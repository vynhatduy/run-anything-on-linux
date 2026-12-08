import io
import os
import shutil
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from raol.cli import main

_IMAGE_SIZE_BYTES = 64 * 1024 * 1024
_REQUIRED_BINARIES = ("cryptsetup", "mkfs.ext4", "mount", "umount", "nft")
_STAGING_PASSPHRASE = "raol-staging-test-passphrase"
_MARKER_FILENAME = "staging_marker.txt"


@dataclass(frozen=True, slots=True)
class StagingEnv:
    tmp_path: Path
    image_path: Path
    mount_point: Path
    profile_path: Path
    profile_name: str
    mapper_name: str
    network_name: str
    passphrase: str
    marker_filename: str


def _require_staging_prerequisites() -> None:
    if os.environ.get("RAOL_RUN_STAGING") != "1":
        pytest.skip("Set RAOL_RUN_STAGING=1 as root to run loopback staging tests")
    if os.geteuid() != 0:
        pytest.skip("Loopback staging tests require root privileges (euid == 0)")
    for binary in _REQUIRED_BINARIES:
        if shutil.which(binary) is None:
            pytest.skip(f"Missing required system binary for loopback staging: {binary}")


def _is_mounted(mount_point: Path) -> bool:
    target = str(mount_point.resolve())
    mounts_content = Path("/proc/mounts").read_text(encoding="utf-8")
    for line in mounts_content.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[1] == target:
            return True
    return False


def _list_nft_tables() -> str:
    result = subprocess.run(
        ["nft", "list", "tables"],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def _assert_zero_residue(env: StagingEnv) -> None:
    assert not Path(f"/dev/mapper/{env.mapper_name}").exists()
    assert not _is_mounted(env.mount_point)
    assert f"raol_{env.network_name}" not in _list_nft_tables()


@pytest.fixture
def luks_staging_env(tmp_path: Path) -> Iterator[StagingEnv]:
    _require_staging_prerequisites()

    profile_name = f"stg{os.getpid() % 100000}"
    mapper_name = f"raol_{profile_name}"[:64]
    network_name = f"raol-{profile_name[:10]}"
    image_path = tmp_path / f"{profile_name}.img"
    mount_point = tmp_path / "mnt"
    profile_path = tmp_path / f"{profile_name}.toml"
    passphrase_bytes = _STAGING_PASSPHRASE.encode("utf-8")

    with image_path.open("wb") as image_file:
        image_file.truncate(_IMAGE_SIZE_BYTES)

    try:
        subprocess.run(
            [
                "cryptsetup",
                "luksFormat",
                "--batch-mode",
                "--type",
                "luks2",
                "--pbkdf",
                "pbkdf2",
                "--pbkdf-force-iterations",
                "1000",
                "--key-file=-",
                str(image_path),
            ],
            input=passphrase_bytes,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [
                "cryptsetup",
                "luksOpen",
                "--key-file=-",
                str(image_path),
                mapper_name,
            ],
            input=passphrase_bytes,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["mkfs.ext4", "-F", f"/dev/mapper/{mapper_name}"],
            check=True,
            capture_output=True,
        )
        mount_point.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["mount", f"/dev/mapper/{mapper_name}", str(mount_point)],
            check=True,
            capture_output=True,
        )
        (mount_point / _MARKER_FILENAME).write_text("staging-ok\n", encoding="utf-8")
        subprocess.run(["umount", str(mount_point)], check=True, capture_output=True)
        subprocess.run(["cryptsetup", "luksClose", mapper_name], check=True, capture_output=True)

        yield StagingEnv(
            tmp_path=tmp_path,
            image_path=image_path,
            mount_point=mount_point,
            profile_path=profile_path,
            profile_name=profile_name,
            mapper_name=mapper_name,
            network_name=network_name,
            passphrase=_STAGING_PASSPHRASE,
            marker_filename=_MARKER_FILENAME,
        )
    finally:
        subprocess.run(
            ["nft", "delete", "table", "inet", f"raol_{network_name}"],
            check=False,
            capture_output=True,
        )
        subprocess.run(["umount", str(mount_point)], check=False, capture_output=True)
        subprocess.run(["cryptsetup", "luksClose", mapper_name], check=False, capture_output=True)


@pytest.mark.integration
def test_loopback_staging_happy_path_and_zero_residue(luks_staging_env: StagingEnv) -> None:
    proof_file = luks_staging_env.tmp_path / "marker_verified.txt"
    probe_script = luks_staging_env.tmp_path / "verify_marker.sh"
    marker_path = luks_staging_env.mount_point / luks_staging_env.marker_filename
    probe_script.write_text(
        f"#!/bin/sh\nset -eu\ntest -f '{marker_path}'\nprintf 'ok\\n' > '{proof_file}'\n",
        encoding="utf-8",
    )
    probe_script.chmod(0o755)

    init_rc = main(
        [
            "init",
            luks_staging_env.profile_name,
            "--group",
            "wine_bottles",
            "--output",
            str(luks_staging_env.profile_path),
            "--image-path",
            str(luks_staging_env.image_path),
            "--mount-point",
            str(luks_staging_env.mount_point),
            "--executable",
            str(probe_script),
            "--force",
        ]
    )
    assert init_rc == 0

    launch_rc = main(
        [
            "launch",
            str(luks_staging_env.profile_path),
            "--passphrase-stdin",
        ],
        stdin=io.StringIO(f"{luks_staging_env.passphrase}\n"),
    )
    assert launch_rc == 0
    assert proof_file.read_text(encoding="utf-8").strip() == "ok"
    _assert_zero_residue(luks_staging_env)


@pytest.mark.integration
def test_loopback_staging_app_failure_still_cleans_up(luks_staging_env: StagingEnv) -> None:
    init_rc = main(
        [
            "init",
            luks_staging_env.profile_name,
            "--group",
            "wine_bottles",
            "--output",
            str(luks_staging_env.profile_path),
            "--image-path",
            str(luks_staging_env.image_path),
            "--mount-point",
            str(luks_staging_env.mount_point),
            "--executable",
            "/bin/false",
            "--force",
        ]
    )
    assert init_rc == 0

    launch_rc = main(
        [
            "launch",
            str(luks_staging_env.profile_path),
            "--passphrase-stdin",
        ],
        stdin=io.StringIO(f"{luks_staging_env.passphrase}\n"),
    )
    assert launch_rc != 0
    assert launch_rc == 1
    _assert_zero_residue(luks_staging_env)
