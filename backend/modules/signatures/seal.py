"""
Digital seal for signed copies.

The signed PDF already carries the SHA-256 of the original file. This module adds
a cryptographic seal on the whole finished PDF, so a PDF reader (Adobe Acrobat,
Foxit, ...) can show whether anything in the file changed after ContractIQ made it:

  * A PAdES signature with ContractIQ's own sealing key. The key is derived from
    SECRET_KEY, so it stays the same across restarts and deploys without storing
    another secret. The certificate is self-issued, so readers show the signer as
    "not trusted" until someone adds it, but they still verify that the document
    has not been modified since it was sealed.
  * An RFC 3161 timestamp from a free public timestamp authority (DigiCert's by
    default), which proves the sealed PDF existed at that moment. If the timestamp
    service doesn't answer, the PDF is sealed without it.

Sealing never blocks a download: if it fails, the caller gets None and serves the
unsealed PDF.
"""
import hashlib
import hmac
import io
import logging
from datetime import datetime, timezone
from functools import lru_cache
from typing import Optional

from core.config import settings

log = logging.getLogger(__name__)

SEAL_REASON = "Sealed by ContractIQ: any change to this file after sealing breaks this signature"
SEAL_FIELD = "ContractIQSeal"


@lru_cache(maxsize=1)
def _seal_identity():
    """(asn1 certificate, asn1 private key) for the sealing key, derived from SECRET_KEY."""
    from asn1crypto import keys as asn1_keys
    from asn1crypto import x509 as asn1_x509
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    # A P-256 private key derived deterministically from the app secret.
    order = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
    seed = hmac.new(settings.SECRET_KEY.encode(), b"contractiq-pdf-seal-v1", hashlib.sha256).digest()
    scalar = int.from_bytes(seed, "big") % (order - 1) + 1
    key = ec.derive_private_key(scalar, ec.SECP256R1())

    name = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, "ContractIQ Document Seal"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Kavorin Tech"),
        x509.NameAttribute(NameOID.COUNTRY_NAME, "IN"),
    ])
    pub = key.public_key()
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(pub)
        # Fixed serial and validity, so the certificate is the same on every start.
        .serial_number(int.from_bytes(hashlib.sha256(pub.public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).digest()[:16], "big") >> 1)
        .not_valid_before(datetime(2026, 1, 1, tzinfo=timezone.utc))
        .not_valid_after(datetime(2046, 1, 1, tzinfo=timezone.utc))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(
            digital_signature=True, content_commitment=True, key_encipherment=False, data_encipherment=False,
            key_agreement=False, key_cert_sign=False, crl_sign=False, encipher_only=False, decipher_only=False,
        ), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.EMAIL_PROTECTION]), critical=False)
        .sign(key, hashes.SHA256())
    )
    asn1_cert = asn1_x509.Certificate.load(cert.public_bytes(serialization.Encoding.DER))
    asn1_key = asn1_keys.PrivateKeyInfo.load(key.private_bytes(
        serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return asn1_cert, asn1_key


def seal_fingerprint() -> str:
    """SHA-256 of the sealing certificate, for anyone who wants to check a seal by hand."""
    cert, _ = _seal_identity()
    return hashlib.sha256(cert.dump()).hexdigest()


async def _sign(pdf: bytes, timestamp_url: Optional[str]) -> bytes:
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.sign import fields, signers, timestamps
    from pyhanko_certvalidator.registry import SimpleCertificateStore

    cert, key = _seal_identity()
    signer = signers.SimpleSigner(
        signing_cert=cert, signing_key=key,
        cert_registry=SimpleCertificateStore.from_certs([cert]),
    )
    meta = signers.PdfSignatureMetadata(
        field_name=SEAL_FIELD,
        reason=SEAL_REASON,
        location="ContractIQ",
        name="ContractIQ Document Seal",
        md_algorithm="sha256",
        subfilter=fields.SigSeedSubFilter.PADES,
    )
    timestamper = timestamps.HTTPTimeStamper(timestamp_url, timeout=8) if timestamp_url else None
    writer = IncrementalPdfFileWriter(io.BytesIO(pdf))
    out = await signers.async_sign_pdf(writer, meta, signer=signer, timestamper=timestamper)
    return out.getvalue()


async def seal_pdf(pdf: bytes) -> Optional[bytes]:
    """The PDF with a digital seal (and a timestamp when the service answers), or None."""
    if not settings.PDF_SEAL_ENABLED:
        return None
    url = (settings.PDF_TIMESTAMP_URL or "").strip() or None
    try:
        return await _sign(pdf, url)
    except Exception as e:
        if url:
            log.warning("pdf_seal_timestamp_failed", extra={"error": str(e)})
            try:
                return await _sign(pdf, None)
            except Exception as e2:  # pragma: no cover - unexpected
                log.error("pdf_seal_failed", extra={"error": str(e2)})
                return None
        log.error("pdf_seal_failed", extra={"error": str(e)})
        return None
