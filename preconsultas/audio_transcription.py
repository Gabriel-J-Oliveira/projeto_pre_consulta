"""Opt-in multipart transcription adapters for transcription.v1 audio sources."""
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

from . import transcription_contract
from .conversation_media import MediaProcessingError

MAX_RESPONSE_BYTES = 64 * 1024
MAX_SECONDS = 40
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,119}\Z")


def _field(boundary, name, value):
    """Encode one multipart field with exactly one header/body separator."""
    headers = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n")
    return headers.encode("ascii") + value + b"\r\n"


class MultipartTranscriber:
    """OpenAI Audio Transcriptions-compatible file endpoint, with no SDK state."""

    def __init__(self, endpoint, model, api_key, *, provider_id="openai", timeout=MAX_SECONDS):
        try:
            parsed = urlsplit(endpoint)
        except ValueError:
            parsed = None
        if (parsed is None or parsed.scheme != "https" or not parsed.hostname
                or parsed.username or parsed.password or parsed.query or parsed.fragment):
            raise MediaProcessingError("provider_unavailable", transient=False)
        if (not MODEL.fullmatch(model) or not api_key or len(api_key) > 512
                or any(ord(char) < 33 or ord(char) > 126 for char in api_key)):
            raise MediaProcessingError("provider_unavailable", transient=False)
        if provider_id not in {"openai", "groq"}:
            raise MediaProcessingError("provider_unavailable", transient=False)
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.processor_id = f"{provider_id}-audio-transcriptions"
        self.processor_version = model
        self.requires_external_gate = True
        self.timeout = min(max(int(timeout), 1), MAX_SECONDS)

    def transcribe(self, request, audio):
        transcription_contract.validate_request(request)
        if type(audio) is not bytes or not audio or len(audio) > transcription_contract.MAX_BYTES:
            raise MediaProcessingError("invalid_audio", transient=False)
        boundary = "lume-" + uuid4().hex
        pieces = []
        for name, value in (("model", self.model), ("response_format", "json"), ("language", "pt")):
            pieces.append(_field(boundary, name, value.encode("utf-8")))
        filename = request["source"]["media"]["filename"]
        mime_type = request["source"]["media"]["mime_type"]
        pieces.append((f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
                       f"filename=\"{filename}\"\r\nContent-Type: {mime_type}\r\n\r\n").encode("ascii"))
        pieces.append(audio)
        pieces.append(b"\r\n")
        pieces.append(f"--{boundary}--\r\n".encode("ascii"))
        body = b"".join(pieces)
        http_request = Request(
            self.endpoint + "/audio/transcriptions", data=body,
            headers={"Authorization": "Bearer " + self.api_key,
                     "Content-Type": f"multipart/form-data; boundary={boundary}",
                     "Accept": "application/json", "User-Agent": "LumePreConsulta/1.0"},
            method="POST",
        )
        try:
            with build_opener(ProxyHandler({})).open(http_request, timeout=self.timeout) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise MediaProcessingError("transcription_failed", transient=False)
            payload = json.loads(raw.decode("utf-8"))
        except HTTPError as error:
            retryable = error.code == 429 or 500 <= error.code <= 599
            error.close()
            raise MediaProcessingError("provider_unavailable" if retryable else "transcription_failed",
                                       transient=retryable) from None
        except (URLError, TimeoutError, OSError):
            raise MediaProcessingError("provider_unavailable", transient=True) from None
        except (UnicodeDecodeError, ValueError, RecursionError):
            raise MediaProcessingError("transcription_failed", transient=False) from None
        if not isinstance(payload, dict) or not isinstance(payload.get("text"), str):
            raise MediaProcessingError("transcription_failed", transient=False)
        text = payload["text"].strip()
        common = {
            "contract_version": transcription_contract.VERSION, "operation": "transcribe.result",
            "request_id": request["request_id"], "session_id": request["session_id"],
            "expected_revision": request["expected_revision"], "context_id": request["context_id"],
            "source_id": request["source"]["source_id"], "source_version": request["source"]["version"],
        }
        if not text:
            response = {**common, "status": "failed", "transcript": None, "segments": [],
                        "error_code": "transcription_failed"}
        else:
            segments = [{"index": index, "text": text[offset:offset + 2000]}
                        for index, offset in enumerate(range(0, len(text), 2000))]
            response = {**common, "status": "succeeded", "transcript": text,
                        "segments": segments, "error_code": None}
        result = transcription_contract.validate_response(response, request)
        # Do not expose provider payloads, credentials, or transcript in metrics/logs.
        return result


def configured_transcriber():
    """Return an adapter only when external audio processing is explicitly enabled."""
    if os.getenv("PRECONSULTA_TRANSCRIPTION_ENABLED", "false").strip().casefold() != "true":
        return None
    if os.getenv("PRECONSULTA_TRANSCRIPTION_ALLOW_EXTERNAL_DATA", "false").strip().casefold() != "true":
        return None
    provider = os.getenv("PRECONSULTA_TRANSCRIPTION_PROVIDER", "openai").strip().casefold()
    if provider == "openai":
        base = os.getenv("PRECONSULTA_TRANSCRIPTION_BASE_URL", "https://api.openai.com/v1").strip()
        default_model = "gpt-transcribe"
    elif provider == "groq":
        base = os.getenv("PRECONSULTA_TRANSCRIPTION_BASE_URL", "https://api.groq.com/openai/v1").strip()
        default_model = "whisper-large-v3-turbo"
    else:
        return None
    model = os.getenv("PRECONSULTA_TRANSCRIPTION_MODEL", default_model).strip()
    key = os.getenv("PRECONSULTA_TRANSCRIPTION_API_KEY", "")
    if not key:
        return None
    try:
        return MultipartTranscriber(base, model, key, provider_id=provider)
    except MediaProcessingError:
        return None
