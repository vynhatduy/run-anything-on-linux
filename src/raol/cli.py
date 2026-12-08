import argparse
import getpass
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
from raol.core import LifecycleResult, SecureLifecycleManager, load_app_profile
from raol.core.generators import generate_desktop_entry
from raol.domain import AppProfile, DomainValidationError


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


def main(
    argv: Sequence[str] | None = None,
    *,
    manager_factory: Callable[[], LifecycleRunnerProtocol] = build_lifecycle_manager,
    passphrase_prompt: Callable[[str], str] = getpass.getpass,
    stdin: TextIO | None = None,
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
    parser.print_help()
    return 1
