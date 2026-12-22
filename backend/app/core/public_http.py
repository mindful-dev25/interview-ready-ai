"""HTTP transport for URLs supplied by users: it only connects to public internet addresses.

Without this, a guest could enter a URL such as http://127.0.0.1:8000 or a cloud metadata address
and have the server read internal pages for them (server-side request forgery).
"""

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable

import httpx

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
Resolver = Callable[[str, int], Awaitable[list[IPAddress]]]

# IPv6 addresses in this range stand for an IPv4 address held in their last 32 bits.
_NAT64_NETWORK = ipaddress.IPv6Network("64:ff9b::/96")


class NonPublicAddressError(httpx.RequestError):
    """Raised when a URL leads to an address that is not on the public internet."""


def is_public(address: IPAddress) -> bool:
    if isinstance(address, ipaddress.IPv6Address):
        embedded = address.ipv4_mapped or address.sixtofour
        if embedded is None and address in _NAT64_NETWORK:
            embedded = ipaddress.IPv4Address(int(address) & 0xFFFFFFFF)
        if embedded is not None:
            return is_public(embedded)
    # is_global is False for private, loopback, link-local, shared and reserved ranges.
    return address.is_global and not address.is_multicast


async def resolve(host: str, port: int) -> list[IPAddress]:
    """The host's addresses without duplicates, IPv4 first because not every server has working IPv6."""
    results = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    addresses = dict.fromkeys(ipaddress.ip_address(sockaddr[0]) for *_, sockaddr in results)
    return sorted(addresses, key=lambda address: address.version)


class PublicOnlyTransport(httpx.AsyncBaseTransport):
    """Refuses requests to non-public addresses.

    httpx sends every redirect through the transport too, so each hop is checked. The request goes to
    the very address that was checked, so a host cannot pass the check and then resolve to another one.
    """

    def __init__(self, inner: httpx.AsyncBaseTransport | None = None, resolver: Resolver = resolve) -> None:
        # Connections are not reused: the pool would tell them apart by IP address only, and two
        # sites on one address must not share a TLS connection.
        self._inner = inner or httpx.AsyncHTTPTransport(limits=httpx.Limits(max_keepalive_connections=0))
        self._resolver = resolver

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        host = request.url.raw_host.decode("ascii")
        port = request.url.port or (443 if request.url.scheme == "https" else 80)
        try:
            addresses = await self._resolver(host, port)
        except (OSError, UnicodeError) as exc:
            raise httpx.ConnectError(f"could not find the site {host}", request=request) from exc

        if not addresses or not all(is_public(address) for address in addresses):
            raise NonPublicAddressError(f"{host} is not a public address", request=request)

        for address in addresses[:-1]:
            try:
                return await self._send_to(address, host, request)
            except (httpx.ConnectError, httpx.ConnectTimeout):
                continue  # Try the host's next address.
        return await self._send_to(addresses[-1], host, request)

    async def _send_to(self, address: IPAddress, host: str, request: httpx.Request) -> httpx.Response:
        # The Host header already names the site; sni_hostname makes TLS check its certificate for that name.
        pinned = httpx.Request(
            request.method,
            request.url.copy_with(host=str(address)),
            headers=request.headers,
            stream=request.stream,
            extensions={**request.extensions, "sni_hostname": host},
        )
        return await self._inner.handle_async_request(pinned)

    async def aclose(self) -> None:
        await self._inner.aclose()
