# Changelog

[Phiên bản tiếng Việt](CHANGELOG.md)

All notable changes to `run-anything-on-linux` (`raol`) are documented in this file following [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- **Milestone 9 — One-Command Run & Idempotent Provisioner (`feat/m9-one-command-run`)**:
  - `src/raol/core/errors.py` & `src/raol/core/__init__.py`: Added `ProvisioningError(RuntimeError)` and exported `AppProvisioner`, `DownloaderProtocol`, `ProvisionConfig`, `ProvisionResult`, `ProvisionerProtocol`, `UrllibDownloader`, and `resolve_default_workspace`.
  - `src/raol/core/provisioner.py`: Implemented `UrllibDownloader` (enforcing `https://` by default, blocking `file://` and control characters, streaming 64 KiB chunks with SHA-256 verification) and `AppProvisioner.ensure_ready` (idempotent: runs `run_doctor`, creates sparse LUKS2 image via `stdin`, runs `mkfs.ext4`, installs `.exe`/`.msi`/`.zip` with Zip Slip protection, generates `run.sh` + `profile.toml`, supports `--reinstall`, always `unmount`s/`luksClose`s, and removes corrupt images on mid-flight failures).
  - `src/raol/cli.py`: Added `raol run <name>` with flags (`--group`, `--url`, `--app-exe`, `--workspace`, `--size-gib`, `--sha256`, `--allow-insecure-http`, `--auto-setup`, `--reinstall`, `--passphrase-stdin`), `SUDO_USER`-aware default workspace resolution, and isolated `SecureKeyBuffer` instances for provisioning and launch.
  - `scripts/raol-app`: Executable Bash wrapper (`set -euo pipefail`) managing `xhost +SI:localuser:root` via `trap`, supporting `--dry-run`, and invoking `sudo -E .venv/bin/raol run "$@"`.
  - `tests/unit/test_provisioner.py` & `tests/unit/test_cli_commands.py`: TDD unit tests covering first/second run idempotency, `profile.toml` regeneration, `--reinstall`, `file://`/`http://` rejection, SHA-256 mismatch cleanup, Zip Slip protection, failure teardown, and `scripts/raol-app --dry-run`.
- **Milestone 8 — Host Setup Script & Encrypted Snapshot Manager**:
  - `src/raol/core/errors.py` & `src/raol/core/__init__.py`: Added `SnapshotError(RuntimeError)` and exported `SnapshotInfo`, `RestoredSnapshot`, `create_snapshot`, `list_snapshots`, `restore_snapshot`.
  - `src/raol/core/snapshot.py`: Implemented stdlib-only (`tarfile`, `hashlib`, `json`, `datetime`, `pathlib`) snapshot manager packaging `manifest.json` + `profile.toml` + `image.luks` into `<profile_name>-<YYYYMMDDTHHMMSSZ>.raol-snap.tar.gz`, listing newest-first, strictly validating `TarInfo` members (regular files only, blocking absolute paths, `..`, symlinks, hardlinks), and verifying SHA-256 checksums before writing target files.
  - `src/raol/cli.py`: Added `raol snapshot {create,list,restore}` subcommands returning exit code `0` on success and `2` on validation, overwrite, checksum, or invalid archive errors.
  - `scripts/setup_host.sh`: Executable Bash script (`set -euo pipefail`) supporting `--group <core|wine_bottles|proton_lutris|kvm_winapps|all>` and `--dry-run`, installing Debian/Ubuntu packages via `apt-get` and running `.venv/bin/raol doctor`.
  - `tests/unit/test_snapshot.py` & `tests/unit/test_cli_commands.py`: TDD unit tests covering snapshot round-trip, overwrite guard, SHA-256 mismatch detection, Tar Slip protection, `setup_host.sh --dry-run`, and `raol snapshot` CLI commands.
- **Milestone 7 — Opt-in Loopback Staging Test**:
  - `pyproject.toml`: Registered the `integration` marker under `[tool.pytest.ini_options]`.
  - `tests/integration/test_loopback_staging.py`: Added `luks_staging_env` fixture (64 MiB LUKS2 loopback image, `ext4`, `staging_marker.txt`, best-effort cleanup in `finally`) and 2 opt-in end-to-end tests (`RAOL_RUN_STAGING=1` + `euid == 0` + `cryptsetup`/`mkfs.ext4`/`mount`/`umount`/`nft`) verifying happy path and app-failure zero-residue teardown.
  - `scripts/run_loopback_staging.sh`: Bash runner executing `.venv/bin/raol doctor` and the loopback staging suite as root (`sudo ./scripts/run_loopback_staging.sh`).
- **Milestone 6 — Environment Doctor & Profile Scaffolder**:
  - `src/raol/core/doctor.py` & `src/raol/core/__init__.py`: `CheckStatus`, `DoctorCheck`, `DoctorReport` (`ok` property), `EnvironmentProbeProtocol`, `SystemEnvironmentProbe`, `run_doctor`, `format_doctor_report`, and `doctor_report_to_dict` checking `cryptsetup`, `mount`, `umount`, `nft`, `euid` privileges, and group tools (`kvm_winapps`: `virsh` + `/dev/kvm` R/W; `wine_bottles`: `wine` or `bottles-cli`; `proton_lutris`: `lutris`).
  - `src/raol/core/scaffold.py` & `src/raol/core/__init__.py`: `build_default_profile` and `render_profile_toml` (with safe TOML string escaping, 100% round-trip compatibility with `load_app_profile`).
  - `src/raol/cli.py`: Added `raol doctor [--group ...] [--json]` (with injectable `probe`) and `raol init <name> --group ... [--output ...] [--image-path ...] [--mount-point ...] [--executable ...] [--force]` (exits with code `2` when `--output` exists without `--force`).
  - `tests/unit/test_doctor.py`, `test_scaffold.py`, `test_cli_commands.py`: TDD unit tests for doctor, scaffolder, and new CLI subcommands.
- **Milestone 5 — System Adapters, TOML Loader, `.desktop` Generator & CLI**:
  - `src/raol/core/config.py` & `src/raol/core/__init__.py`: `load_app_profile(path: Path) -> AppProfile` using `tomllib` with strict type validation (rejecting `bool` for `int` fields, parsing `ip_address`/`ip_network`, `ExecutionGroup`, `Path`) and wrapping file/TOML/schema errors into `DomainValidationError`.
  - `src/raol/adapters/` (`mount.py`, `firewall.py`, `hypervisor.py`, `runtime.py`, `__init__.py`): `LinuxMountAdapter`, `NftablesFirewallAdapter` (`nft -f -`), `LibvirtHypervisorAdapter` (`virsh`), and `SubprocessRuntimeAdapter` (`subprocess.Popen(..., shell=False)` with injectable `popen_factory`).
  - `src/raol/core/generators/desktop.py` & `src/raol/core/generators/__init__.py`: `generate_desktop_entry` generating XDG `[Desktop Entry]` files, validating absolute `profile_path` without `..` or control characters, and escaping `Exec=` with `shlex.quote`.
  - `src/raol/cli.py`: Added `validate`, `export-desktop`, `launch` (no `--passphrase` flag, reading passphrase into `SecureKeyBuffer` from `stdin` or `getpass.getpass`, redacting secrets on `stderr`) and `build_lifecycle_manager()`.
  - `tests/unit/test_config_loader.py`, `test_system_adapters.py`, `test_desktop_generator.py`, `test_cli_commands.py`: TDD unit tests verifying protocol conformance, happy paths, security edge cases, and non-leakage of passphrases.
- **Milestone 4 — Ephemeral Secure Lifecycle Orchestrator**:
  - `src/raol/core/errors.py`: `LifecycleExecutionError(RuntimeError)` (never contains passphrase) and `LifecycleTeardownError(RuntimeError)` storing `errors: tuple[tuple[str, Exception], ...]`.
  - `src/raol/core/lifecycle.py` & `src/raol/core/__init__.py`: `LifecycleResult` (`@dataclass(frozen=True, slots=True)`) and `SecureLifecycleManager` orchestrating all 6 Protocols (`luks`, `mount`, `firewall`, `hypervisor`, `runtime`, `cleanup`), zeroizing `passphrase` immediately after `open_volume`, installing temporary `SIGINT`/`SIGTERM` handlers on the main thread and restoring them in `finally`, and executing non-short-circuiting reverse teardown (`runtime.terminate` → `hypervisor.stop` → `firewall.remove` → `drop_page_caches` → `unmount` → `close_volume` → `zeroize_buffer`).
  - `tests/unit/test_lifecycle_manager.py`: TDD unit tests using Fake/Spy adapters verifying happy paths (`KVM_WINAPPS`, `WINE_BOTTLES`, `PROTON_LUTRIS`), partial rollback, non-short-circuiting teardown, `KeyboardInterrupt` signal handler restoration, and zero passphrase leakage.
- **Milestone 3 — LUKS Adapter, Command Runner & RAM Zeroization**:
  - `src/raol/adapters/errors.py` & `src/raol/adapters/command.py`: `AdapterExecutionError(RuntimeError)`, `CommandResult`, `CommandRunnerProtocol`, and `SubprocessCommandRunner` (`shell=False`, `capture_output=True`, `check=False`, without leaking sensitive input).
  - `src/raol/adapters/luks.py`: `CryptsetupLuksAdapter` conforming to `LuksAdapterProtocol` (`open_volume`, `close_volume`), passing `bytearray` passphrases exclusively via `stdin` `--key-file=-` and validating `mapper_name`.
  - `src/raol/adapters/cleanup.py`: `SecureKeyBuffer` (context manager auto-zeroizing on exit and blocking post-wipe access) and `LinuxCleanupAdapter` conforming to `CleanupAdapterProtocol` (`zeroize_buffer`, `drop_page_caches`).
  - `src/raol/adapters/__init__.py`: Export adapter classes, command runner, and error types.
  - `tests/unit/test_command_runner.py`, `tests/unit/test_luks_adapter.py`, `tests/unit/test_cleanup_adapter.py`: TDD unit tests verifying protocol conformance, zero passphrase leakage, in-place zeroization, and `drop_page_caches` with `tmp_path`.
- **Milestone 2 — Isolation Generators (`nftables` & `libvirt` XML)**:
  - `src/raol/core/generators/nftables.py`: `generate_nftables_ruleset` (dedicated `table inet raol_<network>`, 2-port IN/OUT isolation, IPv4/IPv6 Address/Network/None support, interface-scoped `drop`) and `generate_nftables_teardown`.
  - `src/raol/core/generators/libvirt_xml.py`: `generate_isolated_network_xml` (without `<forward>`) and `generate_domain_xml` (KVM/WinApps with `vcpu`, `cputune`, `memtune`, VirtIO `disk` + `iotune`, and VirtIO `interface`) built with `xml.etree.ElementTree`.
  - `src/raol/core/generators/__init__.py`: Export generator functions.
  - `tests/unit/test_nftables_generator.py` & `tests/unit/test_libvirt_xml_generator.py`: TDD unit test suite for rulesets, teardown, XML structure, and security edge cases.
- **Milestone 1 — Domain Models, Security Validation & System Protocols**:
  - `src/raol/domain/errors.py`: `DomainValidationError(ValueError)` exception.
  - `src/raol/domain/models.py` & `src/raol/domain/__init__.py`: Immutable `@dataclass(frozen=True, slots=True)` models (`ExecutionGroup`, `FirewallPolicy`, `ResourceLimits`, `LuksVolumeConfig`, `AppProfile`) with security boundary validation in `__post_init__`.
  - `src/raol/core/protocols.py`: `typing.Protocol` interfaces for `LuksAdapterProtocol` (`bytearray` passphrase), `MountAdapterProtocol`, `FirewallAdapterProtocol`, `HypervisorAdapterProtocol`, `RuntimeAdapterProtocol`, and `CleanupAdapterProtocol`.
  - `tests/unit/test_domain_models.py` & `tests/unit/test_core_protocols.py`: TDD unit test suite covering happy paths, security edge cases, and immutability.
- **ADR 0002** (`docs/en/adr/0002-product-specification-and-tech-stack.md`, `docs/vi/adr/0002-product-specification-and-tech-stack.md`): Confirmed `raol` product specification (3 backend groups: Wine/Bottles, Proton/Lutris, KVM/QEMU + WinApps), security model (2-port `nftables` isolated firewall, `libvirt`/Cgroups hard resource limits, RAM-only LUKS key handling, ephemeral cleanup lifecycle), and Python 3.12 tech stack (`pyproject.toml`, `pytest`, `ruff`, `mypy`).
- Python project configuration in `pyproject.toml` with `pytest`, `ruff`, `mypy` (strict mode), and `raol` CLI entrypoint.
- Modular package skeleton `src/raol/` (`domain/`, `core/`, `adapters/`, `cli.py`) and `tests/unit/`.
- TDD smoke test for `raol --version` in `tests/unit/test_cli_smoke.py`.
- `CHANGELOG.md` and `CHANGELOG.en.md` to record all project changes.

### Fixed
- **Propagate child process exit code (`fix/propagate-child-exit-code`)**:
  - `src/raol/core/protocols.py` & `src/raol/adapters/runtime.py`: Added `RuntimeAdapterProtocol.get_exit_code(pid) -> int | None`; `SubprocessRuntimeAdapter` records `returncode` when `is_running(pid)` observes `poll() is not None` or after `terminate(pid)` and returns it via `get_exit_code(pid)` (`None` if still running or unknown `pid`).
  - `src/raol/core/lifecycle.py` & `src/raol/cli.py`: `SecureLifecycleManager.run()` retrieves the child exit code via `runtime.get_exit_code(pid)` (falling back to `0` if `None`) and returns it in `LifecycleResult.exit_code`, allowing `raol launch` to print and return the actual child exit code.
  - `tests/unit/` & `tests/integration/test_loopback_staging.py`: Updated fakes/spies and unit tests for `RuntimeAdapterProtocol`, `SubprocessRuntimeAdapter`, `SecureLifecycleManager`, `raol launch`, and `test_loopback_staging_app_failure_still_cleans_up` (asserting `/bin/false` yields `exit_code == 1` with zero-residue cleanup).

### Changed
- Synchronized `README.md`, `README.en.md`, `docs/vi/architecture.md`, `docs/en/architecture.md`, `docs/vi/development-guide.md`, and `docs/en/development-guide.md` with Milestone 6 (`raol doctor`, `raol init`).
- Synchronized `README.md`, `README.en.md`, `docs/vi/architecture.md`, `docs/en/architecture.md`, `docs/vi/development-guide.md`, and `docs/en/development-guide.md` with Milestone 5 details, sample `profile.toml`, and `raol` CLI usage.
- Synchronized `docs/vi/architecture.md` and `docs/en/architecture.md` with `SecureLifecycleManager` and Milestone 4 error types.
- Updated `src/raol/core/protocols.py` (`LuksAdapterProtocol.open_volume`/`close_volume` and `CleanupAdapterProtocol.zeroize_buffer`/`drop_page_caches`) and synchronized `docs/vi/architecture.md` and `docs/en/architecture.md` for Milestone 3.
- Synchronized `docs/vi/architecture.md` and `docs/en/architecture.md` with Milestone 2 isolation generators.
- Synchronized `docs/vi/architecture.md` and `docs/en/architecture.md` with Milestone 1 domain models and system protocols.
- Updated `.gitignore` with Python environment and tool cache exclusions (`.venv/`, `__pycache__/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`, `build/`, `dist/`).
- Synchronized `README.md`, `README.en.md`, and `docs/vi/`, `docs/en/` with ADR 0002 and Milestone 0 status.
- Added mandatory post-task Conventional Commits rule and merge-to-`main` title + description requirement (`AGENTS.md`, `docs/vi/development-guide.md`, `docs/en/development-guide.md`).

## [0.0.1] - 2026-12-08

### Added
- Initialized engineering governance baseline (`AGENTS.md`, `LICENSE`, `README.md`, `README.en.md`, `.gitignore`).
- Initial bilingual technical documentation in `docs/vi/` and `docs/en/` including **ADR 0001**.
