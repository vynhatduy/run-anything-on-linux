# Project Overview & Requirements Analysis

## 1. General Information

- **Project Name**: `run-anything-on-linux` (`raol`)
- **License**: MIT License (`LICENSE`, Copyright (c) 2026 Duy)
- **Current Status**: Product specification & tech stack confirmed (ADR 0002), and Milestone 0 completed (Engineering & Test Foundation with `pyproject.toml`, `pytest`, `ruff`, `mypy`, and `raol --version` CLI entrypoint).

## 2. Confirmed Product Specification

- **Application Type**: Linux CLI & Ephemeral Secure Sandbox Launcher (`raol`).
- **3 Backend Groups for Running Windows Applications on Linux**:
  1. **Group 1**: Wine / Bottles.
  2. **Group 2**: Proton / Lutris.
  3. **Group 3**: KVM / QEMU + WinApps.
- **Core Requirements & Security Model**:
  1. **Two-Port Isolated Firewall (`nftables`)**: Isolated virtual network with default `DROP` for all traffic, allowing only 1 inbound port (e.g., RDP from host) and 1 outbound port (optionally restricted by destination IP).
  2. **Hard Resource Limits (`libvirt` + Linux Cgroups)**: Enforce `<cputune>` pinning & quota, `<memtune>` `hard_limit`, and `<iotune>` read/write/IOPS throttling.
  3. **Full Encryption (LUKS)**: Store VM/sandbox data inside LUKS-encrypted volumes; only the Secure Launcher holds the key in RAM and passes it via `stdin` pipe to `cryptsetup`, never writing keys to disk.
  4. **Ephemeral Lifecycle**: Unlock → Mount → Apply Firewall → Start VM/App → Monitor PID → Immediately upon exit, stop signal, or error, force-terminate process/VM, clear RAM cache, unmount, run `cryptsetup luksClose`, and destroy the key in RAM.

## 3. Tech Stack & Engineering Standards

- **Language & Runtime**: Python `3.12.3` (`>= 3.12`).
- **Tooling**: `pyproject.toml`, `pytest`, `ruff`, `mypy` (strict mode).
- **Mandatory Rules**:
  - Enforce TDD (Red → Green → Refactor).
  - Source code comments are strictly prohibited (except mandatory license headers or compiler/tooling directives).
  - Synchronized bilingual documentation in `docs/vi/` and `docs/en/` (alongside `README.md`, `README.en.md`, `CHANGELOG.md`, `CHANGELOG.en.md`).
  - Parallel AI Agent development using `git worktree` with isolated branches and file scopes.
