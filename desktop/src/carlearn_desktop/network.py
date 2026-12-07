"""Detect this PC's private LAN IPv4 addresses for one-click phone pairing."""

import re
import socket
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import psutil

from carlearn_desktop.pairing import validate_host

VIRTUAL = re.compile(
    r"vethernet|hyper-v|wsl|docker|virtualbox|vmware|vpn|\btap\b|\btun\b|wireguard|tailscale|zerotier"
    r"|loopback|pseudo|bluetooth|npcap|anyconnect|fortinet|cisco|virtual",
    re.IGNORECASE,
)
WIRELESS = re.compile(r"wlan|wi-?fi|wireless", re.IGNORECASE)
WIRED = re.compile(r"ethernet|\blan\b", re.IGNORECASE)
KIND_RANK = {"wlan": 0, "ethernet": 1, "other": 2, "virtual": 3}
KIND_LABEL = {"wlan": "WLAN", "ethernet": "Ethernet", "other": "Netzwerk", "virtual": "virtuell"}


def default_route_address() -> str | None:
    """Source address of the default route; a UDP connect selects a route without sending packets."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))  # TEST-NET-1, never contacted
            return str(probe.getsockname()[0])
    except OSError:
        return None


def adapter_kind(name: str) -> str:
    if VIRTUAL.search(name):
        return "virtual"
    if WIRELESS.search(name):
        return "wlan"
    if WIRED.search(name):
        return "ethernet"
    return "other"


def candidate_hosts(
    addresses: Mapping[str, Sequence[Any]] | None = None,
    stats: Mapping[str, Any] | None = None,
    route: Callable[[], str | None] = default_route_address,
) -> list[dict[str, Any]]:
    """Private, active IPv4 addresses; gateway-backed WLAN/Ethernet first, virtual adapters last."""
    addresses = psutil.net_if_addrs() if addresses is None else addresses
    stats = psutil.net_if_stats() if stats is None else stats
    gateway = route()
    found: dict[str, dict[str, Any]] = {}
    for adapter, entries in addresses.items():
        state = stats.get(adapter)
        if state is None or not state.isup:
            continue
        for entry in entries:
            if entry.family != socket.AF_INET or entry.address in found:
                continue
            try:
                address = validate_host(entry.address)
            except ValueError:
                continue
            kind = adapter_kind(adapter)
            found[address] = {
                "address": address,
                "adapter": adapter,
                "kind": kind,
                "gateway": address == gateway,
                "label": f"{address} · {KIND_LABEL[kind]} ({adapter})",
            }
    return sorted(
        found.values(),
        key=lambda host: (host["kind"] == "virtual", not host["gateway"], KIND_RANK[host["kind"]], host["address"]),
    )
