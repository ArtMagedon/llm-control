import ipaddress
import socket
from pathlib import Path
from urllib.parse import urlparse


class UnsafeUrl(ValueError):
    pass


def validate_public_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise UnsafeUrl("Only absolute HTTP/HTTPS URLs are supported")
    if parsed.username or parsed.password:
        raise UnsafeUrl("URLs containing credentials are not allowed")
    host = parsed.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost"):
        raise UnsafeUrl("Localhost URLs are not allowed")
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))}
    except socket.gaierror as exc:
        raise UnsafeUrl("Unable to resolve remote host") from exc
    if not addresses:
        raise UnsafeUrl("Remote host did not resolve")
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if not ip.is_global:
            raise UnsafeUrl("Private, loopback and special-purpose network addresses are not allowed")
    return url


def ensure_allowed_path(path: str, roots: tuple[Path, ...]) -> Path:
    candidate = Path(path).expanduser().resolve(strict=True)
    for root in roots:
        try:
            candidate.relative_to(root.resolve())
            return candidate
        except ValueError:
            continue
    raise PermissionError("Path is outside the configured model import directories")
