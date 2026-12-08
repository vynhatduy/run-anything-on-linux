from ipaddress import IPv4Address, IPv4Network, IPv6Address, IPv6Network
from typing import Any

import pytest

from raol.core.generators import generate_nftables_ruleset, generate_nftables_teardown
from raol.domain import DomainValidationError, FirewallPolicy


def make_policy(**overrides: Any) -> FirewallPolicy:
    defaults: dict[str, Any] = {
        "isolated_network_name": "raol-net0",
        "inbound_port": 3389,
        "outbound_port": 443,
        "allowed_outbound_ip": IPv4Address("192.0.2.10"),
        "protocol": "tcp",
    }
    defaults.update(overrides)
    return FirewallPolicy(**defaults)


def test_nftables_ruleset_uses_isolated_table_and_accept_hook_policy() -> None:
    ruleset = generate_nftables_ruleset(make_policy())

    assert "table inet raol_raol-net0 {" in ruleset
    assert "type filter hook input priority 0; policy accept;" in ruleset
    assert "type filter hook output priority 0; policy accept;" in ruleset
    assert "type filter hook forward priority 0; policy accept;" in ruleset
    assert "policy drop;" not in ruleset


def test_nftables_ruleset_enforces_established_ports_and_interface_drops() -> None:
    ruleset = generate_nftables_ruleset(make_policy(protocol="udp"))

    assert 'iifname "raol-net0" ct state established,related accept' in ruleset
    assert 'oifname "raol-net0" ct state established,related accept' in ruleset
    assert 'oifname "raol-net0" udp dport 3389 ct state new accept' in ruleset
    assert 'iifname "raol-net0" ip daddr 192.0.2.10 udp dport 443 ct state new accept' in ruleset
    assert 'iifname "raol-net0" drop' in ruleset
    assert 'oifname "raol-net0" drop' in ruleset


@pytest.mark.parametrize(
    ("allowed_ip", "expected_fragment"),
    [
        (IPv4Address("198.51.100.5"), "ip daddr 198.51.100.5 tcp dport 443 ct state new accept"),
        (
            IPv4Network("198.51.100.0/24"),
            "ip daddr 198.51.100.0/24 tcp dport 443 ct state new accept",
        ),
        (IPv6Address("2001:db8::5"), "ip6 daddr 2001:db8::5 tcp dport 443 ct state new accept"),
        (
            IPv6Network("2001:db8::/32"),
            "ip6 daddr 2001:db8::/32 tcp dport 443 ct state new accept",
        ),
        (None, 'iifname "raol-net0" tcp dport 443 ct state new accept'),
    ],
)
def test_nftables_ruleset_handles_all_allowed_outbound_ip_variants(
    allowed_ip: IPv4Address | IPv4Network | IPv6Address | IPv6Network | None,
    expected_fragment: str,
) -> None:
    ruleset = generate_nftables_ruleset(make_policy(allowed_outbound_ip=allowed_ip))

    assert expected_fragment in ruleset
    if allowed_ip is None:
        assert "ip daddr" not in ruleset
        assert "ip6 daddr" not in ruleset


def test_nftables_teardown_returns_delete_table_command() -> None:
    assert generate_nftables_teardown("raol-net0") == "delete table inet raol_raol-net0"


@pytest.mark.parametrize(
    "invalid_name",
    [
        "",
        "a" * 16,
        "bad name",
        "bad;cmd",
        "bad/0",
        "bad0\n",
        "bad.0",
    ],
)
def test_nftables_teardown_rejects_invalid_network_name(invalid_name: str) -> None:
    with pytest.raises(DomainValidationError):
        generate_nftables_teardown(invalid_name)
