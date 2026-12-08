import hashlib
import io
import json
import tarfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import IO

from raol.core.config import load_app_profile
from raol.core.errors import SnapshotError

_CHUNK_SIZE = 65536
_ARCHIVE_SUFFIX = ".raol-snap.tar.gz"
_MANIFEST_MEMBER = "manifest.json"
_PROFILE_MEMBER = "profile.toml"
_IMAGE_MEMBER = "image.luks"
_EXPECTED_MEMBERS = frozenset({_MANIFEST_MEMBER, _PROFILE_MEMBER, _IMAGE_MEMBER})
_REQUIRED_MANIFEST_KEYS = (
    "profile_name",
    "group",
    "created_at",
    "profile_sha256",
    "image_sha256",
)


@dataclass(frozen=True, slots=True)
class SnapshotInfo:
    archive_path: Path
    profile_name: str
    group: str
    created_at: str
    profile_sha256: str
    image_sha256: str


@dataclass(frozen=True, slots=True)
class RestoredSnapshot:
    profile_path: Path
    image_path: Path
    info: SnapshotInfo


def _sha256_stream(stream: IO[bytes]) -> str:
    digest = hashlib.sha256()
    while True:
        chunk = stream.read(_CHUNK_SIZE)
        if not chunk:
            break
        digest.update(chunk)
    return digest.hexdigest()


def _sha256_file(path: Path) -> str:
    try:
        with path.open("rb") as handle:
            return _sha256_stream(handle)
    except OSError as exc:
        raise SnapshotError(f"Cannot read file '{path}' for checksum: {exc}") from exc


def _validate_member(member: tarfile.TarInfo) -> None:
    if not member.isreg():
        raise SnapshotError(f"Unsafe non-regular archive member '{member.name}'")
    if "\\" in member.name or member.name.startswith("/"):
        raise SnapshotError(f"Unsafe archive member path '{member.name}'")
    posix_path = PurePosixPath(member.name)
    if posix_path.is_absolute() or ".." in posix_path.parts:
        raise SnapshotError(f"Unsafe path traversal in archive member '{member.name}'")


def _parse_manifest(raw_bytes: bytes, archive_path: Path) -> SnapshotInfo:
    try:
        decoded = raw_bytes.decode("utf-8")
        payload = json.loads(decoded)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SnapshotError(f"Invalid manifest.json in '{archive_path}': {exc}") from exc

    if not isinstance(payload, dict):
        raise SnapshotError(f"Manifest in '{archive_path}' must be a JSON object")

    values: dict[str, str] = {}
    for key in _REQUIRED_MANIFEST_KEYS:
        raw_val = payload.get(key)
        if not isinstance(raw_val, str) or raw_val == "":
            raise SnapshotError(f"Manifest in '{archive_path}' missing valid '{key}'")
        values[key] = raw_val

    try:
        datetime.fromisoformat(values["created_at"])
    except ValueError as exc:
        raise SnapshotError(
            f"Invalid created_at timestamp in '{archive_path}': {values['created_at']}"
        ) from exc

    return SnapshotInfo(
        archive_path=archive_path,
        profile_name=values["profile_name"],
        group=values["group"],
        created_at=values["created_at"],
        profile_sha256=values["profile_sha256"],
        image_sha256=values["image_sha256"],
    )


def _extract_member_bytes(tar: tarfile.TarFile, member: tarfile.TarInfo) -> bytes:
    extracted = tar.extractfile(member)
    if extracted is None:
        raise SnapshotError(f"Cannot extract archive member '{member.name}'")
    with extracted:
        return extracted.read()


def _verify_member_sha256(
    tar: tarfile.TarFile,
    member: tarfile.TarInfo,
    expected_sha256: str,
) -> None:
    extracted = tar.extractfile(member)
    if extracted is None:
        raise SnapshotError(f"Cannot extract archive member '{member.name}'")
    with extracted:
        actual_sha256 = _sha256_stream(extracted)
    if actual_sha256 != expected_sha256:
        raise SnapshotError(
            f"Checksum mismatch for '{member.name}': "
            f"expected {expected_sha256}, got {actual_sha256}"
        )


def _write_member_to_file(
    tar: tarfile.TarFile,
    member: tarfile.TarInfo,
    destination: Path,
) -> None:
    extracted = tar.extractfile(member)
    if extracted is None:
        raise SnapshotError(f"Cannot extract archive member '{member.name}'")
    with extracted, destination.open("wb") as out_handle:
        while True:
            chunk = extracted.read(_CHUNK_SIZE)
            if not chunk:
                break
            out_handle.write(chunk)


def create_snapshot(
    profile_path: Path,
    output_dir: Path,
    *,
    overwrite: bool = False,
) -> SnapshotInfo:
    profile = load_app_profile(profile_path)
    image_path = profile.storage.image_path
    if not image_path.exists() or not image_path.is_file():
        raise SnapshotError(f"Image file '{image_path}' does not exist or is not a regular file")

    profile_sha256 = _sha256_file(profile_path)
    image_sha256 = _sha256_file(image_path)

    now = datetime.now(UTC)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    created_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise SnapshotError(f"Cannot create output directory '{output_dir}': {exc}") from exc

    archive_path = output_dir / f"{profile.name}-{stamp}{_ARCHIVE_SUFFIX}"
    if archive_path.exists() and not overwrite:
        raise SnapshotError(f"Snapshot archive '{archive_path}' already exists")

    manifest_payload = {
        "version": 1,
        "profile_name": profile.name,
        "group": profile.group.value,
        "created_at": created_at,
        "profile_sha256": profile_sha256,
        "image_sha256": image_sha256,
        "original_image_filename": image_path.name,
    }
    manifest_bytes = json.dumps(manifest_payload, indent=2).encode("utf-8")

    tmp_archive = output_dir / f".{archive_path.name}.tmp"
    try:
        with tarfile.open(tmp_archive, "w:gz") as tar:
            manifest_info = tarfile.TarInfo(name=_MANIFEST_MEMBER)
            manifest_info.size = len(manifest_bytes)
            manifest_info.mode = 0o644
            tar.addfile(manifest_info, io.BytesIO(manifest_bytes))
            tar.add(profile_path, arcname=_PROFILE_MEMBER, recursive=False)
            tar.add(image_path, arcname=_IMAGE_MEMBER, recursive=False)
        tmp_archive.replace(archive_path)
    except (OSError, tarfile.TarError) as exc:
        tmp_archive.unlink(missing_ok=True)
        raise SnapshotError(f"Failed to create snapshot archive '{archive_path}': {exc}") from exc

    return SnapshotInfo(
        archive_path=archive_path,
        profile_name=profile.name,
        group=profile.group.value,
        created_at=created_at,
        profile_sha256=profile_sha256,
        image_sha256=image_sha256,
    )


def list_snapshots(snapshot_dir: Path) -> tuple[SnapshotInfo, ...]:
    if not snapshot_dir.exists() or not snapshot_dir.is_dir():
        raise SnapshotError(f"Snapshot directory '{snapshot_dir}' does not exist")

    snapshots: list[SnapshotInfo] = []
    for archive_path in snapshot_dir.glob(f"*{_ARCHIVE_SUFFIX}"):
        if not archive_path.is_file():
            continue
        try:
            with tarfile.open(archive_path, "r:gz") as tar:
                members = tar.getmembers()
                manifest_member: tarfile.TarInfo | None = None
                for member in members:
                    _validate_member(member)
                    if member.name == _MANIFEST_MEMBER:
                        manifest_member = member
                if manifest_member is None:
                    raise SnapshotError(f"Archive '{archive_path}' missing {_MANIFEST_MEMBER}")
                raw_manifest = _extract_member_bytes(tar, manifest_member)
                snapshots.append(_parse_manifest(raw_manifest, archive_path))
        except (OSError, EOFError, tarfile.TarError) as exc:
            raise SnapshotError(f"Cannot read snapshot archive '{archive_path}': {exc}") from exc

    snapshots.sort(
        key=lambda item: (datetime.fromisoformat(item.created_at), str(item.archive_path)),
        reverse=True,
    )
    return tuple(snapshots)


def restore_snapshot(
    archive_path: Path,
    target_dir: Path,
    *,
    overwrite: bool = False,
) -> RestoredSnapshot:
    if not archive_path.exists() or not archive_path.is_file():
        raise SnapshotError(f"Snapshot archive '{archive_path}' does not exist")

    try:
        with tarfile.open(archive_path, "r:gz") as tar:
            members = tar.getmembers()
            member_map: dict[str, tarfile.TarInfo] = {}
            for member in members:
                _validate_member(member)
                if member.name in member_map:
                    raise SnapshotError(
                        f"Duplicate member '{member.name}' in archive '{archive_path}'"
                    )
                member_map[member.name] = member

            if set(member_map.keys()) != _EXPECTED_MEMBERS:
                raise SnapshotError(
                    f"Archive '{archive_path}' members do not match expected snapshot layout"
                )

            manifest_bytes = _extract_member_bytes(tar, member_map[_MANIFEST_MEMBER])
            info = _parse_manifest(manifest_bytes, archive_path)

            _verify_member_sha256(tar, member_map[_PROFILE_MEMBER], info.profile_sha256)
            _verify_member_sha256(tar, member_map[_IMAGE_MEMBER], info.image_sha256)

            target_profile_path = target_dir / _PROFILE_MEMBER
            target_image_path = target_dir / _IMAGE_MEMBER
            if (target_profile_path.exists() or target_image_path.exists()) and not overwrite:
                raise SnapshotError(
                    f"Target files already exist in '{target_dir}'; pass overwrite=True"
                )

            target_dir.mkdir(parents=True, exist_ok=True)
            _write_member_to_file(tar, member_map[_PROFILE_MEMBER], target_profile_path)
            _write_member_to_file(tar, member_map[_IMAGE_MEMBER], target_image_path)
    except (OSError, EOFError, tarfile.TarError) as exc:
        raise SnapshotError(f"Failed to restore snapshot '{archive_path}': {exc}") from exc

    return RestoredSnapshot(
        profile_path=target_profile_path,
        image_path=target_image_path,
        info=info,
    )
