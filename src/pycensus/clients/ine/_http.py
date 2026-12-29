"""Browser-like HTTP helper shared by the Spain loaders that hit ministry sites (some answer 403 to curl's default User-Agent)."""
from __future__ import annotations
from typing import Any

from pathlib import Path
from typing import Optional

import requests

BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-ES,es;q=0.9,en;q=0.5",
}


FNMT_INTERMEDIATE = "http://www.cert.fnmt.es/certs/ACCOMP.crt"


def ca_bundle(cache_dir: Optional[str] = None) -> str:
    """Path of a CA bundle that also trusts the FNMT intermediate certificate of ine.es (the server does not send it, so Python cannot verify its chain).

    The standard ``certifi`` bundle plus the intermediate certificate, downloaded once from the address in the server certificate (AIA) and cached.

    Args:
        cache_dir: Cache folder; ``None`` = the pycensus cache.

    Returns:
        Path of the PEM bundle.
    """
    import ssl

    import certifi

    from pycensus.cache import get_cache_dir

    out = Path(cache_dir or get_cache_dir("tmp")) / "ca" / "certifi_plus_fnmt.pem"
    if not out.is_file():
        out.parent.mkdir(parents=True, exist_ok=True)
        der = requests.get(FNMT_INTERMEDIATE, timeout=60).content
        pem = ssl.DER_cert_to_PEM_cert(der) if not der.startswith(b"-----BEGIN") else der.decode()
        out.write_text(Path(certifi.where()).read_text(encoding="utf-8") + "\n" + pem)
    return str(out)


def get(url: str, **kwargs: Any) -> requests.Response:
    """``requests.get`` that retries with :func:`ca_bundle` when the certificate chain of the server cannot be verified (ine.es).

    Args:
        url: URL.
        **kwargs: Passed to ``requests.get``.

    Returns:
        The response.
    """
    try:
        return requests.get(url, **kwargs)
    except requests.exceptions.SSLError:
        if kwargs.get("verify") is False:
            raise
        return requests.get(url, **{**kwargs, "verify": ca_bundle()})


def post(url: str, **kwargs: Any) -> requests.Response:
    """``requests.post`` with the same certificate fallback as :func:`get`."""
    try:
        return requests.post(url, **kwargs)
    except requests.exceptions.SSLError:
        if kwargs.get("verify") is False:
            raise
        return requests.post(url, **{**kwargs, "verify": ca_bundle()})


def download(url: str, dest: Path, timeout: int = 600, force: bool = False) -> Path:
    """Stream ``url`` to ``dest`` (skipped if it exists) with browser headers; raises ``requests.HTTPError`` on 4xx/5xx.

    Args:
        url: File URL.
        dest: Local file.
        timeout: Timeout in seconds.
        force: Download again.

    Returns:
        The local file.
    """
    dest = Path(dest)
    if dest.exists() and not force:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with get(url, headers=BROWSER_HEADERS, stream=True, timeout=timeout) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    tmp.replace(dest)
    return dest
