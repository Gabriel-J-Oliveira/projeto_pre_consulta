"""Durable media intake and processing ports for authenticated E4 inputs.

The channel adapter supplies bytes only after webhook authentication, identity
resolution and E3 consent. Storage and processors are deliberately separate;
this module never calls a provider or mutates interview state.
"""
from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256
import re
from typing import Protocol
from uuid import uuid4

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.utils import timezone

from . import document_extraction, private_media_store, transcription_contract
from .models import (InterviewEvent, InterviewSession, PilotConversationMedia,
                     PilotConversationMediaAttempt, PilotWhatsAppIncoming)
from .pilot_contracts import fingerprint, validate
from .pilot_contracts.specifications import MAX_FILE_BYTES

BACKOFF_SECONDS = (5, 30)
LEASE_SECONDS = document_extraction.DEADLINE_SECONDS + 30
FILENAME = re.compile(r"[^/\\\x00-\x1f\x7f]{1,180}\Z")


class MediaInputError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__("Entrada multimodal inválida ou fora do escopo.")


class MediaProcessingError(Exception):
    def __init__(self, code="transient_failure", *, transient=True):
        self.code = code if code in {"provider_unavailable", "transient_failure", "unsupported_media",
                                     "invalid_audio", "transcription_failed"} else "transient_failure"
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


def _media_kind(data):
    detected = None
    if data.startswith(b"%PDF-"):
        detected = ("pdf", "application/pdf")
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        detected = ("image", "image/png")
    elif data.startswith(b"\xff\xd8\xff"):
        detected = ("image", "image/jpeg")
    elif data.startswith(b"ID3") or len(data) >= 2 and data[0] == 0xff and data[1] & 0xe0 == 0xe0:
        detected = ("audio", "audio/mpeg")
    elif data.startswith(b"OggS"):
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
    prior = PilotConversationMedia.objects.filter(
        incoming__invite__session=session, incoming__pk__lt=media.incoming_id,
        state__in=("queued", "processing"),
    ).exists()
    if prior:
        return None
    number = media.attempts.count() + 1
    if number > len(BACKOFF_SECONDS) + 1:
        return None
    if media.kind == "audio":
        consent_id = InterviewEvent.objects.filter(session=session, question_id="P0", kind="accepted").order_by("pk").values_list(
            "pk", flat=True,
        ).first()
        request = build_transcription_request(media, consent_event_id=consent_id)
        processor_id, processor_version, capability = transcriber.processor_id, transcriber.processor_version, "transcribe"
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
    attempt.result = result
    attempt.result_version = fingerprint({"source_version": media.source_version, "result": result})
    if transient and attempt.number <= len(BACKOFF_SECONDS):
        attempt.state = "retrying"
        media.state = "queued"
        media.available_at = timezone.now() + timedelta(
            seconds=BACKOFF_SECONDS[attempt.number - 1],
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
    attempt.save(update_fields=["result", "result_version", "state"])
    PilotConversationMedia.objects.filter(pk=media.pk).update(state=media.state, available_at=media.available_at)


def process_media(media_id, *, transcriber=None):
    """Run one durable job outside DB locks; repeated calls are idempotent."""
    claimed = _claim(media_id, transcriber=transcriber)
    if claimed is None:
        return False
    media, attempt, transcriber = claimed
    result, transient = _process(media, attempt, transcriber)
    _finish(media.pk, attempt.pk, result, transient)
    return True


def drain_media(*, transcriber=None):
    expired = PilotConversationMediaAttempt.objects.filter(
        state="processing", lease_until__lte=timezone.now(),
    ).order_by("pk").first()
    if expired is not None:
        with transaction.atomic():
            media = PilotConversationMedia.objects.select_for_update().get(pk=expired.media_id)
            attempt = PilotConversationMediaAttempt.objects.select_for_update().get(pk=expired.pk)
            if attempt.state == "processing" and attempt.lease_until <= timezone.now():
                result = {"status": "failed", "error_code": "transient_failure"}
                attempt.result = result
                attempt.result_version = fingerprint({"source_version": media.source_version, "result": result})
                if attempt.number <= len(BACKOFF_SECONDS):
                    attempt.state = "retrying"
                    media.state = "queued"
                    media.available_at = timezone.now() + timedelta(seconds=BACKOFF_SECONDS[attempt.number - 1])
                else:
                    attempt.state = "failed"
                    media.state = "failed"
                attempt.save(update_fields=["result", "result_version", "state"])
                PilotConversationMedia.objects.filter(pk=media.pk).update(
                    state=media.state, available_at=media.available_at,
                )
        return True
    candidates = PilotConversationMedia.objects.filter(state="queued", available_at__lte=timezone.now())
    # An unconfigured audio adapter must not block unrelated patients' PDF/image
    # jobs. Per-session ordering remains enforced by _claim(), so a later item
    # from the same interview still waits behind the audio item.
    if transcriber is None:
        candidates = candidates.exclude(kind="audio")
    media_id = candidates.order_by("incoming_id", "pk").values_list("pk", flat=True).first()
    return bool(media_id and process_media(media_id, transcriber=transcriber))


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
