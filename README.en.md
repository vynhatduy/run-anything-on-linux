# run-anything-on-linux (`raol`)

[Phiên bản tiếng Việt](README.md) | [Changelog](CHANGELOG.en.md)

## 1. Project Introduction

`run-anything-on-linux` (`raol`) is a Linux CLI & Ephemeral Secure Sandbox Launcher for running Windows applications on Linux with strict network isolation, hard resource limits, full LUKS encryption, and automatic ephemeral teardown.

## 2. Goals and Scope

- Support running Windows applications on Linux across 3 backend groups:
  1. **Group 1**: Wine / Bottles.
  2. **Group 2**: Proton / Lutris.
  3. **Group 3**: KVM / QEMU + WinApps.
- Core security and lifecycle guarantees:
  1. **Two-Port Isolated Firewall (`nftables`)**: Isolated virtual network with default `DROP` for all traffic, allowing only 1 inbound port (e.g., RDP from host) and 1 outbound port (optionally restricted by destination IP).
  2. **Hard Resource Limits (`libvirt` + Linux Cgroups)**: Enforce `<cputune>` pinning & quota, `<memtune>` `hard_limit`, and `<iotune>` read/write/IOPS throttling.
  3. **Full Encryption (LUKS)**: Store VM/sandbox data inside LUKS volumes; only the Secure Launcher holds the key in RAM and passes it via `stdin` pipe to `cryptsetup`, never writing keys to disk.
  4. **Ephemeral Lifecycle**: Unlock → Mount → Apply Firewall → Start VM/App → Monitor PID → Immediately upon exit, stop signal, or error, force-terminate process/VM, clear RAM cache, unmount, run `cryptsetup luksClose`, and destroy the key in RAM.
- Current scope (**Milestone 9 - One-Command Run & Idempotent Provisioner**): Completed domain models, generators (`nftables`, `libvirt`, `.desktop`), TOML profile loader (`load_app_profile`), environment doctor (`run_doctor`), profile scaffolder (`build_default_profile`, `render_profile_toml`), encrypted snapshot manager (`create_snapshot`, `list_snapshots`, `restore_snapshot`), idempotent app provisioner & downloader (`AppProvisioner`, `UrllibDownloader`, `ProvisionConfig`, `ProvisionResult`), host setup script (`scripts/setup_host.sh`), one-command wrapper (`scripts/raol-app`), all 6 system adapters, ephemeral lifecycle orchestrator (`SecureLifecycleManager`), and `raol` CLI (`--version`, `doctor`, `init`, `validate`, `export-desktop`, `launch`, `run`, `snapshot`).

## 3. Main Features

- **Implemented (Milestones 0 – 9)**:
  - `raol` CLI: `--version`, `doctor [--group {wine_bottles,proton_lutris,kvm_winapps}] [--json]`, `init <name> --group <group> [--output <path>] [--image-path <path>] [--mount-point <path>] [--executable <cmd>] [--force]`, `validate <profile.toml>`, `export-desktop <profile.toml> [--output <path>]`, `launch <profile.toml> [--disk-source <path>] [--passphrase-stdin]`, `run <name> [--group ...] [--url ...] [--app-exe ...] [--workspace ...] [--size-gib ...] [--sha256 ...] [--allow-insecure-http] [--auto-setup] [--reinstall] [--passphrase-stdin]`, `snapshot {create,list,restore}`.
  - One-Command Provisioner (`src/raol/core/provisioner.py`) & Wrapper (`scripts/raol-app`): runs `run_doctor`, creates LUKS2 + `ext4` image, downloads and installs `.exe`/`.msi`/`.zip` (SHA-256 verification, `file://` blocked, Zip Slip protection), generates `run.sh` and `profile.toml` idempotently, and launches via `SecureLifecycleManager`.
  - Snapshot Manager (`src/raol/core/snapshot.py`): packages `profile.toml`, `image.luks`, and `manifest.json` into `.raol-snap.tar.gz`, lists snapshots newest-first, verifies SHA-256 checksums, and enforces strict TarInfo Tar Slip checks before restoring.
  - Host Setup (`scripts/setup_host.sh`): supports `--group <core|wine_bottles|proton_lutris|kvm_winapps|all>` and `--dry-run`, installs packages via `apt-get`, and runs `.venv/bin/raol doctor`.
  - Environment Doctor (`src/raol/core/doctor.py`) checking host prerequisites (`cryptsetup`, `mount`, `umount`, `nft`, `virsh`, `/dev/kvm`, `wine`/`bottles-cli`, `lutris`) and `euid` privileges.
  - Profile Scaffolder (`src/raol/core/scaffold.py`) building valid default profiles and rendering safe TOML for every `ExecutionGroup`.
  - TOML Profile Loader (`src/raol/core/config.py`) with strict type and security boundary validation.
  - Generators (`nftables` 2-port firewall, `libvirt` isolated network & domain XML, XDG `.desktop` entry).
  - System Adapters (`CryptsetupLuksAdapter`, `LinuxMountAdapter`, `NftablesFirewallAdapter`, `LibvirtHypervisorAdapter`, `SubprocessRuntimeAdapter`, `LinuxCleanupAdapter`) and `SecureLifecycleManager`.

## 4. Technologies Used

- **Language & Runtime**: Python `3.12.3` (`>= 3.12`).
- **Packaging & Environment Management**: `pyproject.toml`, `uv`.
- **Testing & Code Quality**: `pytest`, `ruff` (linter & formatter), `mypy` (strict mode).
- **Target Linux Primitives**: `nftables` (`nft`), `libvirt` (`virsh`), Linux Cgroups, `cryptsetup` (LUKS), `mount`.
- **Version Control**: Git (`2.43.0`, with `git worktree` support).

## 5. Architecture Overview

The project applies Separation of Concerns and Dependency Inversion (`src/raol/domain`, `src/raol/core`, `src/raol/adapters`, `src/raol/cli.py`). All system calls (`cryptsetup`, `virsh`, `nft`, `mount`) go through Adapters/Protocols so unit tests can run with mocks without root privileges. Details are documented in [docs/en/architecture.md](docs/en/architecture.md).

## 6. Environment Requirements

- Operating System: Linux.
- Python `>= 3.12` (verified on `3.12.3`).
- `uv` (or `pip`) for virtual environment and dev dependency installation.
- Git `>= 2.43` (with `git worktree` support).

## 7. Installation Guide

```bash
git clone <repository-url>
cd run-anything-on-linux
uv venv --python 3.12
uv pip install --python .venv/bin/python -e ".[dev]"
```

## 8. Environment Configuration

- Never commit `.env` files or sensitive credentials to the repository (configured in `.gitignore`).
- LUKS keys are held exclusively in RAM during execution and never persisted in config files or disk-backed environment variables.

## 9. Running the Project

Sample `profile.toml` configuration:

```toml
name = "notepad-plus"
group = "wine_bottles"
executable = "/mnt/raol/notepad/drive_c/Program Files/Notepad++/notepad++.exe"

[firewall]
isolated_network_name = "raol-net0"
inbound_port = 8080
outbound_port = 443
allowed_outbound_ip = "93.184.216.34"
protocol = "tcp"

[resources]
pinned_vcpus = [0, 1]
cpu_period_us = 100000
cpu_quota_us = 150000
ram_hard_limit_mib = 2048
io_read_bytes_sec = 104857600
io_write_bytes_sec = 52428800
io_read_iops_sec = 2000
io_write_iops_sec = 1000

[storage]
image_path = "/var/lib/raol/images/notepad.img"
mapper_name = "raol_notepad"
mount_point = "/mnt/raol/notepad"
```

Main CLI commands:

```bash
.venv/bin/raol --version
.venv/bin/python -m raol --version
.venv/bin/raol doctor
.venv/bin/raol init notepad-plus --group wine_bottles --output profile.toml
.venv/bin/raol validate profile.toml
.venv/bin/raol export-desktop profile.toml --output notepad-plus.desktop
.venv/bin/raol launch profile.toml
./scripts/raol-app notepad --url https://example.com/notepad-installer.exe
.venv/bin/raol snapshot create profile.toml --output-dir ./snapshots
.venv/bin/raol snapshot list ./snapshots --json
.venv/bin/raol snapshot restore ./snapshots/notepad-plus-20261208T000000Z.raol-snap.tar.gz --target-dir ./restored
```

## 10. Running Tests

```bash
.venv/bin/pytest -v
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
.venv/bin/mypy src tests
```

TDD workflow and testing strategy are defined in [docs/en/testing-strategy.md](docs/en/testing-strategy.md).

## 11. Building the Project

```bash
.venv/bin/python -m pip install --no-build-isolation --no-deps -e .
```

## 12. Directory Structure

```text
run-anything-on-linux/
├── .gitignore
├── AGENTS.md
├── CHANGELOG.md
├── CHANGELOG.en.md
├── LICENSE
├── README.md
├── README.en.md
├── pyproject.toml
├── src/
│   └── raol/
│       ├── __init__.py
│       ├── __main__.py
│       ├── cli.py
│       ├── adapters/
│       │   └── __init__.py
│       ├── core/
│       │   └── __init__.py
│       └── domain/
│           └── __init__.py
├── tests/
│   └── unit/
│       ├── __init__.py
│       └── test_cli_smoke.py
└── docs/
    ├── vi/
    │   ├── adr/
    │   │   ├── 0001-repository-initialization-and-engineering-baseline.md
    │   │   └── 0002-product-specification-and-tech-stack.md
    │   ├── architecture.md
    │   ├── development-guide.md
    │   ├── project-overview.md
    │   └── testing-strategy.md
    └── en/
        ├── adr/
        │   ├── 0001-repository-initialization-and-engineering-baseline.md
        │   └── 0002-product-specification-and-tech-stack.md
        ├── architecture.md
        ├── development-guide.md
        ├── project-overview.md
        └── testing-strategy.md
```

## 13. Related Documentation

- Mandatory AI Agent Rules: [AGENTS.md](AGENTS.md)
- Changelog: [CHANGELOG.en.md](CHANGELOG.en.md)
- Project Overview & Requirements: [docs/en/project-overview.md](docs/en/project-overview.md)
- System Architecture: [docs/en/architecture.md](docs/en/architecture.md)
- Testing Strategy (TDD): [docs/en/testing-strategy.md](docs/en/testing-strategy.md)
- Development Guide & Git Worktree: [docs/en/development-guide.md](docs/en/development-guide.md)
- Architecture Decision Record (ADR 0001): [docs/en/adr/0001-repository-initialization-and-engineering-baseline.md](docs/en/adr/0001-repository-initialization-and-engineering-baseline.md)
- Architecture Decision Record (ADR 0002): [docs/en/adr/0002-product-specification-and-tech-stack.md](docs/en/adr/0002-product-specification-and-tech-stack.md)

## 14. Contributing and Development Workflow

1. Read and comply with [AGENTS.md](AGENTS.md) and [docs/en/development-guide.md](docs/en/development-guide.md).
2. Work on a dedicated branch (or a dedicated `git worktree` when running parallel sessions/Agents).
3. Strictly follow TDD (Red → Green → Refactor) and the no-comment source code rule.
4. Keep Vietnamese (`docs/vi/`), English (`docs/en/`), and `CHANGELOG.md` / `CHANGELOG.en.md` synchronized before completing any task.
