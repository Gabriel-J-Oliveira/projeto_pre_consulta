"""Typed WhatsApp identities and short-lived encrypted event quarantine."""
import base64
import hashlib
import hmac
import json
import re
from dataclasses import dataclass

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings

from .phone_numbers import PhoneNumberError, normalize_phone


@dataclass(frozen=True)
class ProviderIdentity:
    kind: str
    value: str
    field: str
    phone: str | None


def parse_provider_identity(value, field):
    """Parse a Baileys identity without converting an ambiguous PN into a phone.

    A PN that omits the Brazilian ninth digit stays a PN identity with no
    canonical phone. It is never repaired by adding or removing digits.
    """
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"([0-9]{1,32})(?::[0-9]+)?@(s\.whatsapp\.net|(?:hosted\.)?lid)", value)
    if not match:
        return None
    local, domain = match.groups()
    kind = "pn" if domain == "s.whatsapp.net" else "lid"
    canonical = None
    if kind == "pn":
        try:
            canonical = normalize_phone("+" + local)
        except PhoneNumberError:
            if len(local) in {10, 11}:
                try:
                    canonical = normalize_phone(local)
                except PhoneNumberError:
                    pass
    return ProviderIdentity(kind, f"{local}@{domain}", field, canonical)


def identities_from_key(key):
    """Return provider identities in documented precedence order."""
    if not isinstance(key, dict):
        return ()
    return tuple(identity for field in ("remoteJid", "remoteJidAlt", "senderPn")
                  if (identity := parse_provider_identity(key.get(field), field)) is not None)


def _derived_key(purpose):
    secret = settings.SECRET_KEY.encode("utf-8")
    return hmac.new(secret, b"preconsultas.whatsapp." + purpose, hashlib.sha256).digest()


def identity_digest(instance, identity):
    material = f"{instance}\0{identity.kind}\0{identity.value}".encode("utf-8")
    return hmac.new(_derived_key(b"identity-map-v1"), material, hashlib.sha256).hexdigest()


def provider_number_digest(instance, canonical_phone):
    """Opaque proof that Evolution mapped this canonical phone to a provider ID."""
    material = f"{instance}\0{normalize_phone(canonical_phone)}".encode("utf-8")
    return hmac.new(_derived_key(b"provider-number-lookup-v1"), material,
                    hashlib.sha256).hexdigest()


def event_digest(instance, provider_id):
    material = f"{instance}\0{provider_id}".encode("utf-8")
    return hmac.new(_derived_key(b"quarantine-event-v1"), material, hashlib.sha256).hexdigest()


def voice_challenge_digest(proof_id, code):
    """Bind a short-lived spoken challenge to one proof record without storing it."""
    material = f"{proof_id}\0{code}".encode("ascii", errors="strict")
    return hmac.new(_derived_key(b"independent-voice-proof-v1"), material,
                    hashlib.sha256).hexdigest()


def encrypt_payload(value):
    key = base64.urlsafe_b64encode(_derived_key(b"quarantine-encryption-v1"))
    return Fernet(key).encrypt(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()).decode()


def decrypt_payload(value):
    key = base64.urlsafe_b64encode(_derived_key(b"quarantine-encryption-v1"))
    try:
        raw = Fernet(key).decrypt(value.encode())
        return json.loads(raw)
    except (InvalidToken, UnicodeDecodeError, ValueError, TypeError):
        raise ValueError("quarantine_payload_unavailable") from None
