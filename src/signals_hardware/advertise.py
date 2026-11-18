"""Advertise host for this hardware node.

Loopback is never published. A name that resolves only to loopback is not
published either: on the lab, ``tinybox.dev.vista.zndx.org`` is ``127.0.0.1``
in ``/etc/hosts``, and a remote peer cannot dial that.

A server on the local network publishes a LAN address. Cloudflare WARP
remote access reaches that address when the tunnel routes the LAN. A node
with no LAN address publishes its WARP CGNAT address (``100.96.0.0/12``)
so other WARP clients in the organization can dial it.
"""

from __future__ import annotations

import ipaddress
import os
import socket
import struct
from collections.abc import Callable, Sequence

from signals_engine.advertise import is_loopback_host, resolved_advertise_host

_ENV_KEYS = (
    "SIGNALS_ADVERTISE_HOST",
    "SIGNALS_LATTICE_HOST",
    "SIGNALS_KRB_HOST",
)
# Overlay and bridge interfaces are not how a peer dials this machine.
_SKIP_EXACT = frozenset({"lo"})
_SKIP_PREFIXES = (
    "flannel",
    "docker",
    "cni",
    "veth",
    "br-",
    "virbr",
    "kube",
    "cali",
    "tunl",
    "tailscale",
)
_WARP_NET = ipaddress.ip_network("100.96.0.0/12")
_SIOCGIFADDR = 0x8915

Resolve = Callable[[str], list[str]]


def _env_host(key: str) -> str:
    raw = (os.environ.get(key) or "").strip()
    if not raw:
        return ""
    return raw.split("/")[-1].split(":")[0].strip("[]")


def _default_resolve(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None)
    return [str(info[4][0]) for info in infos]


def _lookup(host: str, resolve: Resolve) -> list[str] | None:
    """Addresses for ``host``. ``None`` means the name did not resolve."""
    try:
        return resolve(host)
    except OSError:
        return None


def resolves_only_to_loopback(host: str, resolve: Resolve | None = None) -> bool:
    """True when ``host`` resolves and every address is loopback."""
    if is_loopback_host(host):
        return True
    addresses = _lookup(host, resolve or _default_resolve)
    if not addresses:
        return False
    return all(is_loopback_host(address) for address in addresses)


def _explicit_host(host: str, resolve: Resolve) -> str:
    """Operator host. An unresolvable name is kept. Loopback is not."""
    if not host or is_loopback_host(host):
        return ""
    addresses = _lookup(host, resolve)
    if addresses is None:
        return host
    if addresses and all(is_loopback_host(address) for address in addresses):
        return ""
    return host


def _resolved_host(host: str, resolve: Resolve) -> str:
    """Discovered host. It must resolve to something other than loopback."""
    if not host or is_loopback_host(host):
        return ""
    addresses = _lookup(host, resolve)
    if not addresses or all(is_loopback_host(address) for address in addresses):
        return ""
    return host


def _skip_iface(name: str) -> bool:
    lowered = name.lower()
    if lowered in _SKIP_EXACT:
        return True
    return any(lowered.startswith(prefix) for prefix in _SKIP_PREFIXES)


def _is_warp(name: str, ip: str) -> bool:
    if "warp" in name.lower():
        return True
    try:
        return ipaddress.ip_address(ip) in _WARP_NET
    except ValueError:
        return False


def _usable_lan(name: str, ip: str) -> bool:
    if is_loopback_host(ip) or ip.startswith("169.254."):
        return False
    if _is_warp(name, ip) or _skip_iface(name):
        return False
    return True


def discover_addresses() -> list[tuple[str, str]]:
    """IPv4 address of each interface that has one. Missing addresses are omitted."""
    import fcntl

    found: list[tuple[str, str]] = []
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        for _index, name in socket.if_nameindex():
            try:
                packed = fcntl.ioctl(
                    sock.fileno(),
                    _SIOCGIFADDR,
                    struct.pack("256s", name.encode()[:15]),
                )
            except OSError:
                continue
            found.append((name, socket.inet_ntoa(packed[20:24])))
    finally:
        sock.close()
    return found


def discover_route_source() -> str:
    """Source address the kernel would use for a general outbound IPv4 packet."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("192.0.2.1", 9))
        return str(sock.getsockname()[0])
    except OSError:
        return ""
    finally:
        sock.close()


def choose_advertise_host(
    addresses: Sequence[tuple[str, str]] | None = None,
    *,
    route_source: str | None = None,
    resolve: Resolve | None = None,
) -> str:
    """Host a remote peer can dial. Empty when nothing but loopback exists."""
    lookup = resolve or _default_resolve
    for key in _ENV_KEYS:
        chosen = _explicit_host(_env_host(key), lookup)
        if chosen:
            return chosen

    if addresses is None:
        addresses = discover_addresses()
    if route_source is None:
        route_source = discover_route_source()

    by_ip = {ip: name for name, ip in addresses}
    lan = [ip for name, ip in addresses if _usable_lan(name, ip)]
    warp = [ip for name, ip in addresses if _is_warp(name, ip) and not is_loopback_host(ip)]

    if route_source and route_source in by_ip and _usable_lan(by_ip[route_source], route_source):
        return route_source
    if lan:
        return lan[0]
    if route_source and route_source in warp:
        return route_source
    if warp:
        return warp[0]

    return _resolved_host(resolved_advertise_host(), lookup)
