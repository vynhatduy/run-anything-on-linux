# Testing Strategy

## 1. Core Principle: TDD (Red → Green → Refactor)

Every feature containing testable logic must follow all 3 steps:

1. **RED**: Write tests verifying real behavior before writing production code. Run tests and confirm they fail for the expected reason.
2. **GREEN**: Write minimal production code to make the tests pass. Do not add unrequested features. Re-run tests to confirm GREEN.
3. **REFACTOR**: Optimize structure, remove duplication, improve naming and separation of concerns. Re-run all relevant tests to ensure no regressions.

## 2. Test Levels

- **Unit Tests (`tests/unit/`)**: Test pure logic in `domain/`, `core/`, and `cli.py` using mocks/fakes for system Adapters/Protocols (`cryptsetup`, `virsh`, `nft`, `mount`), running completely without root privileges.
- **Integration Tests (`tests/integration/`)**: Verify end-to-end interactions between `raol init`, `raol launch`, and real Linux tools (`cryptsetup`, `mkfs.ext4`, `mount`, `umount`, `nft`) on a temporary 64 MiB LUKS2 loopback image. Marked with `@pytest.mark.integration` and **skipped** by default unless `RAOL_RUN_STAGING=1`, root privileges (`euid == 0`), and required system binaries are present.
- **Smoke / CLI Contract Tests**: Verify `raol` entrypoint behavior (e.g., `raol --version`, non-zero exit codes on invalid arguments).

## 3. Test Quality Rules

- Never write production code before tests.
- Never modify tests merely to make a flawed implementation pass.
- Never disable, skip, or delete failing tests.
- Never write fake or empty tests.
- Prefer testing observable behavior over internal implementation details.

## 4. Test Runner & Static Quality Tools

The project uses `pytest`, `ruff`, and `mypy` (configured in `pyproject.toml`):

```bash
.venv/bin/pytest -v
.venv/bin/ruff check src tests
.venv/bin/ruff format --check src tests
.venv/bin/mypy src tests
```

To run the opt-in loopback staging test on a Linux host with root privileges:

```bash
sudo ./scripts/run_loopback_staging.sh
```
