"""Resolve operator-configured outbound hosts and reject non-public addresses."""

import ipaddress
import os
import socket
from urllib.parse import urlsplit

PRIVATE_HOSTS_ENV = "AIGOVKIT_OUTBOUND_PRIVATE_HOSTS"


def allowed_private_hosts() -> set[str]:
    return {
        host.strip().lower().rstrip(".")
        for host in os.getenv(PRIVATE_HOSTS_ENV, "").split(",")
        if host.strip()
    }


def ensure_public_destination(url: str) -> None:
    """Reject destinations that resolve to loopback, link-local or private space.

    Operators can explicitly opt a host back in with
    ``AIGOVKIT_OUTBOUND_PRIVATE_HOSTS`` for internal collectors. An unresolvable
    host is left to the HTTP client, which fails closed without connecting.
    """
    try:
        host = urlsplit(url).hostname
    except ValueError:
        raise ValueError("Outbound destination is invalid.") from None
    if not host:
        raise ValueError("Outbound destination requires a hostname.")
    if host.lower().rstrip(".") in allowed_private_hosts():
        return
    try:
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return
    for *_, sockaddr in addresses:
        address = ipaddress.ip_address(str(sockaddr[0]).split("%", 1)[0])
        if not address.is_global:
            raise ValueError("Use a public outbound destination.")
