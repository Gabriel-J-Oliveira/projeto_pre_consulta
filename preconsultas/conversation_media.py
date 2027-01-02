"""Durable media intake and processing ports for authenticated E4 inputs.

The channel adapter supplies bytes only after webhook authentication, identity
resolution and E3 consent. Storage and preprocessing are separate; completed
sources enter the shared semantic gateway and E3 application pipeline.
"""
from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
import re
import logging
from typing import Protocol
from uuid import uuid4

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from . import document_extraction, private_media_store, transcription_contract
from .models import (InterviewEvent, InterviewSession, PilotConversationMedia,
                     PilotConversationMediaAttempt, PilotSemanticWork, PilotWhatsAppIncoming)
from .pilot_contracts import fingerprint, validate
from .pilot_contracts.specifications import MAX_FILE_BYTES
from .whatsapp_identity import decrypt_payload, encrypt_payload

BACKOFF_SECONDS = (5, 30)
LEASE_SECONDS = document_extraction.DEADLINE_SECONDS + 30
FILENAME = re.compile(r"[^/\\\x00-\x1f\x7f]{1,180}\Z")
logger = logging.getLogger(__name__)


class MediaInputError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__("Entrada multimodal inválida ou fora do escopo.")


class MediaProcessingError(Exception):
    def __init__(self, code="transient_failure", *, transient=True):
        self.code = code if code in {"provider_unavailable", "transient_failure", "unsupported_media",
                                     "invalid_audio", "transcription_failed", "provider_not_configured",
                                     "external_data_not_authorized", "invalid_document"} else "transient_failure"
        self.transient = transient
        super().__init__("Falha de processamento multimodal.")


class Transcriber(Protocol):
    processor_id: str
    processor_version: str

    def transcribe(self, request: dict, audio: bytes) -> dict: ...


@dataclass(frozen=True)
class MediaReceipt:
    media_id: int
    source_version: str
    kind: str
    state: str
    duplicate: bool = False


@transaction.atomic
def queue_incoming_media_download(incoming_id, *, provider_message=None):
    """Queue one authenticated Evolution audio/image/PDF after its inbox event is durable."""
    incoming, session = _authorized_incoming(incoming_id, lock=True)
    content = incoming.normalized.get("data", {}).get("content", {})
    kind = content.get("kind")
    descriptor = content.get("media") if kind in {"audio", "image", "document"} else None
    if not isinstance(descriptor, dict):
        raise MediaInputError("invalid_media_event")
    existing = PilotConversationMedia.objects.filter(incoming=incoming).first()
    if existing:
        return MediaReceipt(existing.pk, existing.source_version, existing.kind, existing.state, True)
    mime = descriptor.get("mime_type", "unknown")
    size = descriptor.get("size_bytes")
    model_kind = ("audio" if kind == "audio" else "image" if kind == "image" or mime.startswith("image/")
                  else "pdf")
    supported_mime = {
        "audio": transcription_contract.MIME,
        "image": {"image/png", "image/jpeg", "image/webp"},
        "pdf": {"application/pdf"},
    }.get(model_kind, set())
    source_version = fingerprint({"incoming": incoming.pk, "event_version": incoming.event_version,
                                  "kind": model_kind, "media": descriptor})
    supported = mime in supported_mime and (size is None or size <= MAX_FILE_BYTES)
    metadata = {"transport": "whatsapp_evolution"}
    if kind == "audio":
        metadata.update(voice_note=descriptor.get("voice_note") is True,
                        duration_seconds=descriptor.get("duration_seconds"))
    else:
        metadata.update(caption=content.get("caption"), width=descriptor.get("width"),
                        height=descriptor.get("height"), page_count=descriptor.get("page_count"))
    media = PilotConversationMedia.objects.create(
        incoming=incoming, kind=model_kind, blob_ref=None, source_version=source_version,
        sha256="", mime_type=mime[:40], filename=descriptor.get("filename", "whatsapp-audio.bin")[:180],
        size_bytes=size, session_revision=session.revision, metadata=metadata,
        encrypted_provider_message=(encrypt_payload(provider_message)
                                    if supported and isinstance(provider_message, dict) else ""),
        provider_payload_expires_at=(timezone.now() + timedelta(hours=24)
                                     if supported and isinstance(provider_message, dict) else None),
        state="download_pending" if supported else "rejected",
        failure_code="" if supported else "unsupported_media",
    )
    if not supported:
        PilotWhatsAppIncoming.objects.filter(pk=incoming.pk, state="media_pending").update(state="media_failed")
    return MediaReceipt(media.pk, media.source_version, media.kind, media.state)


def queue_audio_download(incoming_id):
    """Compatibility wrapper for the I8B service entry point."""
    return queue_incoming_media_download(incoming_id)


def _mark_provider_message_unavailable_locked(media, incoming):
    """Close one media barrier without deleting its inbox or attempt history."""
    latest = media.attempts.order_by("-number").first()
    if (media.state == "failed" and media.failure_code == "provider_message_unavailable"
            and latest and latest.result and latest.result.get("error_code") == "provider_message_unavailable"):
        return False
    number = media.attempts.count() + 1
    attempt = PilotConversationMediaAttempt.objects.create(
        media=media, number=number, capability="download", processor_id="evolution-api-media",
        processor_version="v2", request={"source_version": media.source_version,
                                           "event_id": incoming.identity},
        result={"status": "failed", "error_code": "provider_message_unavailable"},
        lease_until=timezone.now(), state="failed",
    )
    attempt.result_version = fingerprint({"source_version": media.source_version, "result": attempt.result})
    attempt.save(update_fields=["result_version"])
    PilotConversationMedia.objects.filter(pk=media.pk).update(
        state="failed", failure_code="provider_message_unavailable",
        encrypted_provider_message="", provider_payload_expires_at=None,
    )
    PilotWhatsAppIncoming.objects.filter(pk=incoming.pk, state="media_pending").update(state="media_failed")
    return True


def reconcile_missing_provider_messages(session_id):
    """Audit and unblock old rows whose original Evolution message was not retained."""
    if type(session_id) is not int or session_id < 1:
        raise ValueError("invalid interview session")
    retryable_prior_codes = {"provider_unavailable", "provider_http_error", "provider_message_not_found",
                             "provider_message_shape_error", "provider_message_unavailable"}
    ids = list(PilotConversationMedia.objects.filter(
        incoming__invite__session_id=session_id, metadata__transport="whatsapp_evolution",
        encrypted_provider_message="", state__in=("download_pending", "failed"),
    ).order_by("incoming_id").values_list("pk", flat=True))
    reconciled = 0
    for media_id in ids:
        with transaction.atomic():
            media = PilotConversationMedia.objects.select_for_update().select_related("incoming").get(pk=media_id)
            incoming = PilotWhatsAppIncoming.objects.select_for_update().get(pk=media.incoming_id)
            if media.state == "failed" and media.failure_code not in retryable_prior_codes:
                continue
            if media.state not in {"download_pending", "failed"}:
                continue
            try:
                _authorized_incoming(incoming.pk)
            except (PermissionDenied, InterviewSession.DoesNotExist):
                continue
            reconciled += int(_mark_provider_message_unavailable_locked(media, incoming))
    return reconciled


def _claim_download(media_id):
    with transaction.atomic():
        media = PilotConversationMedia.objects.select_for_update().select_related("incoming").filter(
            pk=media_id, kind__in=("audio", "image", "pdf"),
            state="download_pending", available_at__lte=timezone.now(),
        ).first()
        if media is None:
            return None
        incoming, session = _authorized_incoming(media.incoming_id, lock=True)
        # Documents are independent evidence and may download concurrently.
        # Audio still waits behind earlier text/audio so the semantic stream is
        # applied in participant order; neither stream waits for document OCR.
        prior = False
        if media.kind == "audio":
            earlier_message = PilotWhatsAppIncoming.objects.filter(
                invite__session=session, pk__lt=incoming.pk, state__in=("pending", "media_pending"),
            ).filter(Q(private_media__isnull=True) | Q(private_media__kind="audio")).exists()
            prior = earlier_message or PilotConversationMedia.objects.filter(
                incoming__invite__session=session, incoming__pk__lt=incoming.pk, kind="audio",
                state__in=("download_pending", "downloading", "queued", "processing"),
            ).exists()
        if prior:
            return None
        capability_attempt = media.attempts.filter(capability="download").count() + 1
        number = media.attempts.count() + 1
        if capability_attempt > len(BACKOFF_SECONDS) + 1:
            return None
        provider_id = incoming.normalized["data"]["provider_message_id"]
        try:
            provider_message = decrypt_payload(media.encrypted_provider_message)
        except (ValueError, TypeError):
            provider_message = None
        provider_key = provider_message.get("key") if isinstance(provider_message, dict) else None
        provider_body = provider_message.get("message") if isinstance(provider_message, dict) else None
        provider_message_id = provider_key.get("id") if isinstance(provider_key, dict) else None
        if (not isinstance(provider_body, dict) or provider_message_id != provider_id
                or (media.provider_payload_expires_at and media.provider_payload_expires_at <= timezone.now())):
            _mark_provider_message_unavailable_locked(media, incoming)
            return None
        attempt = PilotConversationMediaAttempt.objects.create(
            media=media, number=number, capability="download", processor_id="evolution-api-media",
            processor_version="v2", request={"source_version": media.source_version,
                                               "event_id": incoming.identity,
                                               "provider_message_id": provider_id},
            lease_until=timezone.now() + timedelta(seconds=LEASE_SECONDS),
        )
        PilotConversationMedia.objects.filter(pk=media.pk).update(state="downloading")
        return media, attempt, provider_message


def _finish_download(media_id, attempt_id, *, content=None, error_code="", transient=False):
    path = None
    committed = False
    try:
        with transaction.atomic():
            media = PilotConversationMedia.objects.select_for_update().select_related("incoming").get(pk=media_id)
            attempt = PilotConversationMediaAttempt.objects.select_for_update().get(pk=attempt_id)
            if attempt.state != "processing":
                return
            incoming = PilotWhatsAppIncoming.objects.select_for_update().get(pk=media.incoming_id)
            try:
                _authorized_incoming(incoming.pk)
                active = incoming.state == "media_pending"
            except (PermissionDenied, InterviewSession.DoesNotExist):
                active = False
            if not active:
                error_code, transient, content = "interview_inactive", False, None
            if content is not None:
                try:
                    kind, mime = _media_kind(content)
                except MediaInputError:
                    kind, mime = None, None
                expected = media.mime_type
                allowed = {"audio": transcription_contract.MIME,
                           "image": {"image/png", "image/jpeg", "image/webp"},
                           "pdf": {"application/pdf"}}.get(media.kind, set())
                error_code = "invalid_audio" if media.kind == "audio" else "invalid_document"
                if (kind != media.kind or mime not in allowed
                        or expected in allowed and mime != expected
                        or media.size_bytes is not None and len(content) != media.size_bytes):
                    content, error_code, transient = None, error_code, False
            if content is not None:
                blob_ref = uuid4().hex
                path = private_media_store.write_blob(blob_ref, content)
                digest = sha256(content).hexdigest()
                PilotConversationMedia.objects.filter(pk=media.pk, state="downloading").update(
                    blob_ref=blob_ref, sha256=digest, size_bytes=len(content), mime_type=mime,
                    state="queued", failure_code="", encrypted_provider_message="",
                    provider_payload_expires_at=None,
                )
                attempt.result = {"status": "downloaded", "size_bytes": len(content), "sha256": digest}
                attempt.result_version = fingerprint({"source_version": media.source_version, "sha256": digest})
                attempt.state = "applied"
                attempt.save(update_fields=["result", "result_version", "state"])
                committed = True
            else:
                if error_code not in {"provider_unavailable", "provider_message_not_found",
                                     "provider_message_shape_error", "provider_not_connected",
                                     "provider_http_error", "provider_message_unavailable",
                                     "transient_failure", "invalid_media_response",
                                     "invalid_media_size", "invalid_audio", "invalid_document",
                                     "interview_inactive"}:
                    error_code = "provider_unavailable"
                attempt.result = {"status": "failed", "error_code": error_code}
                attempt.result_version = fingerprint({"source_version": media.source_version, "result": attempt.result})
                capability_attempt = media.attempts.filter(
                    capability=attempt.capability, pk__lte=attempt.pk,
                ).count()
                if transient and capability_attempt <= len(BACKOFF_SECONDS) and active:
                    attempt.state = "retrying"
                    PilotConversationMedia.objects.filter(pk=media.pk).update(
                        state="download_pending", available_at=timezone.now() + timedelta(
                            seconds=BACKOFF_SECONDS[capability_attempt - 1]), failure_code=error_code,
                    )
                else:
                    attempt.state = "failed"
                    PilotConversationMedia.objects.filter(pk=media.pk).update(state="failed", failure_code=error_code)
                    PilotWhatsAppIncoming.objects.filter(pk=incoming.pk, state="media_pending").update(state="media_failed")
                attempt.save(update_fields=["result", "result_version", "state"])
    except Exception:
        if path is not None:
            private_media_store.remove_blob(path.name)
        raise
    if path is not None and not committed:
        private_media_store.remove_blob(path.name)


def download_incoming_media(media_id, *, media_client):
    claimed = _claim_download(media_id)
    if claimed is None:
        return False
    media, attempt, provider_message = claimed
    try:
        content = media_client.download_media(provider_message)
        error, transient = "", False
    except Exception as exc:
        category = getattr(exc, "category", "")
        error = category if category in {"provider_unavailable", "provider_message_not_found",
                                         "provider_message_shape_error", "provider_not_connected",
                                         "provider_http_error", "invalid_media_response", "invalid_media_size"} else "provider_unavailable"
        status = getattr(exc, "status", None)
        transient = (error in {"provider_unavailable", "provider_not_connected"}
                     or status == 429 or isinstance(status, int) and status >= 500)
        content = None
    _finish_download(media.pk, attempt.pk, content=content, error_code=error, transient=transient)
    return True


def expire_provider_media_payloads():
    """Erase encrypted provider envelopes after a successful download or 24h TTL."""
    return PilotConversationMedia.objects.filter(
        provider_payload_expires_at__lte=timezone.now(),
    ).exclude(encrypted_provider_message="").update(
        encrypted_provider_message="", provider_payload_expires_at=None,
    )


def download_audio(media_id, *, media_client):
    """Compatibility wrapper retained for tests and callers from I8B."""
    return download_incoming_media(media_id, media_client=media_client)


def _media_kind(data):
    detected = None
    if data.startswith(b"%PDF-"):
        detected = ("pdf", "application/pdf")
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        detected = ("image", "image/png")
    elif data.startswith(b"\xff\xd8\xff"):
        detected = ("image", "image/jpeg")
    elif len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        detected = ("image", "image/webp")
    elif data.startswith(b"ID3") or len(data) >= 2 and data[0] == 0xff and data[1] & 0xe0 == 0xe0:
        detected = ("audio", "audio/mpeg")
    elif data.startswith(b"OggS"):
        if b"OpusHead" not in data[:65536]:
            raise MediaInputError("unsupported_media")
        detected = ("audio", "audio/ogg")
    elif data.startswith(b"RIFF") and len(data) >= 12 and data[8:12] == b"WAVE":
        detected = ("audio", "audio/wav")
    if detected is None:
        raise MediaInputError("unsupported_media")
    return detected


def _authorized_incoming(incoming_id, *, lock=False):
    incoming = PilotWhatsAppIncoming.objects.select_related(
        "invite__session__consultation", "invite__operator",
    ).filter(pk=incoming_id).first()
    if incoming is None:
        raise PermissionDenied
    session_query = InterviewSession.objects
    if lock:
        session_query = session_query.select_for_update()
    session = session_query.get(pk=incoming.invite.session_id)
    incoming_query = PilotWhatsAppIncoming.objects.select_related("invite__session__consultation")
    if lock:
        incoming_query = incoming_query.select_for_update()
    incoming = incoming_query.get(pk=incoming_id)
    invite = incoming.invite
    if (invite.session_id != session.pk or not invite.active or invite.state != "accepted"
            or session.state != "in_progress" or session.current_question not in {f"P{i}" for i in range(1, 10)}
            or not InterviewEvent.objects.filter(session=session, question_id="P0", kind="accepted").exists()
            or not re.fullmatch(r"[a-f0-9]{64}", incoming.identity)):
        raise PermissionDenied
    return incoming, session


@transaction.atomic
def receive_media(incoming_id, *, content, filename, declared_mime, metadata=None):
    """Persist one authenticated inbound media event, idempotently.

    This internal service is for an authenticated channel adapter; it is not an
    HTTP upload endpoint. The incoming row carries E4's verified identity and
    accepted interview association. Raw bytes are kept out of PostgreSQL.
    """
    if type(content) is not bytes or not content or len(content) > MAX_FILE_BYTES:
        raise MediaInputError("size_or_content_invalid")
    if type(filename) is not str or not FILENAME.fullmatch(filename):
        raise MediaInputError("invalid_filename")
    if metadata not in (None, {}):
        # Keep only metadata validated by a future transport contract; do not
        # persist untrusted provider payloads in a generic JSON field.
        raise MediaInputError("invalid_metadata")
    kind, actual_mime = _media_kind(content)
    if declared_mime != actual_mime:
        raise MediaInputError("mime_mismatch")
    path = None
    try:
        with transaction.atomic():
            incoming, session = _authorized_incoming(incoming_id, lock=True)
            digest = sha256(content).hexdigest()
            existing = PilotConversationMedia.objects.filter(incoming=incoming).first()
            if existing:
                if (existing.sha256, existing.kind, existing.mime_type, existing.filename) != (
                        digest, kind, actual_mime, filename):
                    raise MediaInputError("event_content_conflict")
                return MediaReceipt(existing.pk, existing.source_version, existing.kind, existing.state, True)
            blob_ref = uuid4().hex
            source_version = fingerprint({"incoming": incoming.pk, "event_version": incoming.event_version,
                                          "sha256": digest, "kind": kind})
            path = private_media_store.write_blob(blob_ref, content)
            try:
                media = PilotConversationMedia.objects.create(
                    incoming=incoming, kind=kind, blob_ref=blob_ref, source_version=source_version,
                    sha256=digest, mime_type=actual_mime, filename=filename, size_bytes=len(content),
                    session_revision=session.revision,
                )
            except Exception:
                private_media_store.remove_blob(path.name)
                raise
            return MediaReceipt(media.pk, media.source_version, media.kind, media.state)
    except IntegrityError:
        if path is not None:
            private_media_store.remove_blob(path.name)
        existing = PilotConversationMedia.objects.filter(incoming_id=incoming_id).first()
        if existing and existing.sha256 == sha256(content).hexdigest():
            return MediaReceipt(existing.pk, existing.source_version, existing.kind, existing.state, True)
        raise MediaInputError("event_content_conflict") from None


def _source(media):
    incoming = media.incoming
    return {
        "source_id": media.pk,
        "version": media.source_version,
        "kind": media.kind,
        "author": "patient",
        "text": "",
        "media": {"reference": media.blob_ref, "mime_type": media.mime_type,
                  "filename": media.filename, "size_bytes": media.size_bytes},
        "provenance": None,
        "incoming_event_id": incoming.identity,
    }


def ai_v1_media_source(media):
    """Map the opaque stored source to the pre-existing, media-aware ai.v1 shape."""
    source = _source(media)
    return {key: source[key] for key in ("source_id", "version", "kind", "author", "text", "media", "provenance")}


def build_transcription_request(media, *, consent_event_id):
    if media.kind != "audio":
        raise MediaInputError("transcription_requires_audio")
    session = media.incoming.invite.session
    request_id = f"transcribe-{media.pk}-1"
    source = {"source_id": media.pk, "version": media.source_version, "kind": "audio",
              "media": {"reference": media.blob_ref, "mime_type": media.mime_type,
                        "filename": media.filename, "size_bytes": media.size_bytes,
                        "sha256": media.sha256},
              "origin": "channel.v1", "event_id": media.incoming.identity}
    return transcription_contract.make_request(
        request_id=request_id, session_id=session.pk, expected_revision=media.session_revision,
        consent_event_id=str(consent_event_id), source=source,
    )


@transaction.atomic
def _claim(media_id, *, transcriber):
    candidate = PilotConversationMedia.objects.select_related("incoming__invite__session").filter(
        pk=media_id, state="queued", available_at__lte=timezone.now(),
    ).first()
    if candidate is None or candidate.kind == "audio" and transcriber is None:
        return None
    _, session = _authorized_incoming(candidate.incoming_id, lock=True)
    media = PilotConversationMedia.objects.select_for_update().get(pk=media_id)
    if media.state != "queued" or media.available_at > timezone.now():
        return None
    prior = False
    if media.kind == "audio":
        prior = PilotConversationMedia.objects.filter(
            incoming__invite__session=session, incoming__pk__lt=media.incoming_id, kind="audio",
            state__in=("download_pending", "downloading", "queued", "processing"),
        ).exists()
        prior = prior or PilotWhatsAppIncoming.objects.filter(
            invite__session=session, pk__lt=media.incoming_id, state__in=("pending", "media_pending"),
        ).filter(Q(private_media__isnull=True) | Q(private_media__kind="audio")).exists()
    if prior:
        return None
    capability = "transcribe" if media.kind == "audio" else "extract"
    capability_attempt = media.attempts.filter(capability=capability).count() + 1
    number = media.attempts.count() + 1
    if capability_attempt > len(BACKOFF_SECONDS) + 1:
        return None
    if media.kind == "audio":
        consent_id = InterviewEvent.objects.filter(session=session, question_id="P0", kind="accepted").order_by("pk").values_list(
            "pk", flat=True,
        ).first()
        request = build_transcription_request(media, consent_event_id=consent_id)
        processor_id, processor_version = transcriber.processor_id, transcriber.processor_version
    else:
        from .document_extraction import EXTRACTOR
        request = validate({"contract_version": "document.v1", "operation": "process.request",
                            "request_id": f"media-{media.pk}-{number}", "session_id": session.pk,
                            "expected_revision": media.session_revision,
                            "data": {"document_id": media.pk, "version": media.source_version,
                                     "extractor": EXTRACTOR, "attempt": number,
                                     "media": {"reference": media.blob_ref, "mime_type": media.mime_type,
                                               "filename": media.filename, "size_bytes": media.size_bytes,
                                               "sha256": media.sha256}}})
        processor_id, processor_version, capability = EXTRACTOR["extractor_id"], EXTRACTOR["version"], "extract"
    attempt = PilotConversationMediaAttempt.objects.create(
        media=media, number=number, capability=capability, processor_id=processor_id,
        processor_version=processor_version, request=request, lease_until=timezone.now() +
        timedelta(seconds=LEASE_SECONDS),
    )
    PilotConversationMedia.objects.filter(pk=media.pk).update(state="processing")
    return media, attempt, transcriber


def _process(media, attempt, transcriber):
    try:
        data = private_media_store.read_blob(media.blob_ref, size_bytes=media.size_bytes, sha256=media.sha256)
        if media.kind == "audio":
            raw = transcriber.transcribe(attempt.request, data)
            result = transcription_contract.validate_response(raw, attempt.request)
            return {"contract_version": "transcription.v1", "result": result}, False
        pages, ocr_pages = document_extraction.extract_pages(data, media.mime_type, media.source_version)
        from .pilot_documents import _result
        result = _result(attempt.request, pages=pages, ocr_pages=ocr_pages)
        return {"contract_version": "document.v1", "result": result}, False
    except document_extraction.DocumentError as error:
        if media.kind in {"image", "pdf"}:
            from .pilot_documents import _result
            return {"contract_version": "document.v1", "result": _result(attempt.request, error=error)}, error.transient
        return {"status": "failed", "error_code": error.code}, error.transient
    except private_media_store.PrivateMediaError as error:
        transient = str(error) == "private_store_unavailable"
        return {"status": "failed", "error_code": "transient_failure" if transient
                else "invalid_provenance"}, transient
    except transcription_contract.ContractError as error:
        return {"status": "failed", "error_code": "invalid_transcription_contract"}, False
    except MediaProcessingError as error:
        return {"status": "failed", "error_code": error.code}, error.transient
    except Exception:
        # Provider exception text/tracebacks may contain payloads or credentials.
        # Persist only a retryable category; never log or store the exception.
        return {"status": "failed", "error_code": "provider_unavailable"}, True


@transaction.atomic
def _finish(media_id, attempt_id, result, transient):
    media = PilotConversationMedia.objects.select_for_update().get(pk=media_id)
    attempt = PilotConversationMediaAttempt.objects.select_for_update().get(pk=attempt_id)
    if attempt.state != "processing":
        return
    channel_media = media.metadata.get("transport") == "whatsapp_evolution"
    session = None
    if channel_media:
        incoming = PilotWhatsAppIncoming.objects.select_for_update().get(pk=media.incoming_id)
        try:
            _incoming, session = _authorized_incoming(incoming.pk)
            active = incoming.state == "media_pending"
        except (PermissionDenied, InterviewSession.DoesNotExist):
            active = False
        if not active:
            if attempt.capability == "transcribe":
                request = attempt.request
                result = {"contract_version": "transcription.v1", "result": {
                    "contract_version": transcription_contract.VERSION, "operation": "transcribe.result",
                    "request_id": request["request_id"], "session_id": request["session_id"],
                    "expected_revision": request["expected_revision"], "context_id": request["context_id"],
                    "source_id": request["source"]["source_id"], "source_version": request["source"]["version"],
                    "status": "failed", "transcript": None, "segments": [],
                    "error_code": "interview_inactive",
                }}
            else:
                from .document_extraction import DocumentError
                from .pilot_documents import _result
                result = {"contract_version": "document.v1",
                          "result": _result(attempt.request, error=DocumentError(
                              "unauthorized", "Entrevista inativa.", transient=False))}
            transient = False
    attempt.result = result
    attempt.result_version = fingerprint({"source_version": media.source_version, "result": result})
    capability_attempt = media.attempts.filter(
        capability=attempt.capability, pk__lte=attempt.pk,
    ).count()
    if transient and capability_attempt <= len(BACKOFF_SECONDS):
        attempt.state = "retrying"
        media.state = "queued"
        media.available_at = timezone.now() + timedelta(
            seconds=BACKOFF_SECONDS[capability_attempt - 1],
        )
    else:
        if result.get("contract_version") == "transcription.v1":
            succeeded = result.get("result", {}).get("status") == "succeeded"
        elif result.get("contract_version") == "document.v1":
            succeeded = result.get("result", {}).get("data", {}).get("status") == "succeeded"
        else:
            succeeded = False
        attempt.state = "applied" if succeeded else "failed"
        media.state = "succeeded" if attempt.state == "applied" else "failed"
        if channel_media and incoming.state == "media_pending":
            incoming.state = "media_processed" if succeeded else "media_failed"
            incoming.save(update_fields=["state"])
    attempt.save(update_fields=["result", "result_version", "state"])
    if media.state == "failed":
        if result.get("contract_version") == "transcription.v1":
            failure_code = result.get("result", {}).get("error_code")
        elif result.get("contract_version") == "document.v1":
            failure_code = result.get("result", {}).get("data", {}).get("error_code")
        else:
            failure_code = result.get("error_code")
    else:
        failure_code = ""
    PilotConversationMedia.objects.filter(pk=media.pk).update(
        state=media.state, available_at=media.available_at, failure_code=failure_code or "",
    )
    # The durable processing result becomes an interview source only after it
    # succeeded and while the authenticated session is still active. Keep the
    # original media row and this derived, versioned event linked; never turn
    # OCR into a patient-spoken response.
    if (media.state == "succeeded" and channel_media and incoming.state == "media_processed"
            and session.state == "in_progress"):
        source_text, pages, segments = _semantic_source(result, media.kind)
        if source_text:
            already_recorded = InterviewEvent.objects.filter(
                session=session, kind="multimodal_evidence",
                data__source_version=media.source_version,
                data__result_version=attempt.result_version,
            ).exists()
            if not already_recorded:
                InterviewEvent.objects.create(
                    session=session, actor=None, revision=None, kind="multimodal_evidence",
                    origin="whatsapp_evolution", channel_incoming=incoming,
                    data={
                        "source_kind": "patient_audio_transcript" if media.kind == "audio" else "patient_document",
                        "media_kind": media.kind, "media_id": media.pk,
                        "source_version": media.source_version,
                        "result_version": attempt.result_version,
                        "source_text": source_text[:12_000],
                        "pages": pages, "segments": segments,
                        "caption": media.metadata.get("caption") or "",
                        "mime_type": media.mime_type,
                    },
                )


def _semantic_source(envelope, kind):
    """Return bounded text and locations from a successful I8 processing result."""
    if kind == "audio":
        result = (envelope or {}).get("result", {})
        if result.get("status") != "succeeded" or not isinstance(result.get("transcript"), str):
            return "", [], []
        transcript = result["transcript"].strip()
        segments = [
            {key: item[key] for key in ("start_ms", "end_ms", "text") if key in item}
            for item in result.get("segments", []) if type(item) is dict
        ]
        return transcript, [], segments
    data = (envelope or {}).get("result", {}).get("data", {})
    if data.get("status") != "succeeded":
        return "", [], []
    pages = []
    for page in data.get("pages", []):
        if type(page) is dict and type(page.get("number")) is int and isinstance(page.get("text"), str):
            pages.append({"number": page["number"], "text": page["text"][:4_000],
                          "version": page.get("version", "")})
    text = "\n".join(f"Página {item['number']}: {item['text']}" for item in pages).strip()
    return text, pages, []


def process_media(media_id, *, transcriber=None, semantic_provider=None):
    """Run one durable job outside DB locks; repeated calls are idempotent."""
    claimed = _claim(media_id, transcriber=transcriber)
    if claimed is None:
        return False
    media, attempt, transcriber = claimed
    result, transient = _process(media, attempt, transcriber)
    _finish(media.pk, attempt.pk, result, transient)
    if not transient and result.get("contract_version") in {"transcription.v1", "document.v1"}:
        _process_media_semantic(media.pk, provider=semantic_provider)
    if media.kind in {"image", "pdf"}:
        _resume_document_recap(media.incoming.invite.session_id)
    return True


def _resume_document_recap(session_id):
    """Let E3 finish a deferred P8→P9 transition after a document job settles."""
    from .models import PilotWhatsAppInvite

    invite = PilotWhatsAppInvite.objects.select_related("operator").filter(
        session_id=session_id, active=True, state="accepted",
    ).first()
    if invite is None:
        return None
    from . import interview
    return interview.resume_after_document_processing(session_id, actor=invite.operator)


def _process_media_semantic(media_id, *, provider=None):
    """Interpret completed media through the shared durable semantic queue."""
    from . import conversational_pipeline
    from . import ai_session_gate

    media = PilotConversationMedia.objects.select_related("incoming__invite__session").filter(
        pk=media_id, state="succeeded", metadata__transport="whatsapp_evolution",
    ).first()
    if media is None:
        return False
    incoming = media.incoming
    session = incoming.invite.session
    try:
        work = conversational_pipeline.ensure_work(incoming.pk, media=media)
    except ValueError:
        return False
    claimed = conversational_pipeline.claim(work.pk)
    if claimed is None:
        work.refresh_from_db()
        return work.state in {"applied", "no_fields", "obsolete", "blocked", "needs_attention"}
    work, semantic_attempt = claimed
    if (session.state != "in_progress" or session.current_question not in {f"P{i}" for i in range(1, 9)}
            or incoming.state != "media_processed" or not incoming.invite.active
            or incoming.invite.state != "accepted"):
        conversational_pipeline.finish_attempt(
            semantic_attempt.pk, state="obsolete", failure_code="session_not_eligible",
        )
        return False
    if ai_session_gate.external_provider_selected():
        gate = ai_session_gate.active_external_gate_event(session.pk)
        if (not incoming.external_ai_identity_verified or gate is None or incoming.recorded_at < gate.created_at):
            conversational_pipeline.finish_attempt(
                semantic_attempt.pk, state="blocked", failure_code="external_ai_policy_blocked",
            )
            return False
    try:
        from .interview import interpret_multimodal_source
        interpreted = interpret_multimodal_source(
            media.pk, provider=provider, semantic_work_id=work.pk,
            semantic_attempt_id=semantic_attempt.pk,
        )
        if interpreted is False:
            latest = InterviewSession.objects.filter(pk=session.pk).first()
            if (latest and latest.state == "in_progress"
                    and latest.current_question in {f"P{i}" for i in range(1, 9)}
                    and latest.revision != semantic_attempt.expected_revision):
                next_work = conversational_pipeline.finish_attempt(
                    semantic_attempt.pk, state="retrying", failure_code="obsolete_revision",
                    retry_after=2,
                )
                PilotSemanticWork.objects.filter(pk=next_work.pk).update(expected_revision=latest.revision)
            else:
                conversational_pipeline.finish_attempt(
                    semantic_attempt.pk, state="no_fields", failure_code="no_relevant_fields",
                )
            return False
        work.refresh_from_db()
        if work.state == "processing":
            conversational_pipeline.finish_attempt(
                semantic_attempt.pk, state="applied", result={"outcome": "e3_applied"},
            )
        return True
    except Exception as error:
        # The durable queue owns retry/terminal status. Log only the safe error
        # class; provider bodies, transcript, and credentials never enter logs.
        code, retryable = conversational_pipeline.retryable_error(error)
        if retryable:
            conversational_pipeline.finish_attempt(
                semantic_attempt.pk, state="retrying", failure_code=code,
                retry_after=getattr(error, "retry_after", None),
            )
            logger.warning("pilot_media stage=semantic outcome=retry_scheduled code=%s", code)
        else:
            conversational_pipeline.finish_attempt(
                semantic_attempt.pk, state="failed", failure_code=code, terminal=True,
            )
            logger.warning("pilot_media stage=semantic outcome=needs_attention code=%s", code)
        return False


def reconcile_semantic_work(*, limit=100):
    """Recover the crash window after successful transcription/extraction."""
    from . import conversational_pipeline

    # A previous release treated a target without a question as a terminal
    # contract failure. The parser now safely ignores that non-operative hint;
    # replay those preserved sources once through the corrected contract, with
    # the existing total attempt limit and immutable attempt history intact.
    replayed = 0
    replay_ids = list(PilotSemanticWork.objects.filter(
        media__kind__in=("image", "pdf"), state="needs_attention",
        failure_code="invalid_clarification_target",
        attempt_count__lt=conversational_pipeline.MAX_ATTEMPTS,
        incoming__invite__session__state__in=("in_progress", "awaiting_confirmation"),
    ).order_by("pk").values_list("pk", flat=True)[:limit])
    for work_id in replay_ids:
        with transaction.atomic():
            work = PilotSemanticWork.objects.select_for_update().filter(
                pk=work_id, state="needs_attention", failure_code="invalid_clarification_target",
                attempt_count__lt=conversational_pipeline.MAX_ATTEMPTS,
            ).first()
            if work is None:
                continue
            work.state = "queued"
            work.failure_code = "contract_replay_after_parser_fix"
            work.available_at = timezone.now()
            work.lease_until = None
            work.completed_at = None
            work.save(update_fields=["state", "failure_code", "available_at", "lease_until", "completed_at",
                                     "updated_at"])
            replayed += 1

    candidates = PilotConversationMedia.objects.filter(
        state="succeeded", metadata__transport="whatsapp_evolution",
        incoming__state="media_processed", semantic_work_items__isnull=True,
    ).select_related("incoming__invite__session").order_by("incoming_id")[:limit]
    count = replayed
    for media in candidates:
        if media.attempts.filter(capability__in=("transcribe", "extract"), state="applied").exists():
            if InterviewEvent.objects.filter(
                session_id=media.incoming.invite.session_id, kind="multimodal_interpretation",
                data__source_version=media.source_version,
            ).exists():
                continue
            try:
                conversational_pipeline.ensure_work(media.incoming_id, media=media)
                count += 1
            except ValueError:
                continue
    return count


def _fail_unavailable_audio(media, *, code):
    with transaction.atomic():
        media = PilotConversationMedia.objects.select_for_update().select_related("incoming__invite__session").get(
            pk=media.pk,
        )
        if media.state != "queued":
            return
        incoming, session = _authorized_incoming(media.incoming_id, lock=True)
        consent_id = InterviewEvent.objects.filter(session=session, question_id="P0", kind="accepted").order_by(
            "pk",
        ).values_list("pk", flat=True).first()
        request = build_transcription_request(media, consent_event_id=str(consent_id))
        number = media.attempts.count() + 1
        attempt = PilotConversationMediaAttempt.objects.create(
            media=media, number=number, capability="transcribe", processor_id="disabled",
            processor_version="none", request=request, lease_until=timezone.now(),
            result={"contract_version": "transcription.v1", "result": {
                "contract_version": "transcription.v1", "operation": "transcribe.result",
                "request_id": request["request_id"], "session_id": request["session_id"],
                "expected_revision": request["expected_revision"], "context_id": request["context_id"],
                "source_id": request["source"]["source_id"], "source_version": request["source"]["version"],
                "status": "failed", "transcript": None, "segments": [], "error_code": code,
            }},
            state="failed",
        )
        attempt.result_version = fingerprint({"source_version": media.source_version, "result": attempt.result})
        attempt.save(update_fields=["result_version"])
        PilotConversationMedia.objects.filter(pk=media.pk).update(state="failed", failure_code=code)
        PilotWhatsAppIncoming.objects.filter(pk=incoming.pk, state="media_pending").update(state="media_failed")


def drain_media(*, media_client=None, transcriber=None, semantic_provider=None):
    # Reconcile media that completed preprocessing immediately before a worker
    # restart, then process semantic work without downloading/transcribing again.
    reconcile_semantic_work()
    now = timezone.now()
    semantic_due = PilotSemanticWork.objects.filter(media__isnull=False).filter(
        Q(state__in=("queued", "retrying"), available_at__lte=now)
        | Q(state="processing", lease_until__lte=now),
    ).order_by("incoming_id", "pk").select_related("media")
    for semantic_work in list(semantic_due[:20]):
        _process_media_semantic(semantic_work.media_id, provider=semantic_provider)
        if semantic_work.media.kind in {"image", "pdf"}:
            _resume_document_recap(semantic_work.incoming.invite.session_id)
        return True
    expired = PilotConversationMediaAttempt.objects.filter(
        state="processing", lease_until__lte=timezone.now(),
    ).order_by("pk").first()
    if expired is not None:
        with transaction.atomic():
            media = PilotConversationMedia.objects.select_for_update().get(pk=expired.media_id)
            attempt = PilotConversationMediaAttempt.objects.select_for_update().get(pk=expired.pk)
            if attempt.state == "processing" and attempt.lease_until <= timezone.now():
                if attempt.capability == "transcribe":
                    request = attempt.request
                    result = {"contract_version": "transcription.v1", "result": {
                        "contract_version": transcription_contract.VERSION, "operation": "transcribe.result",
                        "request_id": request["request_id"], "session_id": request["session_id"],
                        "expected_revision": request["expected_revision"], "context_id": request["context_id"],
                        "source_id": request["source"]["source_id"],
                        "source_version": request["source"]["version"],
                        "status": "failed", "transcript": None, "segments": [],
                        "error_code": "transient_failure",
                    }}
                else:
                    result = {"status": "failed", "error_code": "transient_failure"}
                attempt.result = result
                attempt.result_version = fingerprint({"source_version": media.source_version, "result": result})
                capability_attempt = media.attempts.filter(
                    capability=attempt.capability, pk__lte=attempt.pk,
                ).count()
                if capability_attempt <= len(BACKOFF_SECONDS):
                    attempt.state = "retrying"
                    media.state = "download_pending" if attempt.capability == "download" else "queued"
                    media.available_at = timezone.now() + timedelta(
                        seconds=BACKOFF_SECONDS[capability_attempt - 1],
                    )
                else:
                    attempt.state = "failed"
                    media.state = "failed"
                    media.failure_code = "transient_failure"
                    if media.metadata.get("transport") == "whatsapp_evolution":
                        PilotWhatsAppIncoming.objects.filter(pk=media.incoming_id, state="media_pending").update(
                            state="media_failed",
                        )
                attempt.save(update_fields=["result", "result_version", "state"])
                PilotConversationMedia.objects.filter(pk=media.pk).update(
                    state=media.state, available_at=media.available_at, failure_code=media.failure_code,
                )
        return True
    candidates = PilotConversationMedia.objects.filter(
        state__in=("download_pending", "queued"), available_at__lte=timezone.now(),
    ).select_related("incoming__invite__session").order_by("incoming_id", "pk")[:60]
    # Select the earliest runnable item per session. A queued transcription must
    # run before a later download from that same conversation, while unrelated
    # interviews remain independently processable.
    for media in candidates:
        if media.state == "download_pending":
            if media_client is not None and download_incoming_media(media.pk, media_client=media_client):
                if media.kind in {"image", "pdf"}:
                    _resume_document_recap(media.incoming.invite.session_id)
                return True
            continue
        if media.kind == "audio":
            if transcriber is None and media.metadata.get("transport") == "whatsapp_evolution":
                _fail_unavailable_audio(media, code="provider_not_configured")
                return True
            requires_gate = getattr(transcriber, "requires_external_gate", False)
            if requires_gate:
                from . import ai_session_gate
                if ai_session_gate.active_external_gate_event(media.incoming.invite.session_id) is None:
                    _fail_unavailable_audio(media, code="external_data_not_authorized")
                    return True
        if process_media(media.pk, transcriber=transcriber, semantic_provider=semantic_provider):
            return True
    return False


def read_media_result(session_id, media_id, *, actor):
    """Read a processed result only through the assigned doctor's existing E3 scope."""
    from . import interview
    session, _ = interview._session(session_id, actor, doctor_only=True)
    media = PilotConversationMedia.objects.select_related("incoming__invite__session").filter(
        pk=media_id, incoming__invite__session=session,
    ).first()
    if media is None:
        raise PermissionDenied
    attempts = media.attempts.order_by("number")
    return {"media_id": media.pk, "source_version": media.source_version, "kind": media.kind,
            "mime_type": media.mime_type, "filename": media.filename, "sha256": media.sha256,
            "size_bytes": media.size_bytes, "received_at": media.received_at,
            "state": media.state, "attempts": [
                {"number": item.number, "capability": item.capability, "state": item.state,
                 "result_version": item.result_version, "result": item.result}
                for item in attempts
            ]}


def read_media_original(session_id, media_id, *, actor):
    """Return original bytes only after E3's existing assigned-doctor check."""
    from . import interview
    session, _ = interview._session(session_id, actor, doctor_only=True)
    media = PilotConversationMedia.objects.filter(
        pk=media_id, incoming__invite__session=session,
    ).first()
    if media is None:
        raise PermissionDenied
    try:
        content = private_media_store.read_blob(media.blob_ref, size_bytes=media.size_bytes, sha256=media.sha256)
    except private_media_store.PrivateMediaError:
        raise MediaInputError("original_unavailable") from None
    return {"filename": media.filename, "mime_type": media.mime_type, "size_bytes": media.size_bytes,
            "sha256": media.sha256, "source_version": media.source_version, "content": content}


def resolve_ai_media(consultation_id, source):
    """Load one successfully processed image/PDF only for its exact consultation source."""
    if (type(consultation_id) is not int or consultation_id <= 0 or type(source) is not dict
            or type(source.get("source_id")) is not int or type(source.get("version")) is not str
            or type(source.get("media")) is not dict):
        raise MediaInputError("invalid_ai_media_reference")
    descriptor = source["media"]
    media = PilotConversationMedia.objects.filter(
        pk=source["source_id"], source_version=source["version"],
        blob_ref=descriptor.get("reference"), mime_type=descriptor.get("mime_type"),
        filename=descriptor.get("filename"), size_bytes=descriptor.get("size_bytes"),
        kind=source.get("kind"), state="succeeded",
        incoming__invite__session__consultation_id=consultation_id,
        incoming__invite__session__state__in=("in_progress", "awaiting_confirmation", "completed"),
    ).first()
    if media is None or media.kind not in {"image", "pdf"}:
        raise MediaInputError("invalid_ai_media_reference")
    try:
        return private_media_store.read_blob(media.blob_ref, size_bytes=media.size_bytes, sha256=media.sha256)
    except private_media_store.PrivateMediaError:
        raise MediaInputError("ai_media_unavailable") from None
