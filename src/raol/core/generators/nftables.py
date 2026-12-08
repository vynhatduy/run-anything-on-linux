import re
from ipaddress import IPv4Address, IPv4Network, IPv6Address, IPv6Network

from raol.domain import DomainValidationError, FirewallPolicy

_NETWORK_NAME_PATTERN = re.compile(r"[a-zA-Z0-9_-]{1,15}")


def _format_outbound_daddr(
    allowed_outbound_ip: IPv4Address | IPv6Address | IPv4Network | IPv6Network | None,
) -> str:
    if allowed_outbound_ip is None:
        return ""
    if isinstance(allowed_outbound_ip, (IPv4Address, IPv4Network)):
        return f"ip daddr {allowed_outbound_ip} "
    return f"ip6 daddr {allowed_outbound_ip} "


def generate_nftables_ruleset(policy: FirewallPolicy) -> str:
    net = policy.isolated_network_name
    proto = policy.protocol
    daddr_clause = _format_outbound_daddr(policy.allowed_outbound_ip)

    lines = [
        f"table inet raol_{net} {{",
        "    chain input {",
        "        type filter hook input priority 0; policy accept;",
        f'        iifname "{net}" ct state established,related accept',
        f'        iifname "{net}" drop',
        "    }",
        "    chain output {",
        "        type filter hook output priority 0; policy accept;",
        f'        oifname "{net}" ct state established,related accept',
        f'        oifname "{net}" {proto} dport {policy.inbound_port} ct state new accept',
        f'        oifname "{net}" drop',
        "    }",
        "    chain forward {",
        "        type filter hook forward priority 0; policy accept;",
        f'        iifname "{net}" ct state established,related accept',
        f'        oifname "{net}" ct state established,related accept',
        f'        oifname "{net}" {proto} dport {policy.inbound_port} ct state new accept',
        (
            f'        iifname "{net}" {daddr_clause}{proto} dport '
            f"{policy.outbound_port} ct state new accept"
        ),
        f'        iifname "{net}" drop',
        f'        oifname "{net}" drop',
        "    }",
        "}",
    ]
    return "\n".join(lines) + "\n"


def generate_nftables_teardown(network_name: str) -> str:
    if not isinstance(network_name, str) or _NETWORK_NAME_PATTERN.fullmatch(network_name) is None:
        raise DomainValidationError("isolated_network_name does not match required pattern")
    return f"delete table inet raol_{network_name}"
