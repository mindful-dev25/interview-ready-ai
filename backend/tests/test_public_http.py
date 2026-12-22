import asyncio
import ipaddress

import httpx
import pytest

from app.core.public_http import NonPublicAddressError, PublicOnlyTransport, is_public

PUBLIC_IP = "93.184.215.14"
OTHER_PUBLIC_IP = "1.1.1.1"


def fetch(url: str, dns: dict[str, list[str]], handler) -> httpx.Response:
    """GET the URL through the transport, with a fake DNS table and fake servers."""

    async def resolver(host: str, port: int):
        if host not in dns:
            raise OSError("unknown host")
        return [ipaddress.ip_address(address) for address in dns[host]]

    async def run() -> httpx.Response:
        transport = PublicOnlyTransport(inner=httpx.MockTransport(handler), resolver=resolver)
        async with httpx.AsyncClient(transport=transport, follow_redirects=True) as client:
            return await client.get(url)

    return asyncio.run(run())


def must_not_connect(request: httpx.Request) -> httpx.Response:
    raise AssertionError(f"connected to {request.url}")


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "0.0.0.0",
        "10.0.0.5",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",  # cloud metadata
        "100.64.0.1",  # shared address space
        "224.0.0.1",  # multicast
        "::1",
        "fe80::1",
        "fd00::1",
        "::ffff:127.0.0.1",  # IPv4 inside IPv6, in three notations
        "2002:7f00:1::",
        "64:ff9b::a9fe:a9fe",
    ],
)
def test_internal_addresses_are_not_public(address):
    assert not is_public(ipaddress.ip_address(address))


@pytest.mark.parametrize("address", [PUBLIC_IP, "2606:4700:4700::1111", "64:ff9b::101:101"])
def test_internet_addresses_are_public(address):
    assert is_public(ipaddress.ip_address(address))


def test_connects_to_the_checked_address_but_keeps_the_site_name():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == PUBLIC_IP
        assert request.headers["Host"] == "jobs.example.com"
        assert request.extensions["sni_hostname"] == "jobs.example.com"
        return httpx.Response(200, text="job page")

    response = fetch("https://jobs.example.com/1", {"jobs.example.com": [PUBLIC_IP]}, handler)

    assert response.text == "job page"
    assert str(response.url) == "https://jobs.example.com/1"


@pytest.mark.parametrize("addresses", [["10.0.0.5"], [PUBLIC_IP, "10.0.0.5"], []])
def test_refuses_a_host_that_resolves_to_an_internal_address(addresses):
    with pytest.raises(NonPublicAddressError):
        fetch("https://jobs.example.com/1", {"jobs.example.com": addresses}, must_not_connect)


def test_refuses_a_redirect_to_an_internal_address():
    visited = []

    def handler(request: httpx.Request) -> httpx.Response:
        visited.append(request.url.host)
        return httpx.Response(302, headers={"Location": "http://metadata.internal/latest"})

    dns = {"jobs.example.com": [PUBLIC_IP], "metadata.internal": ["169.254.169.254"]}
    with pytest.raises(NonPublicAddressError):
        fetch("https://jobs.example.com/1", dns, handler)

    assert visited == [PUBLIC_IP]


def test_tries_the_next_address_when_one_does_not_connect():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == PUBLIC_IP:
            raise httpx.ConnectError("refused")
        return httpx.Response(200, text=request.url.host)

    response = fetch("https://jobs.example.com/", {"jobs.example.com": [PUBLIC_IP, OTHER_PUBLIC_IP]}, handler)

    assert response.text == OTHER_PUBLIC_IP


def test_an_unknown_host_is_a_connection_error():
    with pytest.raises(httpx.ConnectError, match="could not find the site"):
        fetch("https://nowhere.example.com/", {}, must_not_connect)
