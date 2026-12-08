import os
import shutil
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Protocol, runtime_checkable

from raol.domain import ExecutionGroup

_MANDATORY_TOOLS = ("cryptsetup", "mount", "umount", "nft")
_KVM_DEVICE = Path("/dev/kvm")


class CheckStatus(Enum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"


@dataclass(frozen=True, slots=True)
class DoctorCheck:
    name: str
    status: CheckStatus
    message: str


@dataclass(frozen=True, slots=True)
class DoctorReport:
    checks: tuple[DoctorCheck, ...]
    group: ExecutionGroup | None = None

    @property
    def ok(self) -> bool:
        return not any(check.status is CheckStatus.FAIL for check in self.checks)


@runtime_checkable
class EnvironmentProbeProtocol(Protocol):
    def which(self, command: str) -> str | None: ...

    def path_exists(self, path: Path) -> bool: ...

    def path_readable_writable(self, path: Path) -> bool: ...

    def geteuid(self) -> int: ...


class SystemEnvironmentProbe:
    def which(self, command: str) -> str | None:
        return shutil.which(command)

    def path_exists(self, path: Path) -> bool:
        return path.exists()

    def path_readable_writable(self, path: Path) -> bool:
        return os.access(path, os.R_OK | os.W_OK)

    def geteuid(self) -> int:
        return os.geteuid()


def _check_command(
    probe: EnvironmentProbeProtocol,
    command: str,
    *,
    missing_status: CheckStatus,
) -> DoctorCheck:
    resolved = probe.which(command)
    if resolved is not None:
        return DoctorCheck(name=command, status=CheckStatus.PASS, message=f"Found at {resolved}")
    return DoctorCheck(
        name=command,
        status=missing_status,
        message=f"Command '{command}' not found in PATH",
    )


def _check_privileges(probe: EnvironmentProbeProtocol) -> DoctorCheck:
    euid = probe.geteuid()
    if euid == 0:
        return DoctorCheck(
            name="privileges",
            status=CheckStatus.PASS,
            message="Running as root (euid=0)",
        )
    return DoctorCheck(
        name="privileges",
        status=CheckStatus.WARN,
        message=f"Running as non-root (euid={euid}); privileged operations require root/sudo",
    )


def _check_kvm_winapps(
    probe: EnvironmentProbeProtocol,
    *,
    missing_status: CheckStatus,
) -> list[DoctorCheck]:
    checks = [_check_command(probe, "virsh", missing_status=missing_status)]
    if not probe.path_exists(_KVM_DEVICE):
        checks.append(
            DoctorCheck(
                name="/dev/kvm",
                status=missing_status,
                message="/dev/kvm does not exist",
            )
        )
    elif not probe.path_readable_writable(_KVM_DEVICE):
        checks.append(
            DoctorCheck(
                name="/dev/kvm",
                status=missing_status,
                message="/dev/kvm is not readable and writable",
            )
        )
    else:
        checks.append(
            DoctorCheck(
                name="/dev/kvm",
                status=CheckStatus.PASS,
                message="/dev/kvm exists and is readable/writable",
            )
        )
    return checks


def _check_wine_bottles(
    probe: EnvironmentProbeProtocol,
    *,
    missing_status: CheckStatus,
) -> list[DoctorCheck]:
    wine_path = probe.which("wine")
    bottles_path = probe.which("bottles-cli")
    if wine_path is not None:
        return [
            DoctorCheck(
                name="wine_bottles",
                status=CheckStatus.PASS,
                message=f"Found wine at {wine_path}",
            )
        ]
    if bottles_path is not None:
        return [
            DoctorCheck(
                name="wine_bottles",
                status=CheckStatus.PASS,
                message=f"Found bottles-cli at {bottles_path}",
            )
        ]
    return [
        DoctorCheck(
            name="wine_bottles",
            status=missing_status,
            message="Neither 'wine' nor 'bottles-cli' found in PATH",
        )
    ]


def _check_proton_lutris(
    probe: EnvironmentProbeProtocol,
    *,
    missing_status: CheckStatus,
) -> list[DoctorCheck]:
    return [_check_command(probe, "lutris", missing_status=missing_status)]


def run_doctor(
    group: ExecutionGroup | None = None,
    probe: EnvironmentProbeProtocol | None = None,
) -> DoctorReport:
    effective_probe = probe if probe is not None else SystemEnvironmentProbe()
    checks: list[DoctorCheck] = [
        _check_command(effective_probe, tool, missing_status=CheckStatus.FAIL)
        for tool in _MANDATORY_TOOLS
    ]
    checks.append(_check_privileges(effective_probe))

    group_missing_status = CheckStatus.FAIL if group is not None else CheckStatus.WARN

    if group is None or group is ExecutionGroup.KVM_WINAPPS:
        checks.extend(_check_kvm_winapps(effective_probe, missing_status=group_missing_status))
    if group is None or group is ExecutionGroup.WINE_BOTTLES:
        checks.extend(_check_wine_bottles(effective_probe, missing_status=group_missing_status))
    if group is None or group is ExecutionGroup.PROTON_LUTRIS:
        checks.extend(_check_proton_lutris(effective_probe, missing_status=group_missing_status))

    return DoctorReport(checks=tuple(checks), group=group)


def format_doctor_report(report: DoctorReport) -> str:
    header = (
        f"RAOL Environment Doctor (group={report.group.value})"
        if report.group is not None
        else "RAOL Environment Doctor (all groups)"
    )
    lines = [header]
    for check in report.checks:
        lines.append(f"[{check.status.value.upper()}] {check.name}: {check.message}")
    summary = "OK" if report.ok else "FAILED"
    lines.append(f"Overall: {summary}")
    return "\n".join(lines)


def doctor_report_to_dict(report: DoctorReport) -> dict[str, object]:
    return {
        "ok": report.ok,
        "group": report.group.value if report.group is not None else None,
        "checks": [
            {
                "name": check.name,
                "status": check.status.value,
                "message": check.message,
            }
            for check in report.checks
        ],
    }
