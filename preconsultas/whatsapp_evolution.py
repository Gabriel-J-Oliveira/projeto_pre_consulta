"""HTTP client for the dedicated local EvolutionAPI 2.3.7 service."""
from dataclasses import dataclass, field
import base64
import binascii
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from .phone_numbers import PhoneNumberError, normalize_phone
from .whatsapp_identity import ProviderIdentity, identities_from_key, parse_provider_identity


class TransportError(Exception):
    def __init__(self, code, status=None, *, category=None, stage="provider_request"):
        self.code = code
        self.status = status
        self.status_code = status
        self.category = category or code
        self.stage = stage
        super().__init__(code)


@dataclass(frozen=True)
class SendReceipt:
    """Provider acceptance is distinct from delivery and recipient resolution."""
    message_id: str
    recipient_identity: str
    recipient_verified: bool
    # Keep provider identifiers in memory only; the caller persists scoped HMACs.
    provider_identities: tuple[ProviderIdentity, ...] = field(default=(), compare=False, repr=False)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass(frozen=True)
class EvolutionConfig:
    instance: str
    api_key: str
    webhook_secret: str

    @classmethod
    def load(cls):
        if os.environ.get("PILOT_WA_ENABLED") != "1":
            return None
        instance = os.environ.get("PILOT_WA_INSTANCE", "")
        api_key = os.environ.get("PILOT_WA_API_KEY", "")
        webhook_secret = os.environ.get("PILOT_WA_WEBHOOK_SECRET", "")
        if (not re.fullmatch(r"[a-z0-9-]{3,64}", instance)
                or not re.fullmatch(r"[a-f0-9]{64}", webhook_secret)
                or not re.fullmatch(r"[a-f0-9]{64}", api_key)):
            raise TransportError("invalid_configuration")
        return cls(instance, api_key, webhook_secret)

    @classmethod
    def load_for_media(cls):
        """Load the least-privileged Evolution credentials needed by media workers.

        A document worker can download media through the Evolution API, but it
        never authenticates inbound webhooks. Do not require or pass the webhook
        secret to that worker.
        """
        if os.environ.get("PILOT_WA_ENABLED") != "1":
            return None
        instance = os.environ.get("PILOT_WA_INSTANCE", "")
        api_key = os.environ.get("PILOT_WA_API_KEY", "")
        if (not re.fullmatch(r"[a-z0-9-]{3,64}", instance)
                or not re.fullmatch(r"[a-f0-9]{64}", api_key)):
            raise TransportError("invalid_configuration")
        return cls(instance, api_key, "")


class EvolutionClient:
    base_url = "http://evolution:8080"
    webhook_url = "http://web:8000/pilot/whatsapp/webhook/"
    webhook_header = "X-Pilot-Webhook-Secret"

    def __init__(self, config):
        self.config = config
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def _request(self, path, data=None, timeout=15, *, stage="provider_request", max_response_bytes=512 * 1024):
        body = None if data is None else json.dumps(data).encode("utf-8")
        req = Request(
            self.base_url + path, data=body,
            headers={"apikey": self.config.api_key, "Content-Type": "application/json"},
        )
        try:
            with self.opener.open(req, timeout=timeout) as response:
                raw = response.read(max_response_bytes + 1)
            if len(raw) > max_response_bytes:
                raise TransportError("invalid_provider_response", category="invalid_provider_response", stage=stage)
            return json.loads(raw)
        except HTTPError as error:
            status = error.code
            try:
                error_body = error.read(8192)
            except OSError:
                error_body = b""
            category = _provider_error_category(status, error_body)
            error.close()
            raise TransportError("provider_http_error", status, category=category, stage=stage) from None
        except (TimeoutError, URLError, OSError):
            raise TransportError("provider_unavailable", category="provider_unavailable", stage=stage) from None
        except (ValueError, RecursionError):
            raise TransportError("invalid_provider_response", category="invalid_provider_response", stage=stage) from None

    def state(self):
        result = self._request(f"/instance/connectionState/{self.config.instance}", timeout=5,
                               stage="connection_check")
        instance = result.get("instance") if isinstance(result, dict) else None
        state = instance.get("state") if isinstance(instance, dict) else None
        if state not in ("open", "close", "connecting"):
            raise TransportError("invalid_provider_response", category="invalid_provider_response",
                                 stage="connection_check")
        return state

    def configure(self):
        records = self._request("/instance/fetchInstances")
        if not isinstance(records, list) or not all(isinstance(row, dict) for row in records):
            raise TransportError("invalid_provider_response")
        existing = [row for row in records if row.get("name") == self.config.instance]
        if not existing:
            self._request("/instance/create", {
                "instanceName": self.config.instance, "integration": "WHATSAPP-BAILEYS",
                "qrcode": False, "groupsIgnore": True, "syncFullHistory": False,
                "alwaysOnline": False, "readMessages": False,
            })
        elif (len(existing) != 1 or not isinstance(existing[0], dict)
              or existing[0].get("name") != self.config.instance
              or existing[0].get("integration") != "WHATSAPP-BAILEYS"):
            raise TransportError("unexpected_instance")
        self._request(f"/webhook/set/{self.config.instance}", {"webhook": {
            "enabled": True, "url": self.webhook_url, "byEvents": False, "base64": False,
            "headers": {self.webhook_header: self.config.webhook_secret},
            "events": ["MESSAGES_UPSERT"],
        }})
        expected = self._request(f"/webhook/find/{self.config.instance}")
        if (not isinstance(expected, dict) or expected.get("url") != self.webhook_url
                or expected.get("enabled") is not True
                or expected.get("events") != ["MESSAGES_UPSERT"]
                or expected.get("headers") != {self.webhook_header: self.config.webhook_secret}):
            raise TransportError("webhook_not_configured")

    def start_pairing(self):
        return self._request(f"/instance/connect/{self.config.instance}")

    def send_invite(self, recipient, message):
        """Send the appointment-specific, code-free consent invitation."""
        return self.send_text(recipient, message)

    def resolve_whatsapp_number(self, recipient):
        """Resolve a canonical recipient to the exact WhatsApp JID via Evolution.

        The provider response is trusted only when it echoes the queried
        canonical phone and returns one unambiguous JID. Brazilian number
        variants are never repaired locally.
        """
        try:
            canonical = normalize_phone(recipient)
        except PhoneNumberError:
            raise TransportError("invalid_recipient", category="invalid_recipient", stage="identity_lookup") from None
        result = self._request(
            f"/chat/whatsappNumbers/{self.config.instance}", {"numbers": [canonical]},
            timeout=12, stage="identity_lookup",
        )
        if not isinstance(result, list) or len(result) != 1 or not isinstance(result[0], dict):
            raise TransportError("identity_lookup_unresolved", category="identity_lookup_unresolved",
                                 stage="identity_lookup")
        row = result[0]
        try:
            returned_number = normalize_phone(row.get("number"))
        except (PhoneNumberError, TypeError):
            returned_number = None
        identity = parse_provider_identity(row.get("jid"), "jid")
        if (row.get("exists") is not True or returned_number != canonical or identity is None
                or (identity.phone is not None and identity.phone != canonical)):
            raise TransportError("identity_lookup_unresolved", category="identity_lookup_unresolved",
                                 stage="identity_lookup")
        return identity

    def download_media(self, provider_message):
        """Download media using the original Baileys WebMessageInfo object.

        Evolution v2.3.7's DTO requires the full message object. An ID-only
        stub can only work when Evolution has separately persisted that message.
        """
        key = provider_message.get("key") if isinstance(provider_message, dict) else None
        message = provider_message.get("message") if isinstance(provider_message, dict) else None
        provider_message_id = key.get("id") if isinstance(key, dict) else None
        if (not valid_message_id(provider_message_id) or not isinstance(message, dict)
                or not message or len(provider_message) > 80):
            raise TransportError("invalid_media_reference", category="invalid_media_reference", stage="media_download")
        result = self._request(
            f"/chat/getBase64FromMediaMessage/{self.config.instance}",
            {"message": provider_message, "convertToMp4": False},
            timeout=20, stage="media_download", max_response_bytes=15 * 1024 * 1024,
        )
        encoded = result.get("base64") if isinstance(result, dict) else None
        if not isinstance(encoded, str) and isinstance(result, dict) and isinstance(result.get("data"), dict):
            encoded = result["data"].get("base64")
        if isinstance(encoded, str) and encoded.startswith("data:"):
            encoded = encoded.partition(",")[2]
        if not isinstance(encoded, str) or not encoded or len(encoded) > 14 * 1024 * 1024:
            raise TransportError("invalid_media_response", category="invalid_media_response", stage="media_download")
        try:
            content = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error):
            raise TransportError("invalid_media_response", category="invalid_media_response", stage="media_download") from None
        if not content or len(content) > 10 * 1024 * 1024:
            raise TransportError("invalid_media_size", category="invalid_media_size", stage="media_download")
        return content

    def send_text(self, recipient, text):
        if not isinstance(text, str) or not 1 <= len(text) <= 4000:
            raise TransportError("invalid_message")
        try:
            recipient = normalize_phone(recipient)
        except PhoneNumberError:
            raise TransportError("invalid_recipient", category="invalid_recipient", stage="validation") from None
        result = self._request(f"/message/sendText/{self.config.instance}", {
            "number": recipient, "text": text, "linkPreview": False,
        }, stage="send")
        key = result.get("key") if isinstance(result, dict) else None
        message_id = key.get("id") if isinstance(key, dict) else None
        if (not isinstance(key, dict) or key.get("fromMe") is not True
                or not valid_message_id(message_id)):
            raise TransportError("invalid_provider_response", category="invalid_provider_response", stage="send")
        identities = identities_from_key(key)
        exact = next((item for item in identities if item.kind == "pn" and item.phone == recipient), None)
        if exact:
            representation = ("paired_pn" if any(item.kind == "lid" for item in identities)
                              or exact.field != "remoteJid" else "exact_pn")
            return SendReceipt(message_id, representation, True, identities)
        if any(item.kind == "lid" for item in identities):
            return SendReceipt(message_id, "lid_unresolved", False, identities)
        if any(item.kind == "pn" for item in identities):
            return SendReceipt(message_id, "pn_mismatch_or_noncanonical", False, identities)
        return SendReceipt(message_id, "provider_id_only", False, identities)


def phone_jid(key):
    """Return only a valid canonical PN; LIDs and ambiguous PN shapes stay distinct."""
    primary = key.get("remoteJid") if isinstance(key, dict) else None
    if isinstance(primary, str) and primary.endswith(("@g.us", "@broadcast", "@newsletter")):
        return None
    return next((identity.phone for identity in identities_from_key(key) if identity.phone), None)


def valid_message_id(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9._:-]{1,200}", value) is not None


def _provider_error_category(status, body):
    """Map bounded structured errors to an allowlist; never keep provider text."""
    if status in (401, 403):
        return "provider_authentication"
    if status == 404:
        return "provider_endpoint_missing"
    try:
        payload = json.loads(body.decode("utf-8")) if body else None
    except (UnicodeDecodeError, ValueError, RecursionError):
        payload = None
    candidates = []
    messages = []
    if isinstance(payload, dict):
        for key in ("code", "errorCode", "statusCode"):
            value = payload.get(key)
            if isinstance(value, str) and len(value) <= 80:
                candidates.append(value.casefold())
        error = payload.get("error")
        if isinstance(error, dict):
            value = error.get("code")
            if isinstance(value, str) and len(value) <= 80:
                candidates.append(value.casefold())
        for value in (payload.get("message"), payload.get("response")):
            if isinstance(value, str):
                messages.append(value[:1000].casefold())
            elif isinstance(value, (list, tuple)):
                messages.extend(str(item)[:1000].casefold() for item in value[:4])
            elif isinstance(value, dict):
                messages.extend(str(item)[:1000].casefold() for item in list(value.values())[:4])
    codes = set(candidates)
    if codes & {"invalid_number", "invalid_jid", "number_not_registered"}:
        return "invalid_recipient"
    if codes & {"instance_not_connected", "connection_closed"}:
        return "provider_not_connected"
    if any("message not found" in item or "not found in database" in item for item in messages):
        return "provider_message_not_found"
    if any("cannot read properties" in item for item in messages):
        return "provider_message_shape_error"
    return "provider_http_error"
