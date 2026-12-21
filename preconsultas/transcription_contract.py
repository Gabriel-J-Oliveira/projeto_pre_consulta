"""Provider-neutral transcription.v1 contract for an authenticated audio source."""
import hashlib
import json
import re

VERSION = "transcription.v1"
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,119}\Z")
DIGEST = re.compile(r"[a-f0-9]{64}\Z")
MIME = {"audio/mpeg", "audio/ogg", "audio/wav"}
MAX_BYTES = 10 * 1024 * 1024
MAX_TRANSCRIPT = 8000
MAX_SEGMENTS = 200


class ContractError(ValueError):
    pass


def _text(value, maximum):
    if (type(value) is not str or not value.strip() or len(value) > maximum
            or any((ord(char) < 32 and char not in "\n\t\r")
                   or 0x7f <= ord(char) <= 0x9f
                   or 0xd800 <= ord(char) <= 0xdfff for char in value)):
        raise ContractError("invalid_text")


def _positive(value):
    if type(value) is not int or not 0 < value <= 2**63 - 1:
        raise ContractError("invalid_integer")


def _token(value):
    if type(value) is not str or not TOKEN.fullmatch(value):
        raise ContractError("invalid_token")


def _digest(value):
    if type(value) is not str or not DIGEST.fullmatch(value):
        raise ContractError("invalid_digest")


def fingerprint(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                     allow_nan=False).encode("ascii")
    return hashlib.sha256(raw).hexdigest()


def bind_context(request):
    if type(request) is not dict:
        raise ContractError("invalid_request")
    result = dict(request)
    result["context_id"] = ""
    result["context_id"] = fingerprint(result)
    return result


def validate_request(request):
    expected = {"contract_version", "operation", "request_id", "session_id", "expected_revision",
                "consent_event_id", "source", "context_id"}
    if type(request) is not dict or set(request) != expected:
        raise ContractError("invalid_request")
    if request["contract_version"] != VERSION or request["operation"] != "transcribe.request":
        raise ContractError("unsupported_operation")
    for field in ("request_id", "consent_event_id"):
        _token(request[field])
    _positive(request["session_id"])
    if type(request["expected_revision"]) is not int or request["expected_revision"] < 0:
        raise ContractError("invalid_revision")
    source = request["source"]
    if type(source) is not dict or set(source) != {"source_id", "version", "kind", "media", "origin", "event_id"}:
        raise ContractError("invalid_source")
    _positive(source["source_id"])
    _digest(source["version"])
    _token(source["event_id"])
    if source["kind"] != "audio" or source["origin"] != "channel.v1":
        raise ContractError("invalid_source_kind")
    media = source["media"]
    if type(media) is not dict or set(media) != {"reference", "mime_type", "filename", "size_bytes", "sha256"}:
        raise ContractError("invalid_media")
    _token(media["reference"])
    _text(media["mime_type"], 40)
    _text(media["filename"], 180)
    if any(ord(char) < 32 or char in "/\\" for char in media["filename"]):
        raise ContractError("invalid_filename")
    _positive(media["size_bytes"])
    if media["size_bytes"] > MAX_BYTES or media["mime_type"] not in MIME:
        raise ContractError("unsupported_media")
    _digest(media["sha256"])
    _digest(request["context_id"])
    if bind_context(request)["context_id"] != request["context_id"]:
        raise ContractError("context_mismatch")
    return request


def validate_response(response, request):
    validate_request(request)
    if type(response) is not dict or set(response) != {
            "contract_version", "operation", "request_id", "session_id", "expected_revision", "context_id",
            "source_id", "source_version", "status", "transcript", "segments", "error_code"}:
        raise ContractError("invalid_response")
    for field, value in (("contract_version", VERSION), ("operation", "transcribe.result"),
                         ("request_id", request["request_id"]), ("session_id", request["session_id"]),
                         ("expected_revision", request["expected_revision"]),
                         ("context_id", request["context_id"]),
                         ("source_id", request["source"]["source_id"]),
                         ("source_version", request["source"]["version"])):
        if response[field] != value:
            raise ContractError("context_mismatch")
    status = response["status"]
    if status not in {"succeeded", "failed", "rejected"}:
        raise ContractError("invalid_status")
    if status == "succeeded":
        _text(response["transcript"], MAX_TRANSCRIPT)
        segments = response["segments"]
        if type(segments) is not list or not 1 <= len(segments) <= MAX_SEGMENTS:
            raise ContractError("invalid_segments")
        for index, segment in enumerate(segments):
            if type(segment) is not dict or set(segment) != {"index", "text"}:
                raise ContractError("invalid_segment")
            if segment["index"] != index or type(segment["index"]) is not int:
                raise ContractError("invalid_segment_order")
            _text(segment["text"], 2000)
        if response["error_code"] is not None:
            raise ContractError("invalid_success")
    else:
        if response["transcript"] is not None or response["segments"] != []:
            raise ContractError("partial_result_not_allowed")
        if response["error_code"] not in {"provider_unavailable", "transient_failure", "unsupported_media",
                                          "invalid_audio", "transcription_failed", "provider_not_configured",
                                          "external_data_not_authorized", "interview_inactive"}:
            raise ContractError("invalid_error_code")
    return json.loads(json.dumps(response, ensure_ascii=True, allow_nan=False))


def make_request(*, request_id, session_id, expected_revision, consent_event_id, source):
    request = bind_context({
        "contract_version": VERSION, "operation": "transcribe.request", "request_id": request_id,
        "session_id": session_id, "expected_revision": expected_revision,
        "consent_event_id": consent_event_id, "source": source, "context_id": "",
    })
    return validate_request(request)
