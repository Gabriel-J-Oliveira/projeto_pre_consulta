"""Versioned publication and medical review for the E3-E7 pilot.

This domain is deliberately separate from ``publication.py`` and the legacy
``ClinicalPublication`` simulated pre-AI flow. It never calls an AI/channel
provider. All mutations serialize on InterviewSession, the same first lock used
by the E7 document worker.
"""
from copy import deepcopy
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from . import interview
from .models import (
    Consultation, Doctor, InterviewEvent, InterviewSession, MedicalCorrection, MedicalReview,
    OperationalEvent, PilotDocument, PilotDocumentAttempt, PilotEvidenceContext,
    PilotPublication, PilotPublicationCandidate, PilotPublicationEvent,
    PilotConversationMedia, PilotConversationMediaAttempt,
)
from .pilot_contracts import PilotContractError, fingerprint, validate

PENDING_DOCUMENT_STATES = {"received", "queued", "processing"}
FAILED_DOCUMENT_STATES = {"failed", "rejected"}


class PilotPublicationError(ValidationError):
    """Sanitized domain error. ``code`` is safe to map to an E8 contract error."""


def _fail(code="invalid_contract"):
    messages = {
        "invalid_contract": "A operação de publicação não é válida.",
        "stale_revision": "A revisão mudou. Atualize a página e tente novamente.",
        "context_mismatch": "As evidências mudaram. Gere um candidato atualizado.",
        "invalid_provenance": "Uma referência de evidência não pôde ser confirmada.",
        "unauthorized": "A operação não está disponível para este usuário.",
    }
    raise PilotPublicationError(messages.get(code, messages["invalid_contract"]), code=code)


def _actor_locked(actor):
    if not actor or not getattr(actor, "is_authenticated", False) or not actor.pk:
        raise PermissionDenied
    current = get_user_model().objects.select_for_update().filter(pk=actor.pk, is_active=True).first()
    if current is None:
        raise PermissionDenied
    return current


def _session_locked(session_id, actor, expected_revision=None):
    actor = _actor_locked(actor)
    session = InterviewSession.objects.select_for_update().select_related("consultation").filter(pk=session_id).first()
    if session is None:
        raise PermissionDenied
    consultation = Consultation.objects.select_for_update().get(pk=session.consultation_id)
    doctor = Doctor.objects.select_for_update().filter(user=actor).first()
    if doctor is None or consultation.doctor_id != doctor.pk:
        raise PermissionDenied
    membership = Doctor.clinics.through.objects.select_for_update().filter(
        doctor_id=doctor.pk, clinic_id=consultation.clinic_id,
    ).exists()
    if not membership:
        raise PermissionDenied
    session.consultation = consultation
    if expected_revision is not None and (type(expected_revision) is not int
                                           or expected_revision != session.revision):
        _fail("stale_revision")
    return session, actor


def _event_version(event):
    return fingerprint({
        "session_id": event.session_id, "question_id": event.question_id,
        "revision": event.revision, "kind": event.kind, "data": event.data,
    })


def _answer_content(session):
    answers = []
    evidence = []
    source_events = []
    for question_id, answer in sorted(session.answers.items()):
        resolved = deepcopy(answer)
        event_refs = []
        for reference in answer.get("references", []):
            event = InterviewEvent.objects.filter(pk=reference.get("source_id"), session=session).first()
            if event is None or _event_version(event) != reference.get("version"):
                _fail("invalid_provenance")
            event_refs.append({
                "source_id": event.pk, "version": reference["version"],
                "question_id": event.question_id, "kind": event.kind,
                "origin": "interview.v1", "event_revision": event.revision,
            })
            evidence.append({"kind": "interview_event", **event_refs[-1]})
            source_events.append({"source_id": event.pk, "version": reference["version"],
                                 "kind": event.kind, "question_id": event.question_id,
                                 "data": deepcopy(event.data)})
            if event.kind == "response" and event.question_id == question_id and "structured_fields" not in resolved:
                resolved["structured_fields"] = deepcopy(event.data.get("fields", {}))
                resolved["routine_visit"] = bool(event.data.get("routine_visit", False))
        resolved["references"] = event_refs
        answers.append(resolved)
    closure = deepcopy(session.closure or {})
    confirmation = closure.get("confirmation_reference")
    if (session.state != "completed" or not confirmation
            or closure.get("confirmed_recap_version") != session.recap_version):
        _fail("context_mismatch")
    event = InterviewEvent.objects.filter(pk=confirmation.get("source_id"), session=session).first()
    if (event is None or event.kind != "confirmed" or event.question_id != "P9"
            or _event_version(event) != confirmation.get("version")):
        _fail("invalid_provenance")
    evidence.append({"kind": "p9_confirmation", "source_id": event.pk,
                     "version": confirmation["version"], "origin": "interview.v1"})
    source_events.append({"source_id": event.pk, "version": confirmation["version"],
                          "kind": event.kind, "question_id": event.question_id,
                          "data": deepcopy(event.data)})
    return answers, closure, evidence, source_events


def _documents(session):
    documents = []
    evidence = []
    pending = []
    failed = []
    for document in PilotDocument.objects.filter(session=session).select_related("current_version").order_by("pk"):
        version = document.current_version
        if version is None:
            continue
        attempt = (PilotDocumentAttempt.objects.filter(document_version=version, state="applied")
                   .order_by("-number").first())
        result = attempt.result.get("data", {}) if attempt and attempt.result else {}
        entry = {
            "document_id": document.pk, "version": version.version, "state": version.state,
            "mime_type": version.mime_type, "filename": version.filename,
            "sha256": version.sha256, "attempt_id": attempt.pk if attempt else None,
            "result_version": attempt.result_version if attempt and attempt.result_version else None,
            "pages": deepcopy(result.get("pages", [])) if version.state == "succeeded" else [],
            "limitations": deepcopy(result.get("limitations", [])),
        }
        documents.append(entry)
        if version.state in PENDING_DOCUMENT_STATES | FAILED_DOCUMENT_STATES:
            gap = {"document_id": document.pk, "version": version.version, "status": version.state}
            (pending if version.state in PENDING_DOCUMENT_STATES else failed).append(gap)
        if version.state == "succeeded":
            if not attempt or not attempt.result_version or not result.get("pages"):
                _fail("invalid_provenance")
            for page in result["pages"]:
                page_ref = fingerprint({"attempt_id": attempt.pk, "result_version": attempt.result_version,
                                        "document_version": version.version, "page": page})
                evidence.append({
                    "kind": "document_page", "source_id": attempt.pk, "version": page_ref,
                    "document_id": document.pk, "document_version": version.version,
                    "result_version": attempt.result_version, "page": page["number"],
                    "origin": "document.v1",
                })
        elif attempt and attempt.result_version:
            evidence.append({"kind": "document_result", "source_id": attempt.pk,
                             "version": attempt.result_version, "document_id": document.pk,
                             "document_version": version.version, "origin": "document.v1"})
        else:
            evidence.append({"kind": "document_version", "source_id": version.pk,
                             "version": version.version, "document_id": document.pk,
                             "origin": "document.v1"})
    return documents, evidence, pending, failed


def _conversation_media(session):
    """Versioned evidence from WhatsApp audio, images and PDFs, kept by origin."""
    items, evidence, pending, failed = [], [], [], []
    for media in PilotConversationMedia.objects.filter(
        incoming__invite__session=session,
    ).order_by("incoming_id", "pk"):
        attempt = media.attempts.filter(state="applied").order_by("-number").first()
        result = attempt.result if attempt and attempt.result else {}
        payload = result.get("result", {}) if result else {}
        if media.kind == "audio":
            data = payload if payload.get("contract_version") == "transcription.v1" else {}
            extracted = {"transcript": data.get("transcript") if data.get("status") == "succeeded" else None,
                         "segments": deepcopy(data.get("segments", [])) if data.get("status") == "succeeded" else []}
        else:
            data = payload.get("data", {}) if payload.get("contract_version") == "document.v1" else {}
            extracted = {"pages": deepcopy(data.get("pages", [])) if data.get("status") == "succeeded" else [],
                         "limitations": deepcopy(data.get("limitations", []))}
        state = media.state
        items.append({
            "media_id": media.pk, "source_version": media.source_version, "kind": media.kind,
            "state": state, "mime_type": media.mime_type, "filename": media.filename,
            "sha256": media.sha256, "received_at": media.received_at.isoformat(),
            "caption": media.metadata.get("caption") or "", "extraction": extracted,
            "attempt_id": attempt.pk if attempt else None,
            "result_version": attempt.result_version if attempt else None,
        })
        if state in {"download_pending", "downloading", "queued", "processing"}:
            pending.append({"media_id": media.pk, "version": media.source_version, "status": "pending"})
        elif state in {"failed", "rejected"}:
            failed.append({"media_id": media.pk, "version": media.source_version, "status": "failed"})
        ref = {"kind": "conversation_media", "source_id": media.pk,
               "version": media.source_version, "media_kind": media.kind,
               "result_version": attempt.result_version if attempt else None,
               "origin": "transcription.v1" if media.kind == "audio" else "document.v1"}
        evidence.append(ref)
        if attempt and attempt.result_version:
            evidence.append({**ref, "kind": "conversation_media_result", "source_id": attempt.pk})
    return items, evidence, pending, failed


def _material(session):
    answers, closure, answer_refs, source_events = _answer_content(session)
    documents, document_refs, pending, failed = _documents(session)
    conversation_media, media_refs, pending_media, failed_media = _conversation_media(session)
    # There is no approved semantic contradiction detector. Preserve both origins
    # side by side and mark each question/document comparison for the physician.
    comparisons = [
        {"question_id": answer["question_id"], "document_id": doc["document_id"],
         "answer_references": answer["references"],
         "document_references": [ref for ref in document_refs if ref.get("document_id") == doc["document_id"]],
         "assessment": "requires_medical_comparison"}
        for answer in answers for doc in documents
    ]
    content = {
        "schema": "pilot-publication-candidate.v1", "session_id": session.pk,
        "script": deepcopy(session.script.get("script", {})),
        "interview_revision": session.revision,
        "confirmed_recap_version": closure["confirmed_recap_version"],
        "confirmed_at": closure["confirmed_at"], "confirmation": closure["confirmation_reference"],
        "answers": answers, "source_events": source_events,
        "documents": documents, "conversation_media": conversation_media,
        "comparisons": comparisons,
    }
    evidence = answer_refs + document_refs + media_refs
    material_content = deepcopy(content)
    for document in material_content["documents"]:
        if document["state"] in PENDING_DOCUMENT_STATES:
            document["state"] = "pending"
        elif document["state"] in FAILED_DOCUMENT_STATES:
            document["state"] = "failed"
    material_pending = [{**item, "status": "pending"} for item in pending]
    material_failed = [{**item, "status": "failed"} for item in failed]
    material_content["conversation_media"] = [
        {**item, "state": "pending" if item["state"] in {"download_pending", "downloading", "queued", "processing"}
         else item["state"]}
        for item in material_content["conversation_media"]
    ]
    # queued/processing/retry counters are operational; only content or a change
    # between pending, failed and succeeded changes the publication context.
    context = fingerprint({"content": material_content, "evidence": evidence,
                           "pending_documents": material_pending, "failed_documents": material_failed,
                           "pending_conversation_media": pending_media, "failed_conversation_media": failed_media})
    return content, evidence, pending, failed, context, pending_media, failed_media


def _invalidate_for_context(session, context_id, *, actor=None, origin="publication_service"):
    current = PilotEvidenceContext.objects.select_for_update().filter(session=session).first()
    if current is None:
        current = PilotEvidenceContext.objects.create(session=session, revision=0, context_id=context_id)
        return current, False
    if current.context_id == context_id:
        return current, False
    previous = current.context_id
    current.revision += 1
    current.context_id = context_id
    current.save(update_fields=["revision", "context_id", "updated_at"])
    PilotPublicationCandidate.objects.filter(session=session, state=PilotPublicationCandidate.CURRENT).update(
        state=PilotPublicationCandidate.SUPERSEDED)
    PilotPublication.objects.filter(session=session, state=PilotPublication.CURRENT).update(
        state=PilotPublication.REVALIDATION)
    PilotPublicationEvent.objects.create(
        session=session, actor=actor, action="context_changed", origin=origin,
        data={"previous_context": previous, "current_context": context_id,
              "evidence_revision": current.revision},
    )
    return current, True


def sync_evidence_context_locked(session, *, actor=None, origin="publication_service"):
    """Reconcile persisted E7 results with the tracked context under the session lock."""
    _content, _refs, _pending, _failed, context_id, _pending_media, _failed_media = _material(session)
    context, changed = _invalidate_for_context(session, context_id, actor=actor, origin=origin)
    return context, changed


def record_document_change_locked(session, version, *, result_version, source_ids, change_type):
    """E7 hook: call after its document result/version is persisted, with session locked."""
    if session.state != "completed":
        return None
    _content, refs, _pending, _failed, context_id, _pending_media, _failed_media = _material(session)
    old = PilotEvidenceContext.objects.select_for_update().filter(session=session).first()
    previous = old.context_id if old else None
    context, changed = _invalidate_for_context(session, context_id, actor=version.operator,
                                               origin="document_processing")
    if old is not None and not changed:
        return None
    source_ids = sorted({int(value) for value in source_ids}) or [version.pk]
    request = validate({
        "contract_version": "evidence.v1", "operation": "changed",
        "request_id": f"evidence-{uuid4().hex}", "session_id": session.pk,
        "expected_revision": session.revision,
        "data": {"document_id": version.document_id, "document_version": version.version,
                 "result_version": result_version, "source_ids": source_ids,
                 "previous_context": previous, "current_context": context.context_id,
                 "change_type": change_type},
    })
    PilotPublicationEvent.objects.create(
        session=session, actor=version.operator, action="evidence_changed", origin="document_processing",
        data=request,
    )
    return request


def build_candidate(session_id, *, actor, expected_revision):
    with transaction.atomic():
        session, actor = _session_locked(session_id, actor, expected_revision)
        if session.state != "completed":
            _fail("context_mismatch")
        content, evidence, pending, failed, fingerprint_value, pending_media, failed_media = _material(session)
        context, _changed = _invalidate_for_context(session, fingerprint_value, actor=actor)
        current = PilotPublicationCandidate.objects.filter(
            session=session, state=PilotPublicationCandidate.CURRENT,
        ).first()
        candidate_version = fingerprint({"content": content, "evidence": evidence,
                                         "gaps": {"pending_documents": pending, "failed_documents": failed,
                                                  "pending_conversation_media": pending_media,
                                                  "failed_conversation_media": failed_media},
                                         "context_id": context.context_id, "evidence_revision": context.revision})
        if (current and current.context_id == context.context_id
                and current.evidence_revision == context.revision and current.version == candidate_version):
            return current
        if current:
            current.state = PilotPublicationCandidate.SUPERSEDED
            current.save(update_fields=["state"])
        number = (session.publication_candidates.order_by("-number").values_list("number", flat=True).first() or 0) + 1
        candidate = PilotPublicationCandidate.objects.create(
            session=session, number=number, version=candidate_version, context_id=context.context_id,
            evidence_revision=context.revision, interview_revision=session.revision,
            content=content, evidence=evidence,
            gaps={"pending_documents": pending, "failed_documents": failed,
                  "pending_conversation_media": pending_media, "failed_conversation_media": failed_media},
            created_by=actor,
        )
        PilotPublicationEvent.objects.create(
            session=session, candidate=candidate, actor=actor, action="candidate_built",
            origin="publication_service", data={"candidate_version": candidate.version,
                                                  "context_id": candidate.context_id,
                                                  "evidence_revision": candidate.evidence_revision},
        )
        return candidate


def _gap_lists(candidate):
    return (candidate.gaps.get("pending_documents", []), candidate.gaps.get("failed_documents", []))


def _validate_acknowledgements(pending, failed, acknowledged):
    if type(acknowledged) is not list or any(
        type(item) is not dict or set(item) != {"document_id", "version", "status"}
        or type(item.get("document_id")) is not int or type(item.get("version")) is not str
        or item.get("status") not in {"received", "queued", "processing", "succeeded", "failed", "rejected"}
        for item in acknowledged
    ):
        _fail("invalid_contract")
    expected = sorted(pending + failed, key=lambda item: (item["document_id"], item["version"], item["status"]))
    supplied = sorted(acknowledged, key=lambda item: (item["document_id"], item["version"], item["status"]))
    if expected != supplied:
        _fail("context_mismatch")
    return expected


def publish_candidate(session_id, candidate_id, *, actor, expected_revision, acknowledged_documents):
    stale_context = False
    publication = None
    with transaction.atomic():
        session, actor = _session_locked(session_id, actor, expected_revision)
        if session.state != "completed":
            _fail("context_mismatch")
        candidate = PilotPublicationCandidate.objects.select_for_update().filter(
            pk=candidate_id, session=session, state=PilotPublicationCandidate.CURRENT,
        ).first()
        if candidate is None:
            _fail("context_mismatch")
        content, evidence, pending, failed, current_context, pending_media, failed_media = _material(session)
        context, _changed = _invalidate_for_context(session, current_context, actor=actor)
        if (candidate.context_id != context.context_id or candidate.evidence_revision != context.revision
                or candidate.interview_revision != session.revision
                or candidate.version != fingerprint({"content": content, "evidence": evidence,
                    "gaps": {"pending_documents": pending, "failed_documents": failed,
                            "pending_conversation_media": pending_media,
                            "failed_conversation_media": failed_media},
                    "context_id": context.context_id, "evidence_revision": context.revision})):
            stale_context = True
        if not stale_context:
            acknowledged = _validate_acknowledgements(pending, failed, acknowledged_documents)
            partial = bool(pending or failed or pending_media or failed_media)
            previous = session.pilot_publications.order_by("-revision").first()
            if previous:
                if session.consultation.status != Consultation.STATUS_READY:
                    _fail("context_mismatch")
                if previous.state == PilotPublication.CURRENT:
                    _fail("context_mismatch")
            elif session.consultation.status != Consultation.STATUS_COMPLETED:
                _fail("context_mismatch")
            if not stale_context:
                envelope = validate({
                    "contract_version": "publication.v1", "operation": "publish",
                    "request_id": f"publication-{uuid4().hex}", "session_id": session.pk,
                    "expected_revision": session.revision,
                    "data": {"candidate_id": candidate.pk, "candidate_version": candidate.version,
                             "candidate_context": candidate.context_id,
                             "previous_publication": ({"publication_id": previous.pk, "revision": previous.revision}
                                                       if previous else None),
                             "expected_evidence_revision": context.revision, "partial": partial,
                             "pending_documents": pending, "failed_documents": failed,
                             "acknowledged_documents": acknowledged},
                })
                revision = (session.pilot_publications.order_by("-revision").values_list(
                    "revision", flat=True).first() or 0) + 1
                publication = PilotPublication.objects.create(
                    session=session, candidate=candidate, revision=revision, state=PilotPublication.CURRENT,
                    partial=partial, evidence_revision=context.revision, context_id=context.context_id,
                    candidate_version=candidate.version, content_snapshot=deepcopy(content),
                    evidence_snapshot=deepcopy(evidence), gaps_snapshot={"pending_documents": pending,
                                                                       "failed_documents": failed},
                    acknowledged_documents=acknowledged, published_by=actor,
                )
                review = MedicalReview.objects.create(publication=publication)
                if session.consultation.status == Consultation.STATUS_COMPLETED:
                    consultation = session.consultation
                    consultation.status = Consultation.STATUS_READY
                    consultation.save(update_fields=["status"])
                    OperationalEvent.objects.create(
                        consultation=consultation, event_key=f"pilot-pub-{uuid4().hex}",
                        kind=OperationalEvent.KIND_READY, occurred_at=timezone.now(),
                        detail="Publicação do piloto realizada explicitamente pelo médico; sem integração externa.",
                        is_simulated=True, previous_status=Consultation.STATUS_COMPLETED,
                        next_status=Consultation.STATUS_READY, origin="pilot_publication", actor=actor,
                    )
                receipt = validate({
                    "contract_version": "publication.v1", "operation": "receipt",
                    "request_id": envelope["request_id"], "session_id": session.pk,
                    "expected_revision": session.revision,
                    "data": {"publication_id": publication.pk, "revision": revision,
                             "status": publication.state, "partial": publication.partial,
                             "context_id": publication.context_id, "candidate_id": candidate.pk},
                })
                PilotPublicationEvent.objects.create(
                    session=session, candidate=candidate, publication=publication, review=review,
                    actor=actor, action="published", origin="doctor",
                    data={"request": envelope, "receipt": receipt},
                )
    if stale_context:
        _fail("context_mismatch")
    return publication


def withdraw_publication(session_id, publication_id, *, actor, expected_revision,
                         expected_publication_revision, reason):
    with transaction.atomic():
        session, actor = _session_locked(session_id, actor, expected_revision)
        if session.consultation.status != Consultation.STATUS_READY:
            _fail("context_mismatch")
        publication = PilotPublication.objects.select_for_update().filter(
            pk=publication_id, session=session, state=PilotPublication.CURRENT,
        ).first()
        if publication is None or publication.revision != expected_publication_revision:
            _fail("stale_revision")
        request = validate({
            "contract_version": "publication.v1", "operation": "withdraw",
            "request_id": f"withdraw-{uuid4().hex}", "session_id": session.pk,
            "expected_revision": session.revision,
            "data": {"publication_id": publication.pk,
                     "expected_publication_revision": expected_publication_revision, "reason": reason},
        })
        publication.state = PilotPublication.WITHDRAWN
        publication.withdrawn_by = actor
        publication.withdrawn_at = timezone.now()
        publication.withdrawal_reason = reason.strip()
        publication.save(update_fields=["state", "withdrawn_by", "withdrawn_at", "withdrawal_reason"])
        receipt = validate({
            "contract_version": "publication.v1", "operation": "receipt",
            "request_id": request["request_id"], "session_id": session.pk,
            "expected_revision": session.revision,
            "data": {"publication_id": publication.pk, "revision": publication.revision,
                     "status": publication.state, "partial": publication.partial,
                     "context_id": publication.context_id, "candidate_id": publication.candidate_id},
        })
        PilotPublicationEvent.objects.create(session=session, publication=publication, actor=actor,
                                             action="withdrawn", origin="doctor",
                                             data={"reason": reason.strip(), "receipt": receipt})
        return publication


def _review_receipt(review, request_id):
    return validate({
        "contract_version": "medical_review.v1", "operation": "receipt", "request_id": request_id,
        "session_id": review.publication.session_id,
        "expected_revision": review.publication.session.revision,
        "data": {"review_id": review.pk, "review_revision": review.revision,
                 "publication_id": review.publication_id,
                 "publication_revision": review.publication.revision, "state": review.state},
    })


def review_action(session_id, publication_id, *, actor, expected_revision, publication_revision,
                  expected_review_revision, action, item_key=None, replacement=None, reason=None,
                  acknowledged_documents=None):
    acknowledged_documents = acknowledged_documents or []
    stale_context = False
    review = None
    with transaction.atomic():
        session, actor = _session_locked(session_id, actor, expected_revision)
        publication = PilotPublication.objects.select_for_update(of=("self",)).select_related(
            "candidate", "medical_review", "session",
        ).filter(pk=publication_id, session=session).first()
        if publication is None or publication.revision != publication_revision:
            _fail("stale_revision")
        if publication.state != PilotPublication.CURRENT:
            _fail("context_mismatch")
        if session.consultation.status != Consultation.STATUS_READY:
            _fail("context_mismatch")
        content, _evidence, pending, failed, current_context, _pending_media, _failed_media = _material(session)
        context, _changed = _invalidate_for_context(session, current_context, actor=actor)
        if (context.context_id != publication.context_id or context.revision != publication.evidence_revision
                or publication.candidate_version != publication.candidate.version):
            # Commit the invalidation even though the attempted action is rejected.
            stale_context = True
        if not stale_context:
            review = MedicalReview.objects.select_for_update().get(publication=publication)
        if not stale_context and review.revision != expected_review_revision:
            _fail("stale_revision")
        if not stale_context and action not in {"start", "correct", "complete"}:
            _fail()
        if not stale_context:
            request = validate({
                "contract_version": "medical_review.v1", "operation": "action",
                "request_id": f"review-{uuid4().hex}", "session_id": session.pk,
                "expected_revision": session.revision,
                "data": {"publication_id": publication.pk, "publication_revision": publication_revision,
                         "expected_review_revision": expected_review_revision, "action": action,
                         "item_key": item_key, "replacement": replacement, "reason": reason,
                         "acknowledged_documents": acknowledged_documents},
            })
            if action == "start":
                if review.state != MedicalReview.PENDING:
                    _fail("stale_revision")
                review.state = MedicalReview.IN_REVIEW
                review.started_by, review.started_at = actor, timezone.now()
            elif action == "correct":
                if review.state != MedicalReview.IN_REVIEW or not item_key:
                    _fail("context_mismatch")
                previous = _item_value(publication.content_snapshot, item_key)
                correction_sources = _item_evidence(publication, item_key)
                MedicalCorrection.objects.create(
                    review=review, publication_revision=publication.revision, item_key=item_key,
                    previous_value=previous, replacement=replacement, reason=reason.strip(), actor=actor,
                    evidence_references=correction_sources,
                )
            else:
                if review.state != MedicalReview.IN_REVIEW:
                    _fail("context_mismatch")
                _validate_acknowledgements(pending, failed, acknowledged_documents)
                review.state = MedicalReview.COMPLETED
                review.completed_by, review.completed_at = actor, timezone.now()
            review.revision += 1
            review.save()
            receipt = _review_receipt(review, request["request_id"])
            PilotPublicationEvent.objects.create(session=session, publication=publication, review=review,
                                                 actor=actor, action=f"review_{action}", origin="doctor",
                                                 data={"request": request, "receipt": receipt,
                                                       "item_key": item_key if action == "correct" else None})
    if stale_context:
        _fail("context_mismatch")
    return review


def _item_value(content, item_key):
    if not isinstance(item_key, str) or len(item_key) > 120:
        _fail("invalid_contract")
    parts = item_key.split(":")
    try:
        if len(parts) == 2 and parts[0] == "answer":
            return next(item["text"] or "" for item in content["answers"] if item["question_id"] == parts[1])
        if len(parts) == 3 and parts[0] == "answer_field":
            item = next(item for item in content["answers"] if item["question_id"] == parts[1])
            return item.get("structured_fields", {}).get(parts[2], "")
        if len(parts) == 3 and parts[0] == "document":
            doc = next(item for item in content["documents"] if str(item["document_id"]) == parts[1])
            page = next(item for item in doc["pages"] if str(item["number"]) == parts[2])
            return page["text"]
    except (StopIteration, KeyError):
        pass
    _fail("invalid_contract")


def _item_evidence(publication, item_key):
    parts = item_key.split(":")
    if parts[0] == "answer" and len(parts) == 2:
        answer = next((item for item in publication.content_snapshot["answers"]
                       if item["question_id"] == parts[1]), None)
        return deepcopy(answer["references"]) if answer else []
    if parts[0] == "answer_field" and len(parts) == 3:
        answer = next((item for item in publication.content_snapshot["answers"]
                       if item["question_id"] == parts[1]), None)
        return deepcopy(answer["references"]) if answer else []
    if parts[0] == "document" and len(parts) == 3:
        try:
            document_id, page_number = int(parts[1]), int(parts[2])
        except ValueError:
            _fail("invalid_contract")
        return deepcopy([item for item in publication.evidence_snapshot
                         if item.get("kind") == "document_page"
                         and item.get("document_id") == document_id
                         and item.get("page") == page_number])
    return []


def read_publication(session_id, *, actor, publication_id=None):
    result = None
    with transaction.atomic():
        session, actor = _session_locked(session_id, actor)
        if session.consultation.status != Consultation.STATUS_READY:
            _fail("context_mismatch")
        context, _changed = sync_evidence_context_locked(session, actor=actor)
        query = PilotPublication.objects.select_related("candidate", "medical_review").filter(
            session=session, state=PilotPublication.CURRENT, context_id=context.context_id,
            evidence_revision=context.revision,
        )
        if publication_id is not None:
            query = query.filter(pk=publication_id)
        publication = query.first()
        if publication is not None:
            corrections = list(publication.medical_review.corrections.order_by("created_at", "pk"))
            effective = deepcopy(publication.content_snapshot)
            for correction in corrections:
                effective.setdefault("medical_corrections", []).append({
                    "item_key": correction.item_key, "previous_value": correction.previous_value,
                    "replacement": correction.replacement, "reason": correction.reason,
                    "actor_id": correction.actor_id, "created_at": correction.created_at.isoformat(),
                    "publication_revision": correction.publication_revision,
                })
            result = {"publication": publication, "content": effective,
                      "review": publication.medical_review, "corrections": corrections}
    if result is None:
        _fail("context_mismatch")
    return result


def history_metadata(session_id, *, actor):
    """Auditable version metadata only; never serves obsolete/withdrawn clinical payloads."""
    session, _actor = interview._session(session_id, actor, doctor_only=True)
    return list(session.pilot_publications.order_by("revision").values(
        "id", "revision", "state", "partial", "context_id", "published_at",
        "withdrawn_at", "withdrawal_reason", "published_by_id",
    ))


def publication_workspace(session_id, *, actor):
    """Read the authorized E8 panel state, reconciling late E7 evidence first."""
    with transaction.atomic():
        session, actor = _session_locked(session_id, actor)
        context = None
        if session.state == "completed":
            context, _changed = sync_evidence_context_locked(session, actor=actor)
        candidate = None
        publication = None
        if context:
            candidate = PilotPublicationCandidate.objects.filter(
                session=session, state=PilotPublicationCandidate.CURRENT,
                context_id=context.context_id, evidence_revision=context.revision,
            ).first()
            if session.consultation.status == Consultation.STATUS_READY:
                publication = PilotPublication.objects.filter(
                    session=session, state=PilotPublication.CURRENT,
                    context_id=context.context_id, evidence_revision=context.revision,
                ).select_related("medical_review").first()
        return {
            "session": session, "candidate": candidate, "publication": publication,
            "history": list(session.pilot_publications.order_by("revision")),
            "corrections": list(publication.medical_review.corrections.order_by("created_at", "pk"))
            if publication else [],
            "can_publish": bool(session.state == "completed" and candidate and not publication
                                 and session.consultation.status in {Consultation.STATUS_COMPLETED,
                                                                    Consultation.STATUS_READY}),
        }
