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
- `src/raol/core/`: Ephemeral lifecycle orchestration (Unlock & Immediate Zeroize → Mount → Apply Firewall → Start VM/App → Monitor PID → Non-short-circuiting Reverse Teardown) depending only on `Protocol` interfaces in `src/raol/core/protocols.py` (`LuksAdapterProtocol`, `MountAdapterProtocol`, `FirewallAdapterProtocol`, `HypervisorAdapterProtocol`, `RuntimeAdapterProtocol`, `CleanupAdapterProtocol`, using `bytearray` for LUKS passphrases to support RAM zeroization), implemented in `lifecycle.py` (`SecureLifecycleManager`, `LifecycleResult`) and `errors.py` (`LifecycleExecutionError`, `LifecycleTeardownError`), plus pure isolation generators in `src/raol/core/generators/` (`nftables.py` for isolated `raol_<network>` table rulesets/teardown and `libvirt_xml.py` using `xml.etree.ElementTree` for isolated `<network>` without `<forward>` and KVM `<domain>` XML with `cputune`, `memtune`, and `iotune`).
- `src/raol/adapters/`: Concrete system adapters (`cryptsetup`, `virsh`, `nft`, `mount`), including `command.py` (`SubprocessCommandRunner` executing with `shell=False`, `CommandRunnerProtocol`, and `CommandResult`), `errors.py` (`AdapterExecutionError` without secret leakage), `luks.py` (`CryptsetupLuksAdapter` passing `bytearray` passphrases exclusively via `stdin` `--key-file=-`), and `cleanup.py` (`SecureKeyBuffer` zeroizing bytes on context exit and `LinuxCleanupAdapter` for RAM zeroization and page cache dropping).
- `src/raol/cli.py` & `src/raol/__main__.py`: CLI entrypoint layer (`raol`), containing no business logic.
- `tests/unit/`: Unit tests executed with `pytest` using mocks/fakes for system Protocols without requiring root privileges.

## 4. Error Handling & Observability Strategy

- Explicitly distinguish **Validation Errors**, **Business Errors**, and **Infrastructure Errors**.
- Internal errors must never expose stack traces or sensitive internals across end-user boundaries.
- Structured logging must never record LUKS keys, passwords, tokens, or secrets.
