import subprocess
import sys

import pytest

from raol import __version__
from raol.cli import main


def test_cli_version_prints_package_version_and_exits_zero(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])

    captured = capsys.readouterr()
    assert exc_info.value.code == 0
    assert f"raol {__version__}" in captured.out


def test_cli_unknown_argument_exits_nonzero(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--unknown-flag"])

    captured = capsys.readouterr()
    assert exc_info.value.code == 2
    assert "unrecognized arguments: --unknown-flag" in captured.err


def test_cli_module_entrypoint_version() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "raol", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert result.stdout.strip() == f"raol {__version__}"
