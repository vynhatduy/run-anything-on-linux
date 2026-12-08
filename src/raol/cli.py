import argparse
import getpass
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol, TextIO

from raol import __version__
from raol.adapters import (
    CryptsetupLuksAdapter,
    LibvirtHypervisorAdapter,
    LinuxCleanupAdapter,
    LinuxMountAdapter,
    NftablesFirewallAdapter,
    SecureKeyBuffer,
    SubprocessCommandRunner,
    SubprocessRuntimeAdapter,
)
from raol.core import (
    AppProvisioner,
    EnvironmentProbeProtocol,
    LifecycleResult,
    ProvisionConfig,
    ProvisionerProtocol,
    SecureLifecycleManager,
    SnapshotError,
    build_default_profile,
    create_snapshot,
    doctor_report_to_dict,
    format_doctor_report,
    list_snapshots,
    load_app_profile,
    render_profile_toml,
    resolve_default_workspace,
    restore_snapshot,
    run_doctor,
)
from raol.core.generators import generate_desktop_entry
from raol.domain import AppProfile, DomainValidationError, ExecutionGroup


class LifecycleRunnerProtocol(Protocol):
    def run(
        self,
        profile: AppProfile,
        passphrase: bytearray,
        *,
        disk_source: Path | None = None,
    ) -> LifecycleResult: ...


def build_lifecycle_manager() -> SecureLifecycleManager:
    runner = SubprocessCommandRunner()
    return SecureLifecycleManager(
        luks=CryptsetupLuksAdapter(runner),
        mount=LinuxMountAdapter(runner),
        firewall=NftablesFirewallAdapter(runner),
        hypervisor=LibvirtHypervisorAdapter(runner),
        runtime=SubprocessRuntimeAdapter(),
        cleanup=LinuxCleanupAdapter(),
    )


def build_provisioner() -> AppProvisioner:
    runner = SubprocessCommandRunner()
    return AppProvisioner(
        runner=runner,
        luks=CryptsetupLuksAdapter(runner),
        mount=LinuxMountAdapter(runner),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="raol",
        description="Run Anything On Linux - Ephemeral Secure Sandbox Launcher",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command")

    validate_parser = subparsers.add_parser(
        "validate",
        help="Validate a TOML application profile",
    )
    validate_parser.add_argument("profile", help="Path to TOML profile file")

    export_parser = subparsers.add_parser(
        "export-desktop",
        help="Generate an XDG .desktop entry for a profile",
    )
    export_parser.add_argument("profile", help="Path to TOML profile file")
    export_parser.add_argument(
        "--output",
        help="Output .desktop file path (defaults to stdout)",
    )

    launch_parser = subparsers.add_parser(
        "launch",
        help="Launch an application inside an ephemeral secure sandbox",
    )
    launch_parser.add_argument("profile", help="Path to TOML profile file")
    launch_parser.add_argument(
        "--disk-source",
        help="Optional override path for VM disk image",
    )
    launch_parser.add_argument(
        "--passphrase-stdin",
        action="store_true",
        help="Read LUKS passphrase from standard input instead of interactive prompt",
    )

    group_choices = [group.value for group in ExecutionGroup]

    doctor_parser = subparsers.add_parser(
        "doctor",
        help="Check host environment prerequisites and privileges",
    )
    doctor_parser.add_argument(
        "--group",
        choices=group_choices,
        help="Target execution group to validate",
    )
    doctor_parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Output report as JSON",
    )

    init_parser = subparsers.add_parser(
        "init",
        help="Generate a default TOML application profile",
    )
    init_parser.add_argument("name", help="Application profile name")
    init_parser.add_argument(
        "--group",
        required=True,
        choices=group_choices,
        help="Execution group for the profile",
    )
    init_parser.add_argument(
        "--output",
        help="Output TOML file path (defaults to stdout)",
    )
    init_parser.add_argument(
        "--image-path",
        help="Override LUKS image path",
    )
    init_parser.add_argument(
        "--mount-point",
        help="Override mount point path",
    )
    init_parser.add_argument(
        "--executable",
        help="Override executable command or path",
    )
    init_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite output file if it already exists",
    )

    snapshot_parser = subparsers.add_parser(
        "snapshot",
        help="Create, list, and restore encrypted application snapshots",
    )
    snapshot_subparsers = snapshot_parser.add_subparsers(dest="snapshot_command")

    snap_create_parser = snapshot_subparsers.add_parser(
        "create",
        help="Create a compressed snapshot archive from a profile and its LUKS image",
    )
    snap_create_parser.add_argument("profile", help="Path to TOML profile file")
    snap_create_parser.add_argument(
        "--output-dir",
        required=True,
        help="Directory to write snapshot archive",
    )
    snap_create_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing snapshot archive if present",
    )

    snap_list_parser = snapshot_subparsers.add_parser(
        "list",
        help="List snapshots in a directory",
    )
    snap_list_parser.add_argument("snapshot_dir", help="Directory containing snapshot archives")
    snap_list_parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Output snapshot list as JSON",
    )

    snap_restore_parser = snapshot_subparsers.add_parser(
        "restore",
        help="Verify and restore a snapshot archive to a target directory",
    )
    snap_restore_parser.add_argument("archive", help="Path to snapshot .raol-snap.tar.gz archive")
    snap_restore_parser.add_argument(
        "--target-dir",
        required=True,
        help="Directory to restore profile.toml and image.luks into",
    )
    snap_restore_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing files in target directory",
    )

    run_parser = subparsers.add_parser(
        "run",
        help="Provision (if needed) and launch an application in one idempotent command",
    )
    run_parser.add_argument("name", help="Application name")
    run_parser.add_argument(
        "--group",
        choices=group_choices,
        default=ExecutionGroup.WINE_BOTTLES.value,
        help="Execution group (default: wine_bottles)",
    )
    run_parser.add_argument(
        "--url",
        dest="installer_url",
        help="HTTPS installer URL (.exe, .msi, or .zip)",
    )
    run_parser.add_argument(
        "--app-exe",
        dest="app_executable",
        help="Executable path or name inside the sandbox",
    )
    run_parser.add_argument(
        "--workspace",
        help="Workspace directory for image.luks and profile.toml",
    )
    run_parser.add_argument(
        "--size-gib",
        type=int,
        default=10,
        help="Sparse LUKS2 image size in GiB (default: 10)",
    )
    run_parser.add_argument(
        "--sha256",
        dest="expected_sha256",
        help="Expected SHA-256 hex digest for the downloaded installer",
    )
    run_parser.add_argument(
        "--allow-insecure-http",
        action="store_true",
        help="Allow insecure http:// URLs when downloading installers",
    )
    run_parser.add_argument(
        "--auto-setup",
        action="store_true",
        help="Run host setup callback if doctor checks fail",
    )
    run_parser.add_argument(
        "--reinstall",
        action="store_true",
        help="Re-download and re-install into an existing LUKS2 image",
    )
    run_parser.add_argument(
        "--passphrase-stdin",
        action="store_true",
        help="Read LUKS passphrase from standard input instead of interactive prompt",
    )

    return parser


def _redact_secret(message: str, secret_text: str) -> str:
    if not secret_text:
        return message
    return message.replace(secret_text, "[REDACTED]")


def _handle_validate(profile_arg: str) -> int:
    try:
        profile = load_app_profile(Path(profile_arg))
    except DomainValidationError as exc:
        print(f"Validation error: {exc}", file=sys.stderr)
        return 1
    print(f"Valid profile: {profile.name} ({profile.group.value})")
    return 0


def _handle_export_desktop(profile_arg: str, output_arg: str | None) -> int:
    profile_path = Path(profile_arg).resolve()
    try:
        profile = load_app_profile(profile_path)
        desktop_content = generate_desktop_entry(profile, profile_path)
    except DomainValidationError as exc:
        print(f"Export error: {exc}", file=sys.stderr)
        return 1

    if output_arg is None:
        sys.stdout.write(desktop_content)
        return 0

    output_path = Path(output_arg)
    try:
        output_path.write_text(desktop_content, encoding="utf-8")
    except OSError as exc:
        print(f"Failed to write desktop file '{output_path}': {exc}", file=sys.stderr)
        return 1
    print(f"Exported desktop entry to {output_path}")
    return 0


def _read_passphrase(
    *,
    passphrase_stdin: bool,
    passphrase_prompt: Callable[[str], str],
    stdin: TextIO,
) -> str:
    if passphrase_stdin:
        return stdin.read().rstrip("\r\n")
    return passphrase_prompt("Enter LUKS passphrase: ")


def _handle_launch(
    *,
    profile_arg: str,
    disk_source_arg: str | None,
    passphrase_stdin: bool,
    manager_factory: Callable[[], LifecycleRunnerProtocol],
    passphrase_prompt: Callable[[str], str],
    stdin: TextIO,
) -> int:
    try:
        profile = load_app_profile(Path(profile_arg))
    except DomainValidationError as exc:
        print(f"Profile error: {exc}", file=sys.stderr)
        return 1

    disk_source = Path(disk_source_arg) if disk_source_arg is not None else None
    raw_secret = _read_passphrase(
        passphrase_stdin=passphrase_stdin,
        passphrase_prompt=passphrase_prompt,
        stdin=stdin,
    )
    if not raw_secret:
        print("Passphrase must not be empty", file=sys.stderr)
        return 1

    try:
        with SecureKeyBuffer(bytearray(raw_secret.encode("utf-8"))) as key_buffer:
            manager = manager_factory()
            result = manager.run(profile, key_buffer.buffer, disk_source=disk_source)
    except Exception as exc:
        sanitized = _redact_secret(str(exc), raw_secret)
        print(f"Launch failed: {sanitized}", file=sys.stderr)
        return 1
    finally:
        raw_secret = ""

    print(f"Session completed for {result.profile_name} (exit_code={result.exit_code})")
    return result.exit_code


def _handle_doctor(
    *,
    group_arg: str | None,
    json_output: bool,
    probe: EnvironmentProbeProtocol | None,
) -> int:
    group = ExecutionGroup(group_arg) if group_arg is not None else None
    report = run_doctor(group=group, probe=probe)
    if json_output:
        print(json.dumps(doctor_report_to_dict(report), indent=2))
    else:
        print(format_doctor_report(report))
    return 0 if report.ok else 1


def _handle_init(
    *,
    name: str,
    group_arg: str,
    output_arg: str | None,
    image_path_arg: str | None,
    mount_point_arg: str | None,
    executable_arg: str | None,
    force: bool,
) -> int:
    try:
        profile = build_default_profile(
            name,
            ExecutionGroup(group_arg),
            image_path=Path(image_path_arg) if image_path_arg is not None else None,
            mount_point=Path(mount_point_arg) if mount_point_arg is not None else None,
            executable=executable_arg,
        )
        toml_content = render_profile_toml(profile)
    except DomainValidationError as exc:
        print(f"Init error: {exc}", file=sys.stderr)
        return 1

    if output_arg is None:
        sys.stdout.write(toml_content)
        return 0

    output_path = Path(output_arg)
    if output_path.exists() and not force:
        print(
            f"Output file '{output_path}' already exists; pass --force to overwrite",
            file=sys.stderr,
        )
        return 2

    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(toml_content, encoding="utf-8")
    except OSError as exc:
        print(f"Failed to write profile '{output_path}': {exc}", file=sys.stderr)
        return 1
    print(f"Initialized profile at {output_path}")
    return 0


def _handle_snapshot_create(
    *,
    profile_arg: str,
    output_dir_arg: str,
    force: bool,
) -> int:
    try:
        info = create_snapshot(
            Path(profile_arg),
            Path(output_dir_arg),
            overwrite=force,
        )
    except (DomainValidationError, SnapshotError, OSError) as exc:
        print(f"Snapshot create error: {exc}", file=sys.stderr)
        return 2
    print(f"Created snapshot {info.archive_path} ({info.profile_name}, {info.created_at})")
    return 0


def _handle_snapshot_list(
    *,
    snapshot_dir_arg: str,
    json_output: bool,
) -> int:
    try:
        snapshots = list_snapshots(Path(snapshot_dir_arg))
    except (SnapshotError, OSError) as exc:
        print(f"Snapshot list error: {exc}", file=sys.stderr)
        return 2

    if json_output:
        payload = [
            {
                "archive_path": str(item.archive_path),
                "profile_name": item.profile_name,
                "group": item.group,
                "created_at": item.created_at,
                "profile_sha256": item.profile_sha256,
                "image_sha256": item.image_sha256,
            }
            for item in snapshots
        ]
        print(json.dumps(payload, indent=2))
        return 0

    if not snapshots:
        print(f"No snapshots found in {snapshot_dir_arg}")
        return 0

    for item in snapshots:
        print(f"{item.created_at}  {item.profile_name}  {item.group}  {item.archive_path}")
    return 0


def _handle_snapshot_restore(
    *,
    archive_arg: str,
    target_dir_arg: str,
    force: bool,
) -> int:
    try:
        restored = restore_snapshot(
            Path(archive_arg),
            Path(target_dir_arg),
            overwrite=force,
        )
    except (SnapshotError, OSError) as exc:
        print(f"Snapshot restore error: {exc}", file=sys.stderr)
        return 2
    print(
        f"Restored snapshot {restored.info.profile_name} to {target_dir_arg} "
        f"({restored.profile_path}, {restored.image_path})"
    )
    return 0


def _handle_run(
    *,
    name: str,
    group_arg: str,
    installer_url: str | None,
    app_executable: str | None,
    workspace_arg: str | None,
    size_gib: int,
    expected_sha256: str | None,
    allow_insecure_http: bool,
    auto_setup: bool,
    reinstall: bool,
    passphrase_stdin: bool,
    provisioner_factory: Callable[[], ProvisionerProtocol],
    manager_factory: Callable[[], LifecycleRunnerProtocol],
    passphrase_prompt: Callable[[str], str],
    stdin: TextIO,
) -> int:
    workspace_dir = (
        Path(workspace_arg) if workspace_arg is not None else resolve_default_workspace(name)
    )
    image_exists = (workspace_dir / "image.luks").exists()

    if passphrase_stdin:
        raw_secret = stdin.read().rstrip("\r\n")
    else:
        raw_secret = passphrase_prompt("Enter LUKS passphrase: ")
        if not image_exists and raw_secret:
            confirm_secret = passphrase_prompt("Confirm LUKS passphrase: ")
            if confirm_secret != raw_secret:
                raw_secret = ""
                confirm_secret = ""
                print("Passphrases do not match", file=sys.stderr)
                return 1
            confirm_secret = ""

    if not raw_secret:
        print("Passphrase must not be empty", file=sys.stderr)
        return 1

    config = ProvisionConfig(
        name=name,
        workspace_dir=workspace_dir,
        group=ExecutionGroup(group_arg),
        installer_url=installer_url,
        app_executable=app_executable,
        size_gib=size_gib,
        expected_sha256=expected_sha256,
        allow_insecure_http=allow_insecure_http,
        auto_setup=auto_setup,
        reinstall=reinstall,
    )

    secret_bytes = bytearray(raw_secret.encode("utf-8"))
    raw_secret = ""

    with SecureKeyBuffer(secret_bytes) as master_key:
        try:
            with SecureKeyBuffer(bytearray(master_key.buffer)) as prov_key:
                provisioner = provisioner_factory()
                provision_result = provisioner.ensure_ready(config, prov_key.buffer)

            with SecureKeyBuffer(bytearray(master_key.buffer)) as launch_key:
                manager = manager_factory()
                lifecycle_result = manager.run(provision_result.profile, launch_key.buffer)
        except Exception as exc:
            secret_text = master_key.buffer.decode("utf-8", errors="ignore")
            sanitized = _redact_secret(str(exc), secret_text)
            print(f"Run failed: {sanitized}", file=sys.stderr)
            return 1

    print(
        f"Session completed for {lifecycle_result.profile_name} "
        f"(exit_code={lifecycle_result.exit_code})"
    )
    return lifecycle_result.exit_code


def main(
    argv: Sequence[str] | None = None,
    *,
    provisioner_factory: Callable[[], ProvisionerProtocol] = build_provisioner,
    manager_factory: Callable[[], LifecycleRunnerProtocol] = build_lifecycle_manager,
    passphrase_prompt: Callable[[str], str] = getpass.getpass,
    stdin: TextIO | None = None,
    probe: EnvironmentProbeProtocol | None = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    if args.command == "validate":
        return _handle_validate(args.profile)
    if args.command == "export-desktop":
        return _handle_export_desktop(args.profile, args.output)
    if args.command == "launch":
        effective_stdin = stdin if stdin is not None else sys.stdin
        return _handle_launch(
            profile_arg=args.profile,
            disk_source_arg=args.disk_source,
            passphrase_stdin=bool(args.passphrase_stdin),
            manager_factory=manager_factory,
            passphrase_prompt=passphrase_prompt,
            stdin=effective_stdin,
        )
    if args.command == "run":
        effective_stdin = stdin if stdin is not None else sys.stdin
        return _handle_run(
            name=args.name,
            group_arg=args.group,
            installer_url=args.installer_url,
            app_executable=args.app_executable,
            workspace_arg=args.workspace,
            size_gib=args.size_gib,
            expected_sha256=args.expected_sha256,
            allow_insecure_http=bool(args.allow_insecure_http),
            auto_setup=bool(args.auto_setup),
            reinstall=bool(args.reinstall),
            passphrase_stdin=bool(args.passphrase_stdin),
            provisioner_factory=provisioner_factory,
            manager_factory=manager_factory,
            passphrase_prompt=passphrase_prompt,
            stdin=effective_stdin,
        )
    if args.command == "doctor":
        return _handle_doctor(
            group_arg=args.group,
            json_output=bool(args.json_output),
            probe=probe,
        )
    if args.command == "init":
        return _handle_init(
            name=args.name,
            group_arg=args.group,
            output_arg=args.output,
            image_path_arg=args.image_path,
            mount_point_arg=args.mount_point,
            executable_arg=args.executable,
            force=bool(args.force),
        )
    if args.command == "snapshot":
        if args.snapshot_command == "create":
            return _handle_snapshot_create(
                profile_arg=args.profile,
                output_dir_arg=args.output_dir,
                force=bool(args.force),
            )
        if args.snapshot_command == "list":
            return _handle_snapshot_list(
                snapshot_dir_arg=args.snapshot_dir,
                json_output=bool(args.json_output),
            )
        if args.snapshot_command == "restore":
            return _handle_snapshot_restore(
                archive_arg=args.archive,
                target_dir_arg=args.target_dir,
                force=bool(args.force),
            )
        parser.parse_args(["snapshot", "--help"])
        return 2
    parser.print_help()
    return 1
