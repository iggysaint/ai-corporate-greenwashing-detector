"""Security utilities for safe URL validation and external document downloads.

Provides robust defenses against:
- Server-Side Request Forgery (SSRF)
- Access to private, loopback, link-local, and cloud metadata IP addresses
- Unsafe URL schemes (file://, gopher://, ftp://)
- Dangerous ports
- Oversized downloads / denial-of-service
- Malicious file types (executables, archives)
- Unsafe redirects to restricted destinations
"""

import ipaddress
import logging
import socket
import time
from typing import List, Optional, Set, Tuple
from urllib.parse import urljoin, urlparse

import httpx

from app.utils.exceptions import (
    SecurityValidationError,
    SSRFSecurityError,
)

logger = logging.getLogger(__name__)

# Maximum document download size: 50 MB
MAX_DOCUMENT_DOWNLOAD_BYTES = 50 * 1024 * 1024

# Wall-clock budget for one download, so a deliberately slow server cannot hold a worker
MAX_DOWNLOAD_SECONDS = 120.0
MAX_REDIRECTS = 5
MAX_URL_LENGTH = 2048

# Host name suffixes that only ever name internal machines
INTERNAL_SUFFIXES = (".localhost", ".localdomain", ".internal", ".local", ".lan")

# Allowed schemes for external document retrieval
ALLOWED_SCHEMES: Set[str] = {"http", "https"}

# Standard allowed HTTP/HTTPS ports
ALLOWED_PORTS: Set[int] = {80, 443}

# Disallowed file extensions
BLOCKED_EXTENSIONS: Set[str] = {
    ".exe", ".dll", ".so", ".bin", ".bat", ".cmd", ".sh",
    ".zip", ".tar", ".gz", ".7z", ".rar", ".msi", ".jar",
}

# Allowed document content types (prefix or exact match)
ALLOWED_CONTENT_TYPE_PREFIXES = (
    "application/pdf",
    "text/html",
    "text/plain",
    "application/xhtml+xml",
    "application/octet-stream",  # occasionally sent for PDFs, validated via magic bytes
)


DOWNLOAD_HEADERS = {
    # A plain name, not a browser-style one: agricbank.com and clydestone.com drop "Mozilla/5.0 (compatible; ...)"
    "User-Agent": "Substantia/1.0 (document retrieval)",
    "Accept": "application/pdf,text/html,application/xhtml+xml,text/plain,*/*;q=0.8",
}


def is_ip_restricted(ip_str: str) -> Tuple[bool, str]:
    """Check if an IP address belongs to a private, loopback, or reserved range.

    Returns:
        Tuple of (is_restricted, reason).
    """
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True, f"Invalid IP address format: {ip_str}"

    if ip.is_loopback:
        return True, "Loopback address (localhost)"
    if ip.is_private:
        return True, "Private RFC 1918 / ULA network address"
    if ip.is_link_local:
        return True, "Link-local address (including cloud metadata service 169.254.x.x)"
    if ip.is_multicast:
        return True, "Multicast address"
    if ip.is_reserved:
        return True, "Reserved network address"
    if ip.is_unspecified:
        return True, "Unspecified address (0.0.0.0 / ::)"

    # Specific guard for IPv4-mapped IPv6 addresses (e.g. ::ffff:127.0.0.1)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        return is_ip_restricted(str(ip.ipv4_mapped))

    # Catch-all for anything not publicly routable (e.g. carrier-grade NAT, 100.64.0.0/10)
    if not ip.is_global:
        return True, "Address is not publicly routable"

    return False, ""


def validate_url_format(url: str) -> str:
    """Check scheme, credentials, port, host and extension without touching the network.

    Raises:
        SecurityValidationError: If the URL is malformed or not an acceptable document link.
        SSRFSecurityError: If the host is localhost or a literal non-public IP address.
    """
    if not url or not isinstance(url, str):
        raise SecurityValidationError("URL cannot be empty")

    clean_url = url.strip()
    if len(clean_url) > MAX_URL_LENGTH:
        raise SecurityValidationError("URL is too long")
    if any(ord(ch) < 0x21 or ord(ch) == 0x7F for ch in clean_url) or "\\" in clean_url:
        raise SecurityValidationError("URL contains characters that are not permitted")

    try:
        parsed = urlparse(clean_url)
        port = parsed.port
        hostname = parsed.hostname
    except ValueError as err:
        raise SecurityValidationError("Malformed URL") from err

    if not parsed.scheme or parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise SecurityValidationError(
            f"Unsupported URL scheme '{parsed.scheme}'. Only HTTP and HTTPS are permitted."
        )
    if not hostname:
        raise SecurityValidationError("URL must include a valid hostname")
    if parsed.username is not None or parsed.password is not None:
        raise SecurityValidationError("URLs containing credentials are not permitted")
    if port is not None and port not in ALLOWED_PORTS:
        raise SecurityValidationError(f"Port {port} is not permitted. Only standard web ports are allowed.")

    host = hostname.lower().rstrip(".")
    if host in {"localhost", "ip6-localhost", "ip6-loopback"} or host.endswith(INTERNAL_SUFFIXES):
        raise SSRFSecurityError("Access to internal addresses is prohibited.")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if is_ip_restricted(host)[0]:
            raise SSRFSecurityError("Access to internal addresses is prohibited.")

    path_lower = parsed.path.lower()
    for ext in BLOCKED_EXTENSIONS:
        if path_lower.endswith(ext):
            raise SecurityValidationError(
                f"File type with extension '{ext}' is not permitted. Only corporate document formats (PDF, HTML) are allowed."
            )
    return clean_url


def resolve_public_addresses(url: str) -> List[str]:
    """Resolve the URL's host and return its addresses, refusing if any of them is not public.

    The error text never includes the resolved address, so the API cannot be used to map private DNS.
    """
    parsed = urlparse(url)
    hostname = parsed.hostname or ""
    try:
        addr_info = socket.getaddrinfo(hostname, parsed.port or 443, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError) as err:
        raise SecurityValidationError(f"Cannot resolve hostname '{hostname}'") from err

    addresses = list(dict.fromkeys(item[4][0] for item in addr_info))
    if not addresses:
        raise SecurityValidationError(f"Cannot resolve hostname '{hostname}'")
    for address in addresses:
        restricted, reason = is_ip_restricted(address)
        if restricted:
            logger.warning("SSRF blocked: host '%s' resolved to %s (%s)", hostname, address, reason)
            raise SSRFSecurityError("Access to internal addresses is prohibited.")
    # Prefer IPv4: many container hosts have no outbound IPv6
    return sorted(addresses, key=lambda a: ":" in a)


def validate_external_url(url: str) -> str:
    """Validate that a URL is acceptable and that its host resolves only to public addresses."""
    clean_url = validate_url_format(url)
    resolve_public_addresses(clean_url)
    return clean_url


def _pinned_request(client: httpx.Client, url: str) -> httpx.Request:
    """Build a request that connects to the exact address that was just validated.

    Validating a name and then letting the HTTP library resolve it again leaves a gap (DNS rebinding) in
    which the name can be switched to an internal address. The TLS certificate is still checked against
    the original host name.
    """
    address = resolve_public_addresses(url)[0]
    original = httpx.URL(url)
    return client.build_request(
        "GET",
        original.copy_with(host=address),
        headers={**DOWNLOAD_HEADERS, "Host": original.netloc.decode("ascii")},
        extensions={"sni_hostname": original.raw_host.decode("ascii")},
    )


def safe_download_document(
    url: str,
    max_bytes: int = MAX_DOCUMENT_DOWNLOAD_BYTES,
    timeout_seconds: float = 45.0,
    transport: Optional[httpx.BaseTransport] = None,
) -> Tuple[bytes, str]:
    """Download a public corporate document with SSRF protection and strict limits.

    Always uses its own HTTP client: redirects are never followed automatically, and every hop is
    validated and pinned before connecting. `transport` exists for tests.

    Returns:
        Tuple of (content_bytes, content_type_header).

    Raises:
        SecurityValidationError: If the URL, size, type or redirect chain is not acceptable.
        SSRFSecurityError: If the URL or any redirect target is not a public address.
        httpx.HTTPError: If a network or HTTP status error occurs.
    """
    current_url = validate_url_format(url)
    deadline = time.monotonic() + MAX_DOWNLOAD_SECONDS
    too_large = f"Document exceeds the maximum allowed size of {max_bytes / (1024 * 1024):.0f} MB."

    with httpx.Client(
        timeout=httpx.Timeout(timeout_seconds, connect=10.0),
        follow_redirects=False,
        trust_env=False,  # a proxy would resolve names itself and defeat address pinning
        transport=transport,
    ) as client:
        for _ in range(MAX_REDIRECTS + 1):
            response = client.send(_pinned_request(client, current_url), stream=True)
            try:
                if response.has_redirect_location:
                    current_url = validate_url_format(urljoin(current_url, response.headers["location"]))
                    continue

                response.raise_for_status()

                content_type = response.headers.get("content-type", "").lower()
                if content_type and not content_type.startswith(ALLOWED_CONTENT_TYPE_PREFIXES):
                    raise SecurityValidationError(
                        "The link does not point to a PDF or HTML document. That content type is not permitted."
                    )

                declared = response.headers.get("content-length", "")
                if declared.isdigit() and int(declared) > max_bytes:
                    raise SecurityValidationError(too_large)

                content = bytearray()
                for chunk in response.iter_bytes(chunk_size=65536):
                    content.extend(chunk)
                    if len(content) > max_bytes:
                        raise SecurityValidationError(too_large)
                    if time.monotonic() > deadline:
                        raise httpx.ReadTimeout("Download exceeded the time limit")
                return bytes(content), content_type
            finally:
                response.close()

    raise SecurityValidationError("Too many redirects during document retrieval")
