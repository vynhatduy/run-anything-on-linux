# ADR 0002: Product Specification, Security Architecture, and Python Tech Stack

- **Status**: Accepted
- **Date**: 2026-12-08
- **Supersedes (Deferred Decision in)**: [ADR 0001](0001-repository-initialization-and-engineering-baseline.md)

## Context

Following the governance and engineering baseline established in ADR 0001, the project owner confirmed the product specification, security model, and target technology stack for `run-anything-on-linux` (`raol`).

Running Windows applications on Linux spans multiple compatibility and virtualization backends—Wine/Bottles, Proton/Lutris, and KVM/QEMU + WinApps—each carrying distinct operational, isolation, and security risks. Without strict network isolation, resource limits, encrypted storage, and deterministic teardown, executing untrusted or semi-trusted Windows binaries can expose the host filesystem, network, and hardware resources.

## Decision

### 1. Product Specification (`raol` - Run Anything On Linux)
- **Application Type**: Linux CLI & Ephemeral Secure Sandbox Launcher (`raol`).
- **Execution Backends (3 Groups)**:
  1. **Group 1**: Wine / Bottles.
  2. **Group 2**: Proton / Lutris.
  3. **Group 3**: KVM / QEMU + WinApps.

### 2. Core Security & Lifecycle Architecture
1. **Two-Port Isolated Firewall (`nftables`)**:
   - Use an isolated virtual network with default `DROP` for all traffic.
   - Allow only a single inbound port (e.g., RDP from host) and a single outbound port (optionally restricted by destination IP) managed via `nftables`.
2. **Hard Resource Limits (`libvirt` + Linux Cgroups)**:
   - Enforce CPU pinning and quota (`<cputune>`), memory hard limit (`<memtune>` `hard_limit`), and block I/O read/write/IOPS throttling (`<iotune>`).
3. **Full Encryption (LUKS)**:
   - Store VM/sandbox data inside LUKS-encrypted volumes.
   - Only the Secure Launcher holds the key in RAM and passes it via `stdin` pipe to `cryptsetup`; keys are never written to disk.
4. **Ephemeral Lifecycle**:
   - Deterministic sequence: Unlock → Mount → Apply Firewall → Start VM/App → Monitor PID.
   - Immediately upon application exit, stop signal, or error: force-terminate process/VM, clear RAM cache, unmount, run `cryptsetup luksClose`, and zero/destroy the key in RAM.

### 3. Tech Stack & Modular Architecture
- **Language & Runtime**: Python 3.12 (`3.12.3` available on host).
- **Packaging & Quality Tooling**: `pyproject.toml`, `pytest` (unit/integration testing), `ruff` (linting & formatting), `mypy` (strict static type checking).
- **Package Structure (Separation of Concerns & Dependency Inversion)**:
  - `src/raol/domain/`: Pure domain models, validation rules, and backend/security policies.
  - `src/raol/core/`: Ephemeral lifecycle orchestration and use-case coordination depending only on Protocols/abstractions.
  - `src/raol/adapters/`: Concrete system adapters (`cryptsetup`, `virsh`, `nft`, `mount`) implementing core Protocols.
  - `src/raol/cli.py`: CLI presentation entrypoint with no business logic.
  - `tests/unit/`: Unit tests using mocks/fakes for system Protocols so tests run without root privileges.

## Consequences

- **Positive**:
  - Clear Separation of Concerns and Dependency Inversion allow full unit testing of lifecycle, security policies, and error handling without requiring root privileges or live VMs.
  - Standard Python 3.12 toolchain (`pyproject.toml`, `pytest`, `ruff`, `mypy`) provides fast feedback, static type safety, and consistent formatting.
- **Trade-offs / Constraints**:
  - System adapters (`cryptsetup`, `virsh`, `nft`, `mount`) still require integration verification in privileged Linux environments in later milestones.
  - Strict adherence to no-comment source code and TDD (`RED → GREEN → REFACTOR`) remains mandatory across all modules.
