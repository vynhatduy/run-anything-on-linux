import re

from raol.adapters.command import CommandRunnerProtocol
from raol.adapters.errors import AdapterExecutionError
from raol.core.generators import generate_nftables_ruleset, generate_nftables_teardown
from raol.domain import DomainValidationError, FirewallPolicy

_NETWORK_NAME_PATTERN = re.compile(r"[a-zA-Z0-9_-]{1,15}")


class NftablesFirewallAdapter:
    def __init__(
        self,
        runner: CommandRunnerProtocol,
        nft_bin: str = "nft",
    ) -> None:
        self._runner = runner
        self._nft_bin = nft_bin

    def apply(self, policy: FirewallPolicy) -> None:
        ruleset = generate_nftables_ruleset(policy)
        result = self._runner.run(
            [self._nft_bin, "-f", "-"],
            input_data=ruleset.encode("utf-8"),
        )
        if result.returncode != 0:
            raise AdapterExecutionError(
                f"nft apply failed for '{policy.isolated_network_name}' "
                f"with exit code {result.returncode}"
            )

    def remove(self, isolated_network_name: str) -> None:
        if (
            not isinstance(isolated_network_name, str)
            or _NETWORK_NAME_PATTERN.fullmatch(isolated_network_name) is None
        ):
            raise DomainValidationError("isolated_network_name does not match required pattern")
        teardown = generate_nftables_teardown(isolated_network_name)
        result = self._runner.run(
            [self._nft_bin, "-f", "-"],
            input_data=teardown.encode("utf-8"),
        )
        if result.returncode != 0:
            raise AdapterExecutionError(
                f"nft remove failed for '{isolated_network_name}' "
                f"with exit code {result.returncode}"
            )
