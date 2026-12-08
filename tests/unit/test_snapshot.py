import hashlib
import io
import json
import subprocess
import tarfile
from pathlib import Path

import pytest

from raol.core import (
    RestoredSnapshot,
    SnapshotError,
    SnapshotInfo,
    build_default_profile,
    create_snapshot,
    list_snapshots,
    render_profile_toml,
    restore_snapshot,
)
from raol.domain import ExecutionGroup


def _create_profile_and_image(
    base_dir: Path,
    *,
    name: str = "notepad-plus",
    image_bytes: bytes = b"LUKS-FAKE-IMAGE-DATA-0123456789",
) -> tuple[Path, Path]:
    image_path = base_dir / f"{name}.img"
    image_path.write_bytes(image_bytes)
    profile = build_default_profile(
        name,
        ExecutionGroup.WINE_BOTTLES,
        image_path=image_path,
        mount_point=Path(f"/mnt/raol/{name}"),
    )
    profile_path = base_dir / f"{name}.toml"
    profile_path.write_text(render_profile_toml(profile), encoding="utf-8")
    return profile_path, image_path


def _add_bytes_member(
    archive: tarfile.TarFile,
    name: str,
    data: bytes,
    *,
    member_type: bytes = tarfile.REGTYPE,
    linkname: str = "",
) -> None:
    info = tarfile.TarInfo(name=name)
    info.type = member_type
    info.linkname = linkname
    if member_type == tarfile.REGTYPE:
        info.size = len(data)
        archive.addfile(info, io.BytesIO(data))
    else:
        info.size = 0
        archive.addfile(info)


def test_snapshot_roundtrip_create_list_restore(tmp_path: Path) -> None:
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    image_bytes = b"ENCRYPTED-LUKS-PAYLOAD-" * 1024
    profile_path, _image_path = _create_profile_and_image(
        source_dir,
        name="roundtrip-app",
        image_bytes=image_bytes,
    )
    expected_profile_sha = hashlib.sha256(profile_path.read_bytes()).hexdigest()
    expected_image_sha = hashlib.sha256(image_bytes).hexdigest()

    snap_dir = tmp_path / "snapshots"
    info = create_snapshot(profile_path, snap_dir)

    assert isinstance(info, SnapshotInfo)
    assert info.archive_path.exists()
    assert info.archive_path.parent == snap_dir
    assert info.archive_path.name.startswith("roundtrip-app-")
    assert info.archive_path.name.endswith(".raol-snap.tar.gz")
    assert info.profile_name == "roundtrip-app"
    assert info.group == ExecutionGroup.WINE_BOTTLES.value
    assert info.profile_sha256 == expected_profile_sha
    assert info.image_sha256 == expected_image_sha

    listed = list_snapshots(snap_dir)
    assert listed == (info,)

    restore_dir = tmp_path / "restored"
    restored = restore_snapshot(info.archive_path, restore_dir)

    assert isinstance(restored, RestoredSnapshot)
    assert restored.info == info
    assert restored.profile_path == restore_dir / "profile.toml"
    assert restored.image_path == restore_dir / "image.luks"
    assert restored.profile_path.read_bytes() == profile_path.read_bytes()
    assert restored.image_path.read_bytes() == image_bytes
    assert hashlib.sha256(restored.profile_path.read_bytes()).hexdigest() == expected_profile_sha
    assert hashlib.sha256(restored.image_path.read_bytes()).hexdigest() == expected_image_sha


def test_list_snapshots_orders_newest_first(tmp_path: Path) -> None:
    snap_dir = tmp_path / "snapshots"
    snap_dir.mkdir()

    older_archive = snap_dir / "app-20260101T000000Z.raol-snap.tar.gz"
    newer_archive = snap_dir / "app-20260201T000000Z.raol-snap.tar.gz"

    for archive_path, created_at in (
        (older_archive, "2026-01-01T00:00:00Z"),
        (newer_archive, "2026-02-01T00:00:00Z"),
    ):
        manifest = json.dumps(
            {
                "version": 1,
                "profile_name": "app",
                "group": "wine_bottles",
                "created_at": created_at,
                "profile_sha256": "a" * 64,
                "image_sha256": "b" * 64,
            }
        ).encode("utf-8")
        with tarfile.open(archive_path, "w:gz") as tar:
            _add_bytes_member(tar, "manifest.json", manifest)

    listed = list_snapshots(snap_dir)
    assert len(listed) == 2
    assert listed[0].created_at == "2026-02-01T00:00:00Z"
    assert listed[1].created_at == "2026-01-01T00:00:00Z"


def test_create_snapshot_requires_regular_image_file(tmp_path: Path) -> None:
    profile = build_default_profile(
        "missing-img",
        ExecutionGroup.WINE_BOTTLES,
        image_path=tmp_path / "does-not-exist.img",
    )
    profile_path = tmp_path / "missing.toml"
    profile_path.write_text(render_profile_toml(profile), encoding="utf-8")

    with pytest.raises(SnapshotError):
        create_snapshot(profile_path, tmp_path / "snapshots")


def test_restore_snapshot_overwrite_guard(tmp_path: Path) -> None:
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    profile_path, _ = _create_profile_and_image(source_dir)
    info = create_snapshot(profile_path, tmp_path / "snapshots")

    restore_dir = tmp_path / "restored"
    restore_snapshot(info.archive_path, restore_dir)

    with pytest.raises(SnapshotError):
        restore_snapshot(info.archive_path, restore_dir, overwrite=False)

    restored = restore_snapshot(info.archive_path, restore_dir, overwrite=True)
    assert restored.profile_path.exists()
    assert restored.image_path.exists()


def test_restore_snapshot_detects_checksum_mismatch(tmp_path: Path) -> None:
    archive_path = tmp_path / "tampered.raol-snap.tar.gz"
    profile_bytes = b'name = "tampered"\n'
    image_bytes = b"ORIGINAL-BYTES"
    manifest = json.dumps(
        {
            "version": 1,
            "profile_name": "tampered",
            "group": "wine_bottles",
            "created_at": "2026-12-08T00:00:00Z",
            "profile_sha256": hashlib.sha256(profile_bytes).hexdigest(),
            "image_sha256": hashlib.sha256(image_bytes).hexdigest(),
        }
    ).encode("utf-8")

    with tarfile.open(archive_path, "w:gz") as tar:
        _add_bytes_member(tar, "manifest.json", manifest)
        _add_bytes_member(tar, "profile.toml", profile_bytes)
        _add_bytes_member(tar, "image.luks", b"CORRUPTED-BYTES")

    target_dir = tmp_path / "target"
    with pytest.raises(SnapshotError, match=r"checksum|sha256|mismatch"):
        restore_snapshot(archive_path, target_dir)

    assert not (target_dir / "profile.toml").exists()
    assert not (target_dir / "image.luks").exists()


@pytest.mark.parametrize(
    ("bad_name", "member_type", "linkname"),
    [
        ("../evil", tarfile.REGTYPE, ""),
        ("/etc/evil", tarfile.REGTYPE, ""),
        ("image.luks", tarfile.SYMTYPE, "/etc/passwd"),
        ("image.luks", tarfile.LNKTYPE, "/etc/passwd"),
        ("extra.txt", tarfile.REGTYPE, ""),
    ],
)
def test_restore_snapshot_blocks_tar_slip_and_unsafe_members(
    tmp_path: Path,
    bad_name: str,
    member_type: bytes,
    linkname: str,
) -> None:
    archive_path = tmp_path / "malicious.raol-snap.tar.gz"
    profile_bytes = b'name = "evil"\n'
    image_bytes = b"SAFE"
    manifest = json.dumps(
        {
            "version": 1,
            "profile_name": "evil",
            "group": "wine_bottles",
            "created_at": "2026-12-08T00:00:00Z",
            "profile_sha256": hashlib.sha256(profile_bytes).hexdigest(),
            "image_sha256": hashlib.sha256(image_bytes).hexdigest(),
        }
    ).encode("utf-8")

    with tarfile.open(archive_path, "w:gz") as tar:
        _add_bytes_member(tar, "manifest.json", manifest)
        _add_bytes_member(tar, "profile.toml", profile_bytes)
        if bad_name != "image.luks":
            _add_bytes_member(tar, "image.luks", image_bytes)
        _add_bytes_member(
            tar,
            bad_name,
            b"bad",
            member_type=member_type,
            linkname=linkname,
        )

    with pytest.raises(SnapshotError):
        restore_snapshot(archive_path, tmp_path / "target")


def test_setup_host_script_dry_run_all_without_sudo() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    script_path = repo_root / "scripts" / "setup_host.sh"
    assert script_path.exists()

    completed = subprocess.run(
        [str(script_path), "--dry-run", "--group", "all"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0
    assert "cryptsetup" in completed.stdout
    assert "nftables" in completed.stdout
    assert "raol doctor" in completed.stdout
