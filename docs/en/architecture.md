# System Architecture

## 1. Architecture Status

The implementation architecture of `raol` is confirmed in [ADR 0002](adr/0002-product-specification-and-tech-stack.md), adhering to Separation of Concerns and Dependency Inversion on Python 3.12.

## 2. Mandatory Architectural Principles

- **Separation of Concerns**: Clearly separate CLI presentation (`cli.py`), domain rules (`domain/`), lifecycle orchestration (`core/`), and system adapters (`adapters/`).
- **High Cohesion & Low Coupling**: Group closely related logic together; communicate across layers through explicit Protocols/interfaces.
- **Dependency Inversion**: Business logic in `core/` and `domain/` must not depend directly on concrete OS tools (`cryptsetup`, `virsh`, `nft`, `mount`). All system calls must go through Adapters/Protocols so unit tests can run with mocks without root privileges.
- **No Over-Engineering**: Introduce abstractions only when justified by testability, security isolation, or maintainability.
- **Security by Design**: Validate all inputs at boundaries; pass LUKS keys exclusively via RAM and `stdin` pipe; execute deterministic cleanup even on errors or stop signals.

## 3. Module Structure (`src/raol/` & `tests/`)

- `src/raol/domain/`: Pure domain models (`ExecutionGroup`, `FirewallPolicy`, `ResourceLimits`, `LuksVolumeConfig`, `AppProfile`), `DomainValidationError`, and boundary validation rules enforced in `__post_init__` (immutable via `@dataclass(frozen=True, slots=True)`).
- `src/raol/core/`: Ephemeral lifecycle orchestration (Unlock & Immediate Zeroize → Mount → Apply Firewall → Start VM/App → Monitor PID → Non-short-circuiting Reverse Teardown) depending only on `Protocol` interfaces in `src/raol/core/protocols.py` (`LuksAdapterProtocol`, `MountAdapterProtocol`, `FirewallAdapterProtocol`, `HypervisorAdapterProtocol`, `RuntimeAdapterProtocol`, `CleanupAdapterProtocol`, using `bytearray` for LUKS passphrases to support RAM zeroization), implemented in `lifecycle.py` (`SecureLifecycleManager`, `LifecycleResult`), `errors.py` (`LifecycleExecutionError`, `LifecycleTeardownError`, `SnapshotError`, `ProvisioningError`), `config.py` (`load_app_profile` using `tomllib` with strict type validation), `doctor.py` (`run_doctor`, `EnvironmentProbeProtocol`, `SystemEnvironmentProbe`, `format_doctor_report`, `doctor_report_to_dict`), `scaffold.py` (`build_default_profile`, `render_profile_toml`), `snapshot.py` (`SnapshotInfo`, `RestoredSnapshot`, `create_snapshot`, `list_snapshots`, `restore_snapshot` using stdlib `tarfile`/`hashlib`/`json`/`datetime` with SHA-256 verification and strict `TarInfo` Tar Slip protection), `provisioner.py` (`AppProvisioner`, `UrllibDownloader`, `ProvisionConfig`, `ProvisionResult`, `DownloaderProtocol`, `ProvisionerProtocol`, `resolve_default_workspace` for idempotent LUKS2 image provisioning and `.exe`/`.msi`/`.zip` installation with Zip Slip protection), plus pure isolation generators in `src/raol/core/generators/` (`nftables.py` for isolated `raol_<network>` table rulesets/teardown, `libvirt_xml.py` using `xml.etree.ElementTree` for isolated `<network>` without `<forward>` and KVM `<domain>` XML with `cputune`, `memtune`, and `iotune`, and `desktop.py` for XDG `.desktop` entry generation with `shlex.quote`).
- `src/raol/adapters/`: Concrete system adapters (`cryptsetup`, `virsh`, `nft`, `mount`), including `command.py` (`SubprocessCommandRunner` executing with `shell=False`, `CommandRunnerProtocol`, and `CommandResult`), `errors.py` (`AdapterExecutionError` without secret leakage), `luks.py` (`CryptsetupLuksAdapter` passing `bytearray` passphrases exclusively via `stdin` `--key-file=-`), `mount.py` (`LinuxMountAdapter` invoking `mount`/`umount`), `firewall.py` (`NftablesFirewallAdapter` running `nft -f -` via `input_data`), `hypervisor.py` (`LibvirtHypervisorAdapter` invoking `virsh net-create`/`create`/`destroy`), `runtime.py` (`SubprocessRuntimeAdapter` using `subprocess.Popen(..., shell=False)` with injectable `popen_factory` and exit code tracking via `get_exit_code`), and `cleanup.py` (`SecureKeyBuffer` zeroizing bytes on context exit and `LinuxCleanupAdapter` for RAM zeroization and page cache dropping).
- `src/raol/cli.py` & `src/raol/__main__.py`: CLI entrypoint layer (`raol`) providing `--version`, `doctor`, `init`, `validate`, `export-desktop`, `launch` (reading passphrases into `SecureKeyBuffer` via `stdin` or `getpass.getpass`, without a `--passphrase` flag, and redacting secrets on `stderr`), `run` (one-command idempotent flow combining `AppProvisioner` and `SecureLifecycleManager` with separate `SecureKeyBuffer` instances), `snapshot {create,list,restore}`, plus `build_lifecycle_manager()` / `build_provisioner()`, containing no business logic.
- `tests/unit/`: Unit tests executed with `pytest` using mocks/fakes for system Protocols without requiring root privileges.

## 4. Error Handling & Observability Strategy

- Explicitly distinguish **Validation Errors**, **Business Errors**, and **Infrastructure Errors**.
- Internal errors must never expose stack traces or sensitive internals across end-user boundaries.
- Structured logging must never record LUKS keys, passwords, tokens, or secrets.
