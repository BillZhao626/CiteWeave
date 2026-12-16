"""Load the same HTTPX default certificate bundle without repeated file I/O in OpenSSL."""

import os
import ssl
from pathlib import Path

import certifi


def provider_verification(config) -> ssl.SSLContext | bool:
    """Preserve HTTPX's default handling for explicit overrides. Never cache trust."""
    if (
        not getattr(config, "provider_pem_in_memory", False)
        or os.getenv("SSL_CERT_FILE")
        or os.getenv("SSL_CERT_DIR")
    ):
        return True
    # The standard certifi bundle consists exclusively of PEM certificates
    # and ASCII annotations. Reject a missing/partial bundle before transport.
    pem = Path(certifi.where()).read_bytes().decode("ascii")
    count = pem.count("-----BEGIN CERTIFICATE-----")
    if not count or pem.count("-----END CERTIFICATE-----") != count:
        raise ValueError("provider_certificate_bundle_incomplete")
    context = ssl.create_default_context(cadata=pem)
    if (
        not context.check_hostname
        or context.verify_mode != ssl.CERT_REQUIRED
        or context.cert_store_stats()["x509_ca"] != count
    ):
        raise ValueError("provider_certificate_store_mismatch")
    return context
