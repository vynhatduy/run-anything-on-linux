# Development Guide & Engineering Standards

## 1. Coding Standards

- **No Comments in Code**: Strictly no single-line comments, multi-line comments, JSDoc, XML doc, `TODO`, `FIXME`, or `HACK`. Use meaningful naming, single-responsibility functions/classes, explicit types, and behavior-describing tests instead. The only exception is mandatory license headers or compiler/tooling directives.
- **Simplicity & Clarity**: Avoid magic numbers, magic strings, dead code, unused dependencies, and unnecessary global state.
- **Proper Error Handling**: Never use empty catch blocks; never swallow exceptions; never return fake data to hide real errors.

## 2. Security

- Never hardcode passwords, tokens, API keys, or secrets in source code or config files.
- Validate all inputs at boundaries; guard against command injection and path traversal when interacting with Linux system primitives.
- Never log sensitive information.

## 3. Git & Git Worktree Workflow (Parallel Development)

The repository uses Git `2.43.0` with verified `git worktree` support.

- Do not commit directly to `main` unless explicitly instructed.
- Use scoped branches for each unit of work; after completing a task (once tests, lint, and type checks pass), always commit using standard **Conventional Commits** (`feat:`, `fix:`, `docs:`, `chore:`, `test:`, `refactor:`).
- When merging into `main` (e.g., `git merge --no-ff`), always include a full **title** and **description**.
- Never run `git push --force`, `git reset --hard`, or `git clean -fd` without explicit permission.
- When multiple sessions or AI Agents work in parallel:
  1. Each Agent must use an isolated `git worktree` and dedicated branch (for example: `git worktree add ../worktrees/feature-x -b feature/x`).
  2. Each Agent has an explicit file ownership scope; never edit another Agent's files or shared contracts without prior agreement.
  3. All tests must pass inside the Agent's own worktree before handoff for diff review and merge.
  4. Remove a worktree only after merging and verifying integration tests on the target branch.

## 4. Bilingual Documentation

All changes to architecture, workflows, APIs, or configuration must update both `docs/vi/` and `docs/en/` synchronously (along with `README.md` / `README.en.md` when usage instructions are affected).

## 5. TOML Profile Schema & CLI Usage

An application `profile.toml` file defines top-level fields (`name`, `group`, `executable`) and three tables (`[firewall]`, `[resources]`, `[storage]`):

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

`raol` CLI commands:
- `.venv/bin/raol doctor [--group {wine_bottles,proton_lutris,kvm_winapps}] [--json]`: Check mandatory host tools, `euid` privileges, and execution-group prerequisites.
- `.venv/bin/raol init <name> --group {wine_bottles,proton_lutris,kvm_winapps} [--output <path>] [--image-path <path>] [--mount-point <path>] [--executable <cmd>] [--force]`: Generate a default `profile.toml` (prints to `stdout` by default; exits with code `2` if `--output` already exists without `--force`).
- `.venv/bin/raol validate profile.toml`: Validate `profile.toml` schema and security boundaries.
- `.venv/bin/raol export-desktop profile.toml --output notepad-plus.desktop`: Generate an XDG `.desktop` entry (prints to `stdout` when `--output` is omitted).
- `.venv/bin/raol launch profile.toml [--disk-source <path>] [--passphrase-stdin]`: Launch the application inside the sandbox; passphrase is read via `getpass.getpass` or `stdin` into `SecureKeyBuffer` (no `--passphrase` CLI flag is exposed).
- `.venv/bin/raol snapshot create <profile.toml> --output-dir <dir> [--force]`: Package `profile.toml`, `image.luks`, and `manifest.json` (with SHA-256 checksums) into `.raol-snap.tar.gz`.
- `.venv/bin/raol snapshot list <snapshot_dir> [--json]`: List snapshots in a directory sorted newest-first.
- `.venv/bin/raol snapshot restore <archive.tar.gz> --target-dir <dir> [--force]`: Verify `TarInfo` safety and SHA-256 checksums before extracting `profile.toml` and `image.luks` to the target directory (exits with code `2` on validation errors, existing target files without `--force`, checksum mismatch, or invalid archives).
- `.venv/bin/raol run <name> [--group ...] [--url ...] [--app-exe ...] [--workspace ...] [--size-gib ...] [--sha256 ...] [--allow-insecure-http] [--auto-setup] [--reinstall] [--passphrase-stdin]`: Check host prerequisites, create LUKS2 image and download/install app (when missing or with `--reinstall`), generate `profile.toml`, and launch via `SecureLifecycleManager` in one idempotent command.
- `./scripts/raol-app [--dry-run] <name> [raol run options...]`: Wrapper that grants/revokes `xhost +SI:localuser:root` via `trap` and runs `sudo -E .venv/bin/raol run "$@"`.

## 6. Host Dependency Setup (Debian/Ubuntu)

To preview the system package installation plan without `sudo`:

```bash
./scripts/setup_host.sh --dry-run --group all
```

To install packages as `root` and run `.venv/bin/raol doctor`:

```bash
sudo ./scripts/setup_host.sh --group all
```

## 7. Opt-in Loopback Staging Test

To verify the real LUKS2, `mount`/`umount`, `nftables`, and zero-residue teardown lifecycle on a Linux host (skipped by default in unprivileged runs), run:

```bash
sudo ./scripts/run_loopback_staging.sh
```

The script verifies `root` privileges, runs `.venv/bin/raol doctor`, and executes `RAOL_RUN_STAGING=1 .venv/bin/pytest -v -s tests/integration/test_loopback_staging.py`.
