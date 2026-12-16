"""Local trusted-store parity and no external network calls."""

import ssl
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import certifi
import httpx
import pytest

from citeweave.provider_tls import provider_verification


@pytest.fixture
def enabled(monkeypatch):
    for key in ("SSL_CERT_FILE", "SSL_CERT_DIR", "SSLKEYLOGFILE"):
        monkeypatch.delenv(key, raising=False)
    return SimpleNamespace(provider_pem_in_memory=True)


def test_verification_store_is_identical(enabled):
    prior = httpx.create_ssl_context()
    new = provider_verification(enabled)
    assert prior.get_ca_certs(binary_form=True) == new.get_ca_certs(binary_form=True)
    assert prior.cert_store_stats() == new.cert_store_stats()
    for k in (
        "check_hostname",
        "verify_mode",
        "verify_flags",
        "minimum_version",
        "maximum_version",
        "options",
    ):
        assert getattr(prior, k) == getattr(new, k)
    assert new is not provider_verification(enabled)
    assert provider_verification(SimpleNamespace()) is True


@pytest.mark.parametrize("key", ["SSL_CERT_FILE", "SSL_CERT_DIR"])
def test_do_not_override_configured_store(monkeypatch, enabled, key):
    monkeypatch.setenv(key, "custom")
    assert provider_verification(enabled) is True


@pytest.mark.parametrize(
    "bad",
    [b"", b"-----BEGIN CERTIFICATE-----", b"-----BEGIN CERTIFICATE-----\nbad\n-----END CERTIFICATE-----"],
)
def test_unusable_bundle_cannot_silently_fallback(tmp_path, monkeypatch, enabled, bad):
    path = tmp_path / "bad.pem"
    path.write_bytes(bad)
    monkeypatch.setattr(certifi, "where", lambda: str(path))
    with pytest.raises((ValueError, ssl.SSLError)):
        provider_verification(enabled)


def test_unknown_local_certificate_is_rejected(tmp_path, enabled):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(minutes=5))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
        .sign(key, hashes.SHA256())
    )
    chain = tmp_path / "loop.pem"
    pem = serialization.Encoding.PEM
    chain.write_bytes(
        key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        + cert.public_bytes(pem)
    )
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(chain)
    # Memory BIO, no listening port or external peer.
    incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
    sin, sout = ssl.MemoryBIO(), ssl.MemoryBIO()
    client = provider_verification(enabled).wrap_bio(incoming, outgoing, server_hostname="localhost")
    peer = server.wrap_bio(sin, sout, server_side=True)
    with pytest.raises(ssl.SSLWantReadError):
        client.do_handshake()
    sin.write(outgoing.read())
    with pytest.raises(ssl.SSLWantReadError):
        peer.do_handshake()
    incoming.write(sout.read())
    with pytest.raises(ssl.SSLCertVerificationError):
        client.do_handshake()
