from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import requests
from requests import PreparedRequest, Response
from requests.adapters import HTTPAdapter
from requests.exceptions import InvalidProxyURL
from urllib3 import HTTPConnectionPool

_REDIRECT_STATUSES = {301, 302, 303, 307, 308}
_MAX_REDIRECTS = 3


def resolve_public_addresses(hostname: str, port: int = 443) -> list[str]:
    try:
        address = ipaddress.ip_address(hostname)
        addresses = [str(address)]
    except ValueError:
        try:
            results = socket.getaddrinfo(
                hostname,
                port,
                type=socket.SOCK_STREAM,
            )
        except OSError as exc:
            raise ValueError("Remote asset hostname could not be resolved") from exc
        addresses = sorted(
            {result[4][0] for result in results},
            key=lambda value: ipaddress.ip_address(value).version != 4,
        )

    if not addresses:
        raise ValueError("Remote asset hostname resolved to no addresses")
    if any(not ipaddress.ip_address(address).is_global for address in addresses):
        raise ValueError("Remote asset host resolves to a non-public IP address")
    return addresses


def _validated_https_url(url: str) -> tuple[str, int]:
    try:
        parsed = urlsplit(url)
        port = 443 if parsed.port is None else parsed.port
    except ValueError as exc:
        raise ValueError("Remote asset URL is malformed") from exc
    if (
        parsed.scheme.lower() != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
        or port != 443
    ):
        raise ValueError("Remote asset URL must be an HTTPS URL on the public web port")
    return parsed.hostname, port


def validate_remote_asset_url(url: str) -> None:
    hostname, port = _validated_https_url(url)
    resolve_public_addresses(hostname, port)


class PinnedHTTPSAdapter(HTTPAdapter):
    def get_connection_with_tls_context(
        self,
        request: PreparedRequest,
        verify,
        proxies=None,
        cert=None,
    ) -> HTTPConnectionPool:
        if proxies and any(proxies.values()):
            raise InvalidProxyURL("Proxies are not allowed for remote asset downloads")
        host_params, pool_kwargs = self.build_connection_pool_key_attributes(
            request,
            verify,
            cert,
        )
        hostname, port = _validated_https_url(request.url)
        address = resolve_public_addresses(hostname, port)[0]
        host_params["host"] = address
        pool_kwargs["server_hostname"] = hostname
        pool_kwargs["assert_hostname"] = hostname
        return self.poolmanager.connection_from_host(
            **host_params,
            pool_kwargs=pool_kwargs,
        )

    def send(self, request: PreparedRequest, **kwargs):
        hostname, port = _validated_https_url(request.url)
        host_header = f"[{hostname}]" if ":" in hostname else hostname
        if port != 443:
            host_header = f"{host_header}:{port}"
        request.headers["Host"] = host_header
        return super().send(request, **kwargs)


def get_remote_response(session, url: str, **request_kwargs):
    current_url = url
    for redirect_number in range(_MAX_REDIRECTS + 1):
        validate_remote_asset_url(current_url)
        response = session.get(
            current_url,
            allow_redirects=False,
            **request_kwargs,
        )
        status = getattr(response, "status_code", 200)
        if status not in _REDIRECT_STATUSES:
            return response
        location = response.headers.get("Location")
        response.close()
        if not location:
            raise ValueError("Remote asset redirect did not include a Location header")
        if redirect_number == _MAX_REDIRECTS:
            raise ValueError("Remote asset exceeded the redirect limit")
        current_url = urljoin(current_url, location)
    raise ValueError("Remote asset exceeded the redirect limit")

def raise_for_no_redirect(response: Response) -> None:
    if 300 <= response.status_code < 400:
        response.close()
        raise requests.RequestException("External service redirects are not followed")
    response.raise_for_status()
