"""Private registration and durable extraction of fictitious pilot documents."""
from datetime import timedelta
from hashlib import sha256
from uuid import uuid4

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from . import interview
from .document_extraction import DEADLINE_SECONDS, EXTRACTOR, DocumentError, extract_pages, media_type
from .models import InterviewSession, PilotDocument, PilotDocumentAttempt, PilotDocumentVersion
from . import private_media_store
from .pilot_contracts import fingerprint, validate, validate_pair
from .pilot_contracts.specifications import MAX_FILE_BYTES

BACKOFF = (5, 30)
LEASE = timedelta(seconds=DEADLINE_SECONDS + 30)
REJECTED_CODES = {"malformed_document", "unsupported_media", "size_limit"}


def _blob_path(reference):
    try:
        return private_media_store.blob_path(reference)
    except private_media_store.PrivateMediaError as error:
        unavailable = str(error) == "private_store_unavailable"
        raise DocumentError("provider_unavailable" if unavailable else "invalid_provenance",
                            "Volume privado do piloto indisponível." if unavailable
                            else "Referência de arquivo inválida.", transient=unavailable) from None


def _p7(session):
    return (session.state == "in_progress" and session.current_question == "P7"
            and session.question_state in interview.WAITING_STATES)


def _snapshot_open(session):
    return (session.state == "in_progress" or
            session.state == "paused" and session.resume_state == "in_progress")


def _document_reference(version):
    return {"document_id": version.document_id, "version": version.version, "status": version.state}


def _update_manifest(session, version):
    document = _document_reference(version)
    for index, existing in enumerate(session.documents):
        if existing["document_id"] == version.document_id:
            session.documents[index] = document
            return
    session.documents.append(document)


def _request(version, attempt):
    return validate({
        "contract_version": "document.v1", "operation": "process.request",
        "request_id": f"doc-{version.pk}-{attempt}",
        "session_id": version.document.session_id, "expected_revision": version.document.session.revision,
        "data": {
            "document_id": version.document_id, "version": version.version, "extractor": EXTRACTOR,
            "attempt": attempt, "media": {
                "reference": version.blob_ref, "mime_type": version.mime_type, "filename": version.filename,
                "size_bytes": version.size_bytes, "sha256": version.sha256,
            },
        },
    })


def register_document(session_id, *, actor, expected_revision, upload, filename, declared_type, document_id=None):
    """Queue a bounded stream at P7, or replace a known version after closure."""
    path = None
    try:
        with transaction.atomic():
            session, actor = interview._locked(session_id, actor, expected_revision, doctor_only=True)
            interview._require(_p7(session) or document_id is not None and session.state == "completed")
            data = upload.read(MAX_FILE_BYTES + 1)
            mime = media_type(data)
            if mime != declared_type:
                raise DocumentError("unsupported_media", "Tipo declarado difere do arquivo recebido.")
            digest = sha256(data).hexdigest()
            if document_id is None:
                document = PilotDocument.objects.create(session=session)
            else:
                document = PilotDocument.objects.select_related("current_version").filter(
                    pk=document_id, session=session,
                ).first()
                if document is None:
                    raise PermissionDenied
                old = document.current_version
                if old.sha256 == digest:
                    return _document_reference(old)
                old.state = "superseded"
                old.save(update_fields=["state"])
            ref = uuid4().hex
            version = PilotDocumentVersion.objects.create(
                document=document, operator=actor, version=fingerprint({"blob": ref, "sha256": digest}),
                blob_ref=ref, sha256=digest, filename=filename, mime_type=mime, size_bytes=len(data),
            )
            _request(version, 1)  # Validate metadata before writing any bytes.
            target = _blob_path(ref)
            try:
                private_media_store.write_blob(ref, data)
            except private_media_store.PrivateMediaError as error:
                raise DocumentError("provider_unavailable", "Volume privado do piloto indisponível.",
                                    transient=True) from error
            path = target
            document.current_version = version
            document.save(update_fields=["current_version"])
            late = not _snapshot_open(session)
            if not late:
                _update_manifest(session, version)
            interview._event(
                session, actor, "document_queued" if document_id is None else "document_replaced",
                question_id="P7", data=_document_reference(version), late=late,
            )
            if not late:
                interview._finish(session)
            elif session.state == "completed":
                # The replacement is durable and current before E8 invalidates any
                # candidate/publication. The session row was locked first above.
                from .pilot_publication import record_document_change_locked
                record_document_change_locked(
                    session, version,
                    result_version=fingerprint({"document_version": version.version, "state": version.state}),
                    source_ids=[version.pk], change_type="replaced",
                )
            return _document_reference(version)
    except Exception:
        if path is not None:
            private_media_store.remove_blob(path.name)
        raise


def read_document(session_id, document_id, *, actor):
    """Read only the current version with the assigned doctor's authorization."""
    session, _ = interview._session(session_id, actor, doctor_only=True)
    document = PilotDocument.objects.select_related("current_version").filter(
        pk=document_id, session=session,
    ).first()
    if document is None:
        raise PermissionDenied
    version = document.current_version
    latest = version.attempts.exclude(state="superseded").order_by("-number").first()
    return {
        **_document_reference(version), "filename": version.filename, "mime_type": version.mime_type,
        "sha256": version.sha256, "attempt": latest.number if latest else 0,
        "result_version": latest.result_version if latest else "", "result": latest.result if latest else None,
    }


def _result(request, *, error=None, pages=None, ocr_pages=()):
    status = "succeeded"
    limitations = [f"OCR local na página {number}." for number in ocr_pages[:19]]
    if len(ocr_pages) > 19:
        limitations.append(f"O OCR também foi utilizado em mais {len(ocr_pages) - 19} páginas.")
    if error is not None:
        status = "rejected" if error.code in REJECTED_CODES else "failed"
        limitations = [str(error)]
    inputs = request["data"]
    return validate_pair(request, {
        **request, "operation": "process.result",
        "data": {
            "document_id": inputs["document_id"], "version": inputs["version"],
            "extractor": inputs["extractor"], "attempt": inputs["attempt"], "status": status,
            "pages": pages or [], "error_code": error.code if error else None, "limitations": limitations,
        },
    })


def _extract(request):
    media = request["data"]["media"]
    try:
        try:
            data = private_media_store.read_blob(media["reference"], size_bytes=media["size_bytes"],
                                                 sha256=media["sha256"])
        except private_media_store.PrivateMediaError as error:
            unavailable = str(error) == "private_store_unavailable"
            raise DocumentError("transient_failure" if unavailable else "invalid_provenance",
                                "O arquivo privado não pôde ser verificado.", transient=unavailable) from None
        pages, ocr_pages = extract_pages(data, media["mime_type"], request["data"]["version"])
    except DocumentError as error:
        return _result(request, error=error), error.transient
    except OSError:
        error = DocumentError("transient_failure", "O arquivo privado não pôde ser lido.", transient=True)
        return _result(request, error=error), error.transient
    return _result(request, pages=pages, ocr_pages=ocr_pages), False


def _locked_version(version_id):
    session_id = PilotDocumentVersion.objects.values_list("document__session_id", flat=True).get(pk=version_id)
    session = InterviewSession.objects.select_for_update().get(pk=session_id)
    version = PilotDocumentVersion.objects.select_related("document", "operator").get(pk=version_id)
    return session, version


def _authorized_processing(session, version):
    if session.state in {"cancelled", "declined"}:
        raise PermissionDenied
    interview._session(session.pk, version.operator, doctor_only=True)


def _finish_attempt(session, version, attempt, result, transient):
    if attempt.state != "processing":
        return
    current = version.document.current_version_id == version.pk
    if current:
        try:
            _authorized_processing(session, version)
        except PermissionDenied:
            result = _result(attempt.request, error=DocumentError("unauthorized", "Operador sem acesso."))
            transient = False
    attempt.result = result
    attempt.result_version = fingerprint({"version": version.version, "result": result["data"]})
    if not current:
        attempt.state = "superseded"
    elif transient and attempt.number <= len(BACKOFF):
        attempt.state = "retrying"
        version.state = "queued"
        version.available_at = timezone.now() + timedelta(seconds=BACKOFF[attempt.number - 1])
    else:
        attempt.state = "applied"
        version.state = result["data"]["status"]
    attempt.save(update_fields=["result", "result_version", "state"])
    if not current:
        return
    version.save(update_fields=["state", "available_at"])
    late = not _snapshot_open(session)
    if not late:
        _update_manifest(session, version)
    interview._event(
        session, version.operator, "document_processed", question_id="P7", late=late,
        data={**_document_reference(version), "attempt": attempt.number,
              "result_version": attempt.result_version, "error_code": result["data"]["error_code"]},
    )
    if not late:
        interview._finish(session)
    elif session.state == "completed":
        # Invalidation is committed atomically with the persisted result and its
        # E7 event, including a terminal failure that changes acknowledged gaps.
        from .pilot_publication import record_document_change_locked
        record_document_change_locked(
            session, version, result_version=attempt.result_version,
            source_ids=[attempt.pk], change_type="added",
        )


@transaction.atomic
def _claim(version_id):
    session, version = _locked_version(version_id)
    if version.document.current_version_id != version.pk:
        return None
    now = timezone.now()
    previous = version.attempts.order_by("-number").first()
    if version.state == "processing":
        if previous is not None and previous.state == "processing" and previous.lease_until <= now:
            error = DocumentError("transient_failure", "A tentativa anterior foi interrompida.", transient=True)
            _finish_attempt(session, version, previous, _result(previous.request, error=error), True)
        return None
    if version.state != "queued" or version.available_at > now:
        return None
    number = previous.number + 1 if previous else 1
    attempt = version.attempts.create(number=number, request=_request(version, number), lease_until=now + LEASE)
    try:
        _authorized_processing(session, version)
    except PermissionDenied:
        _finish_attempt(session, version, attempt, _result(
            attempt.request, error=DocumentError("unauthorized", "Operador sem acesso."),
        ), False)
        return None
    version.state = "processing"
    version.save(update_fields=["state"])
    return attempt


@transaction.atomic
def _complete(version_id, attempt_id, result, transient):
    session, version = _locked_version(version_id)
    attempt = version.attempts.get(pk=attempt_id)
    _finish_attempt(session, version, attempt, validate_pair(attempt.request, result), transient)


def drain():
    """Perform one durable job outside the transaction that claimed it."""
    now = timezone.now()
    # Expired obsolete attempts are also swept so substitutions never leave a claim open.
    expired = PilotDocumentAttempt.objects.filter(state="processing", lease_until__lte=now).order_by("pk").first()
    if expired is not None:
        error = DocumentError("transient_failure", "A tentativa anterior foi interrompida.", transient=True)
        _complete(expired.document_version_id, expired.pk, _result(expired.request, error=error), True)
        return
    version_id = PilotDocumentVersion.objects.filter(state="queued", available_at__lte=now).order_by(
        "available_at", "pk",
    ).values_list("pk", flat=True).first()
    if version_id is None:
        return
    attempt = _claim(version_id)
    if attempt is not None:
        result, transient = _extract(attempt.request)
        _complete(version_id, attempt.pk, result, transient)
