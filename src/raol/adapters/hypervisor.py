import re

from raol.adapters.command import CommandRunnerProtocol
from raol.adapters.errors import AdapterExecutionError
from raol.core.generators import generate_domain_xml, generate_isolated_network_xml
from raol.domain import AppProfile, DomainValidationError

_APP_NAME_PATTERN = re.compile(r"[a-z0-9_-]{1,64}")


class LibvirtHypervisorAdapter:
    def __init__(
        self,
        runner: CommandRunnerProtocol,
        virsh_bin: str = "virsh",
    ) -> None:
        self._runner = runner
        self._virsh_bin = virsh_bin

    def start(self, profile: AppProfile) -> int:
        network_xml = generate_isolated_network_xml(profile.firewall)
        net_result = self._runner.run(
            [self._virsh_bin, "net-create", "/dev/stdin"],
            input_data=network_xml.encode("utf-8"),
        )
        if net_result.returncode != 0:
            raise AdapterExecutionError(
                f"virsh net-create failed for '{profile.firewall.isolated_network_name}' "
                f"with exit code {net_result.returncode}"
            )

        domain_xml = generate_domain_xml(profile, profile.storage.image_path)
        dom_result = self._runner.run(
            [self._virsh_bin, "create", "/dev/stdin"],
            input_data=domain_xml.encode("utf-8"),
        )
        if dom_result.returncode != 0:
            raise AdapterExecutionError(
                f"virsh create failed for '{profile.name}' with exit code {dom_result.returncode}"
            )
        return 0

    def stop(self, profile_name: str) -> None:
        if not isinstance(profile_name, str) or _APP_NAME_PATTERN.fullmatch(profile_name) is None:
            raise DomainValidationError("profile_name does not match required pattern")
        result = self._runner.run([self._virsh_bin, "destroy", profile_name])
        if result.returncode != 0:
            raise AdapterExecutionError(
                f"virsh destroy failed for '{profile_name}' with exit code {result.returncode}"
            )
