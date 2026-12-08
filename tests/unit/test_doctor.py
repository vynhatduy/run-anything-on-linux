import json
from pathlib import Path

from raol.core.doctor import (
    CheckStatus,
    DoctorCheck,
    DoctorReport,
    EnvironmentProbeProtocol,
    SystemEnvironmentProbe,
    doctor_report_to_dict,
    format_doctor_report,
    run_doctor,
)
from raol.domain import ExecutionGroup


class _FakeProbe:
    def __init__(
        self,
        *,
        commands: set[str] | None = None,
        existing_paths: set[Path] | None = None,
        rw_paths: set[Path] | None = None,
        euid: int = 0,
    ) -> None:
        self._commands = commands if commands is not None else set()
        self._existing_paths = existing_paths if existing_paths is not None else set()
        self._rw_paths = rw_paths if rw_paths is not None else set()
        self._euid = euid

    def which(self, command: str) -> str | None:
        if command in self._commands:
            return f"/usr/bin/{command}"
        return None

    def path_exists(self, path: Path) -> bool:
        return path in self._existing_paths

    def path_readable_writable(self, path: Path) -> bool:
        return path in self._rw_paths

    def geteuid(self) -> int:
        return self._euid


def _full_commands() -> set[str]:
    return {"cryptsetup", "mount", "umount", "nft", "virsh", "wine", "bottles-cli", "lutris"}


def test_system_environment_probe_implements_protocol() -> None:
    probe = SystemEnvironmentProbe()
    assert isinstance(probe, EnvironmentProbeProtocol)
    assert isinstance(probe.geteuid(), int)


def test_doctor_all_tools_present_and_root_is_ok() -> None:
    probe = _FakeProbe(
        commands=_full_commands(),
        existing_paths={Path("/dev/kvm")},
        rw_paths={Path("/dev/kvm")},
        euid=0,
    )
    report = run_doctor(probe=probe)
    assert isinstance(report, DoctorReport)
    assert report.ok is True
    assert all(isinstance(check, DoctorCheck) for check in report.checks)
    assert all(check.status is CheckStatus.PASS for check in report.checks)


def test_doctor_missing_mandatory_tools_fails() -> None:
    commands = _full_commands() - {"cryptsetup", "nft"}
    probe = _FakeProbe(
        commands=commands,
        existing_paths={Path("/dev/kvm")},
        rw_paths={Path("/dev/kvm")},
        euid=0,
    )
    report = run_doctor(probe=probe)
    assert report.ok is False
    by_name = {check.name: check for check in report.checks}
    assert by_name["cryptsetup"].status is CheckStatus.FAIL
    assert by_name["nft"].status is CheckStatus.FAIL
    assert by_name["mount"].status is CheckStatus.PASS
    assert by_name["umount"].status is CheckStatus.PASS


def test_doctor_non_root_warns_but_remains_ok_when_tools_present() -> None:
    probe = _FakeProbe(
        commands=_full_commands(),
        existing_paths={Path("/dev/kvm")},
        rw_paths={Path("/dev/kvm")},
        euid=1000,
    )
    report = run_doctor(probe=probe)
    assert report.ok is True
    by_name = {check.name: check for check in report.checks}
    assert by_name["privileges"].status is CheckStatus.WARN


def test_doctor_kvm_missing_virsh_or_dev_kvm_fails_for_group_and_warns_for_none() -> None:
    probe_no_virsh = _FakeProbe(
        commands=_full_commands() - {"virsh"},
        existing_paths={Path("/dev/kvm")},
        rw_paths={Path("/dev/kvm")},
        euid=0,
    )
    report_group = run_doctor(group=ExecutionGroup.KVM_WINAPPS, probe=probe_no_virsh)
    assert report_group.ok is False
    assert {c.name: c.status for c in report_group.checks}["virsh"] is CheckStatus.FAIL

    report_all = run_doctor(group=None, probe=probe_no_virsh)
    assert report_all.ok is True
    assert {c.name: c.status for c in report_all.checks}["virsh"] is CheckStatus.WARN

    probe_no_kvm = _FakeProbe(
        commands=_full_commands(),
        existing_paths=set(),
        rw_paths=set(),
        euid=0,
    )
    report_kvm_group = run_doctor(group=ExecutionGroup.KVM_WINAPPS, probe=probe_no_kvm)
    assert report_kvm_group.ok is False
    assert {c.name: c.status for c in report_kvm_group.checks}["/dev/kvm"] is CheckStatus.FAIL

    report_kvm_all = run_doctor(group=None, probe=probe_no_kvm)
    assert report_kvm_all.ok is True
    assert {c.name: c.status for c in report_kvm_all.checks}["/dev/kvm"] is CheckStatus.WARN


def test_doctor_kvm_unwritable_dev_kvm_fails_for_group() -> None:
    probe = _FakeProbe(
        commands=_full_commands(),
        existing_paths={Path("/dev/kvm")},
        rw_paths=set(),
        euid=0,
    )
    report = run_doctor(group=ExecutionGroup.KVM_WINAPPS, probe=probe)
    assert report.ok is False
    assert {c.name: c.status for c in report.checks}["/dev/kvm"] is CheckStatus.FAIL


def test_doctor_wine_and_lutris_group_checks() -> None:
    probe_only_bottles = _FakeProbe(
        commands={"cryptsetup", "mount", "umount", "nft", "bottles-cli"},
        euid=0,
    )
    wine_ok = run_doctor(group=ExecutionGroup.WINE_BOTTLES, probe=probe_only_bottles)
    assert wine_ok.ok is True

    probe_no_wine = _FakeProbe(
        commands={"cryptsetup", "mount", "umount", "nft"},
        euid=0,
    )
    wine_fail = run_doctor(group=ExecutionGroup.WINE_BOTTLES, probe=probe_no_wine)
    assert wine_fail.ok is False

    lutris_fail = run_doctor(group=ExecutionGroup.PROTON_LUTRIS, probe=probe_no_wine)
    assert lutris_fail.ok is False


def test_doctor_format_text_and_json_dict() -> None:
    probe = _FakeProbe(
        commands=_full_commands() - {"lutris"},
        existing_paths={Path("/dev/kvm")},
        rw_paths={Path("/dev/kvm")},
        euid=1000,
    )
    report = run_doctor(group=None, probe=probe)
    text = format_doctor_report(report)
    assert "cryptsetup" in text
    assert "WARN" in text
    assert "PASS" in text

    payload = doctor_report_to_dict(report)
    serialized = json.dumps(payload)
    parsed = json.loads(serialized)
    assert parsed["ok"] is True
    assert parsed["group"] is None
    assert isinstance(parsed["checks"], list)
    assert len(parsed["checks"]) == len(report.checks)
