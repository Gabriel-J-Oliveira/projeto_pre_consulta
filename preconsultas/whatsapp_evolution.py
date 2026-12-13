"""HTTP client for the dedicated local EvolutionAPI 2.3.7 service."""
from dataclasses import dataclass
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class TransportError(Exception):
    def __init__(self, code, status=None):
        self.code = code
        self.status = status
        super().__init__(code)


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


class EvolutionClient:
    base_url = "http://evolution:8080"
    webhook_url = "http://web:8000/pilot/whatsapp/webhook/"
    webhook_header = "X-Pilot-Webhook-Secret"

    def __init__(self, config):
        self.config = config
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def _request(self, path, data=None, timeout=15):
        body = None if data is None else json.dumps(data).encode("utf-8")
        req = Request(
            self.base_url + path, data=body,
            headers={"apikey": self.config.api_key, "Content-Type": "application/json"},
        )
        try:
            with self.opener.open(req, timeout=timeout) as response:
                raw = response.read(512 * 1024 + 1)
            if len(raw) > 512 * 1024:
                raise TransportError("invalid_provider_response")
            return json.loads(raw)
        except HTTPError as error:
            error.close()
            raise TransportError("provider_http_error", error.code) from None
        except (TimeoutError, URLError, OSError):
            raise TransportError("provider_unavailable") from None
        except (ValueError, RecursionError):
            raise TransportError("invalid_provider_response") from None

    def state(self):
        result = self._request(f"/instance/connectionState/{self.config.instance}", timeout=5)
        instance = result.get("instance") if isinstance(result, dict) else None
        state = instance.get("state") if isinstance(instance, dict) else None
        if state not in ("open", "close", "connecting"):
            raise TransportError("invalid_provider_response")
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

    def send_invite(self, recipient, reply_code):
        return self.send_text(recipient, (
            "Convite para um teste interno de pré-consulta com dados fictícios. "
            f"Responda ACEITO {reply_code} ou RECUSO {reply_code}. "
            "Por favor, não envie informações de saúde nem documentos."
        ))

    def send_text(self, recipient, text):
        if (not isinstance(text, str) or not 1 <= len(text) <= 4000
                or not re.fullmatch(r"[1-9][0-9]{7,14}", recipient)):
            raise TransportError("invalid_message")
        result = self._request(f"/message/sendText/{self.config.instance}", {
            "number": recipient, "text": text, "linkPreview": False,
        })
        key = result.get("key") if isinstance(result, dict) else None
        message_id = key.get("id") if isinstance(key, dict) else None
        if (not isinstance(key, dict) or key.get("fromMe") is not True
                or phone_jid(key) != recipient or not valid_message_id(message_id)):
            raise TransportError("invalid_provider_response")
        return message_id


def phone_jid(key):
    """Allow a phone JID, or Baileys' phone alternate for a private LID."""
    raw = key.get("remoteJid")
    if not isinstance(raw, str):
        return None
    if re.fullmatch(r"[0-9]+@lid", raw):
        raw = key.get("remoteJidAlt")
    if not isinstance(raw, str):
        return None
    match = re.fullmatch(r"([1-9][0-9]{7,14})@s\.whatsapp\.net", raw)
    return match.group(1) if match else None


def valid_message_id(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9._:-]{1,200}", value) is not None
