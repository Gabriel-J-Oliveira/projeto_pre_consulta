"""Internal rehearsal of the pilot interview. Transport and AI are separate stages."""
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import re
import unicodedata

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from .answer_evaluation import assess
from .conversation_text import command as _command
from . import conversational_ai
from .models import InterviewEvent, InterviewSession, PilotConversationMedia
from .pilot_contracts import PilotContractError, fingerprint, validate
from .pilot_contracts.roster import SCRIPT, question
from .pilot_contracts.specifications import QUESTIONS
from .state_engine import authorized_roles, lock_scoped_consultation

FINAL_STATES = {"completed", "declined", "cancelled"}
WAITING_STATES = {"awaiting_answer", "awaiting_clarification", "awaiting_decision", "evaluating"}
PAUSABLE_STATES = {"awaiting_acceptance", "in_progress", "awaiting_confirmation"}
STOP_PHRASES = {"parar", "pausar", "quero parar", "quero pausar", "quero parar a entrevista"}
ACCEPT_PHRASES = {"sim", "aceito", "sim, aceito", "concordo em participar"}
DECLINE_PHRASES = {"não", "não aceito", "prefiro não participar"}
CONFIRM_PHRASES = {"confirmo", "confirmo o encerramento", "sim, confirmo"}


class InterviewError(ValidationError):
    pass


@dataclass(frozen=True)
class Progress:
    session_id: int
    revision: int
    state: str
    question_id: str | None
    question_state: str | None
    clarification_count: int
    recap_version: str | None


@dataclass(frozen=True)
class EvaluatedReply:
    progress: Progress
    classification: str
    intent: str
    prompt: str | None = None
    prompt_kind: str | None = None


def _require(condition, code="invalid_transition"):
    if not condition:
        raise InterviewError("A operação de entrevista não é válida.", code=code)


def _text(value, limit=2000):
    _require(type(value) is str and bool(value.strip()) and len(value) <= limit, "invalid_input")
    _require(not any((ord(c) < 32 and c not in "\t\n\r") or 127 <= ord(c) <= 159
                     or 0xD800 <= ord(c) <= 0xDFFF for c in value), "invalid_input")
    return value


def _actor(actor):
    # Refresh active status even if the caller holds an old User instance.
    if not actor or not actor.is_authenticated or actor.pk is None:
        raise PermissionDenied
    current = get_user_model().objects.filter(pk=actor.pk, is_active=True).first()
    if current is None:
        raise PermissionDenied
    return current


def _session(session_id, actor, *, lock=False, doctor_only=False):
    actor = _actor(actor)
    sessions = InterviewSession.objects.select_related("consultation")
    if lock:
        sessions = sessions.select_for_update(of=("self",))
    session = sessions.filter(pk=session_id).first()
    if session is None:
        raise PermissionDenied
    roles = authorized_roles(actor, session.consultation)
    if not roles or (doctor_only and "doctor" not in roles):
        raise PermissionDenied
    return session, actor


def _locked(session_id, actor, expected_revision, *, doctor_only=False):
    session, actor = _session(session_id, actor, lock=True, doctor_only=doctor_only)
    _require(type(expected_revision) is int and expected_revision == session.revision, "stale_revision")
    return session, actor


def _count(session):
    return session.clarification_counts.get(session.current_question, 0)


def _progress(session):
    return Progress(session.pk, session.revision, session.state, session.current_question,
                    session.question_state, _count(session), session.recap_version)


def _snapshot(session):
    """Private DTO; the public service receipts carry operational metadata only."""
    data = {
        "script": session.script["script"],
        "state": session.state,
        "resume_state": session.resume_state,
        "current_question": session.current_question,
        "question_state": session.question_state,
        "clarification_count": _count(session),
        "recap_version": session.recap_version,
        "documents": session.documents,
        "answers": [session.answers[key] for key in QUESTIONS if key in session.answers],
        "closure": session.closure,
    }
    return validate({
        "contract_version": "interview.v1", "operation": "snapshot",
        "request_id": f"interview-{session.pk}-{session.revision}", "session_id": session.pk,
        "expected_revision": session.revision, "data": data,
    })


def _event(session, actor, kind, *, data=None, question_id=None, late=False,
           origin="internal", channel_incoming=None, channel_outbound=None):
    return InterviewEvent.objects.create(
        session=session, actor=actor, revision=None if late else session.revision + 1,
        kind=kind, origin=origin, channel_incoming=channel_incoming, channel_outbound=channel_outbound,
        question_id=question_id, data=data if data is not None else {},
    )


def _finish(session):
    session.revision += 1
    try:
        _snapshot(session)
    except PilotContractError as error:
        raise InterviewError("A entrevista não atende ao contrato.", code=error.code) from None
    session.save()
    return _progress(session)


def _reference(event):
    return {
        "source_id": event.pk,
        "version": fingerprint({
            "session_id": event.session_id, "question_id": event.question_id,
            "revision": event.revision, "kind": event.kind, "data": event.data,
        }),
    }


def _set_question(session, question_id, question_state="not_presented"):
    session.current_question = question_id
    session.question_state = question_state
    session.clarification_reservation = None


def _end(session, state):
    session.state = state
    session.resume_state = None
    _set_question(session, None, None)
    if state != "completed":
        session.recap_version = None


def _pause(session):
    _require(session.state in PAUSABLE_STATES)
    session.resume_state, session.state = session.state, "paused"
    if session.clarification_reservation == "reserved":
        session.clarification_reservation = None


def _advance(session, *, use_memory=False):
    # A correction to P1 can add/remove an applicability decision without deleting a real answer.
    for definition in session.script["questions"]:
        key = definition["question_id"]
        if definition["skip_rule"] != "routine_visit":
            continue
        answer = session.answers.get(key)
        if session.routine_visit and answer is None:
            session.answers[key] = {
                "question_id": key, "outcome": "not_applicable", "text": None,
                "references": session.answers["P1"]["references"], "reason": "Consulta de rotina confirmada.",
            }
        elif not session.routine_visit and answer and answer["outcome"] == "not_applicable":
            del session.answers[key]
    if use_memory:
        _resolve_observed_answers(session)
    for key in QUESTIONS[1:9]:
        if key not in session.answers:
            session.state = "in_progress"
            session.recap_version = None
            _set_question(session, key)
            return
    # A confirmed P8 answer can be retained while independent WhatsApp
    # documents finish extraction/interpretation. Do not build a definitive P9
    # snapshot against a moving media set. The worker resumes this exact E3
    # transition when the durable document ledger is reconciled.
    if documents_processing_pending(session):
        session.state = "in_progress"
        session.recap_version = None
        _set_question(session, "P8", "awaiting_answer")
        return
    session.state = "awaiting_confirmation"
    _set_question(session, "P9")
    session.recap_version = fingerprint({
        "session": session.pk, "revision": session.revision + 1,
        "script": session.script["script"], "answers": session.answers, "documents": session.documents,
        "conversation_media": _conversation_recap_context(session),
    })


def _conversation_recap_context(session):
    from .models import PilotConversationMedia

    rows = []
    for media in PilotConversationMedia.objects.filter(
        incoming__invite__session_id=session.pk, kind__in=("image", "pdf"),
    ).order_by("incoming_id", "pk"):
        attempt = media.attempts.filter(capability="extract").order_by("-number").first()
        work = media.semantic_work_items.order_by("-pk").first()
        rows.append({"source_version": media.source_version, "state": media.state,
                     "result_version": attempt.result_version if attempt else None,
                     "semantic_state": work.state if work else None,
                     "semantic_failure": work.failure_code if work else None})
    return rows


def documents_processing_pending(session):
    """Whether WhatsApp document evidence still has a nonterminal processing step.

    A terminal semantic attention/no-fields result is reconciled: the original
    and E7 extraction remain available to the doctor. Missing semantic work for
    nonempty extracted text is pending so a worker restart cannot publish a
    premature recap.
    """
    from .models import PilotConversationMedia, PilotDocumentVersion

    if any(type(item) is dict and item.get("status") in {"received", "queued", "processing"}
           for item in session.documents):
        return True

    pending_media = PilotConversationMedia.objects.filter(
        incoming__invite__session_id=session.pk, kind__in=("image", "pdf"),
        state__in=("download_pending", "downloading", "queued", "processing"),
    ).exists()
    if pending_media:
        return True
    pending_work = PilotConversationMedia.objects.filter(
        incoming__invite__session_id=session.pk, kind__in=("image", "pdf"), state="succeeded",
        semantic_work_items__state__in=("queued", "processing", "retrying"),
    ).exists()
    if pending_work:
        return True
    for media in PilotConversationMedia.objects.filter(
        incoming__invite__session_id=session.pk, kind__in=("image", "pdf"), state="succeeded",
    ).select_related("incoming"):
        source = session.events.filter(
            kind="multimodal_evidence", data__media_id=media.pk,
            data__source_version=media.source_version,
        ).order_by("-pk").first()
        if (source and source.data.get("source_text")
                and not media.semantic_work_items.exists()):
            return True
    return PilotDocumentVersion.objects.filter(
        document__session_id=session.pk, state__in=("received", "queued", "processing"),
    ).exists()


def document_receipt_summary(session_id):
    """Patient-safe receipt status; receipt is never described as OCR completion."""
    from .models import PilotConversationMedia

    media = PilotConversationMedia.objects.filter(
        incoming__invite__session_id=session_id, kind__in=("image", "pdf"),
    )
    total = media.count()
    if not total:
        return ""
    noun = "anexo" if total == 1 else "anexos"
    pending = media.filter(state__in=("download_pending", "downloading", "queued", "processing")).count()
    failed = media.filter(state__in=("failed", "rejected")).count()
    if pending:
        return (f"Recebi {total} {noun}. O processamento continua em segundo plano; "
                "você pode seguir com a entrevista enquanto isso.")
    if failed:
        failed_text = ("1 anexo não pôde ser processado" if failed == 1
                       else f"{failed} anexos não puderam ser processados")
        return f"Recebi {total} {noun}; {failed_text}. A falha ficará sinalizada para conferência médica."
    return f"Recebi {total} {noun}; o processamento foi concluído."


@transaction.atomic
def resume_after_document_processing(session_id, *, actor):
    """Resume the existing P8→P9 E3 transition after all document work settles."""
    session, actor = _session(session_id, actor, lock=True)
    if (session.state != "in_progress" or session.current_question != "P8"
            or "P8" not in session.answers or documents_processing_pending(session)):
        return None
    if not all(key in session.answers for key in QUESTIONS[1:9]):
        return None
    from .whatsapp import PilotWhatsAppInvite, PilotWhatsAppOutbound, _queue_outbound
    invite = PilotWhatsAppInvite.objects.select_for_update().filter(
        session=session, state="accepted", active=True,
    ).first()
    if invite is None:
        return None
    _event(session, None, "document_reconciliation_completed", question_id="P8", late=True,
           origin="document_worker")
    _advance(session, use_memory=True)
    progress = _finish(session)
    # Supersede an obsolete wait notice before queuing the definitive recap.
    PilotWhatsAppOutbound.objects.filter(
        invite=invite, kind="status", state="pending",
    ).update(state="cancelled", failure_code="document_processing_completed")
    _queue_outbound(invite, progress, text=_patient_recap_text(session))
    return progress


@transaction.atomic
def reopen_for_document_intake(session_id, *, actor, channel_incoming):
    """Invalidate an unconfirmed P9 recap when a new document arrives."""
    session, actor = _session(session_id, actor, lock=True)
    _require(session.state == "awaiting_confirmation" and session.current_question == "P9"
             and channel_incoming is not None
             and channel_incoming.invite.session_id == session.pk
             and channel_incoming.state == "media_pending", "stale_recap")
    session.state = "in_progress"
    session.recap_version = None
    _set_question(session, "P7", "awaiting_answer")
    _event(session, None, "document_intake_reopened", question_id="P7", late=True,
           origin="whatsapp_evolution", channel_incoming=channel_incoming)
    progress = _finish(session)
    from .whatsapp import _queue_outbound
    _queue_outbound(channel_incoming.invite, progress)
    return progress


@transaction.atomic
def create_session(consultation_id, *, actor, previous_session_id=None):
    actor = _actor(actor)
    case = lock_scoped_consultation(consultation_id, actor=actor, origin="local_simulation")
    # Check current scope too, before writing under the consultation lock.
    if not authorized_roles(actor, case):
        raise PermissionDenied
    previous = case.interviews.order_by("-pk").first()
    if previous:
        _require(previous.state in FINAL_STATES, "active_session")
        _require(type(previous_session_id) is int and previous_session_id == previous.pk, "invalid_previous_session")
    else:
        _require(previous_session_id is None, "invalid_previous_session")
    script = validate({
        "contract_version": "interview.v1", "operation": "define", "request_id": SCRIPT["version"],
        "session_id": None, "expected_revision": None,
        "data": {"script": SCRIPT, "scope": "project_demo", "questions": [question(i) for i in range(10)]},
    })["data"]
    session = InterviewSession.objects.create(consultation=case, previous_session=previous, script=script)
    InterviewEvent.objects.create(session=session, actor=actor, revision=0, kind="created")
    return _progress(session)


def progress(session_id, *, actor):
    session, _ = _session(session_id, actor)
    return _progress(session)


@transaction.atomic
def operate(session_id, *, actor, expected_revision, action, reason=None, channel_outbound=None):
    """Explicit internal operation. 'invite' and 'present' simulate channel receipts."""
    session, actor = _locked(session_id, actor, expected_revision, doctor_only=False)
    old_question = session.current_question
    details = {}
    if action == "invite":
        _require(session.state == "created")
        session.state = "awaiting_acceptance"
        _set_question(session, "P0", "awaiting_answer")
    elif action == "present":
        _require(session.state in {"in_progress", "awaiting_confirmation"}
                 and session.question_state == "not_presented")
        session.question_state = "awaiting_answer"
        if session.current_question == "P9":
            details["recap_version"] = session.recap_version
    elif action == "pause":
        details["reason"] = _text(reason, 500)
        details["released_reservation"] = session.clarification_reservation == "reserved"
        _pause(session)
    elif action == "resume":
        _require(session.state == "paused")
        details["reason"] = _text(reason, 500)
        session.state, session.resume_state = session.resume_state, None
    elif action == "cancel":
        _require(session.state not in FINAL_STATES)
        details["reason"] = _text(reason, 500)
        _end(session, "cancelled")
    else:
        raise InterviewError("Operação de entrevista desconhecida.", code="invalid_input")
    _event(session, actor, action, data=details, question_id=old_question or session.current_question,
           origin="whatsapp_evolution" if channel_outbound else "internal",
           channel_outbound=channel_outbound)
    return _finish(session)


@transaction.atomic
def record_prompt_interaction_from_reply(session_id, *, actor, expected_revision,
                                         channel_outbound, channel_incoming):
    """Infer that a prompt was seen from a later authenticated participant reply.

    This records interaction evidence only. It deliberately does not change an
    uncertain provider receipt to accepted/delivered.
    """
    session, _actor_user = _locked(session_id, actor, expected_revision, doctor_only=False)
    _require(channel_outbound is not None and channel_incoming is not None, "invalid_input")
    _require(channel_outbound.invite.session_id == session.pk
             and channel_incoming.invite_id == channel_outbound.invite_id, "invalid_input")
    _require(channel_outbound.state == "uncertain" and channel_outbound.started_at is not None
             and channel_incoming.occurred_at >= channel_outbound.started_at.replace(microsecond=0)
             and channel_incoming.recorded_at >= channel_outbound.started_at, "invalid_input")
    _require(session.state in {"in_progress", "awaiting_confirmation"}
             and session.current_question == channel_outbound.question_id
             and session.question_state == "not_presented", "stale_revision")
    session.question_state = "awaiting_answer"
    interaction_data = {"provider_receipt": "uncertain", "evidence": "authenticated_reply_after_send_attempt"}
    if session.current_question == "P9":
        interaction_data["recap_version"] = session.recap_version
    _event(session, None, "prompt_interaction_observed", question_id=session.current_question,
           data=interaction_data,
           origin="whatsapp_evolution", channel_incoming=channel_incoming,
           channel_outbound=channel_outbound)
    return _finish(session)


def _resolved_answer(session, outcome, text, event, reason=None, *, previous_event=None):
    references = [_reference(event)]
    if previous_event is not None:
        references.append(_reference(previous_event))
    session.answers[event.question_id] = {
        "question_id": event.question_id, "outcome": outcome, "text": text,
        "references": references, "reason": reason,
    }


def _answer_regular(session, actor, source_text, outcome, fields, routine_visit, *,
                    classification=None, previous_event=None, origin="internal", channel_incoming=None,
                    interpreter=None):
    key = session.current_question
    definition = session.script["questions"][int(key[1:])]
    _require(type(fields) is dict and set(fields) <= set(definition["allowed_fields"]), "invalid_input")
    _require(type(routine_visit) is bool and (not routine_visit or (key == "P1" and outcome == "answered")),
             "invalid_input")
    required = set(definition["required_fields"])
    for value in fields.values():
        _text(value, 500)
    if outcome == "answered":
        _require(required <= set(fields), "missing_required")
    elif outcome == "partial":
        _require(session.question_state == "awaiting_decision" and fields and not required <= set(fields))
    elif outcome in {"unknown", "declined"}:
        allowed = "allow_unknown" if outcome == "unknown" else "allow_decline"
        _require(definition[allowed] and not fields, "invalid_input")
    else:
        raise InterviewError("Condição de resposta desconhecida.", code="invalid_input")
    if key == "P7":
        if outcome == "answered":
            _require(fields.get("documents_decision") in {"none", "intends", "finished"})
    details = {
        "source_text": source_text, "fields": fields, "outcome": outcome, "routine_visit": routine_visit,
    }
    if classification is not None:
        details["classification"] = classification
    if previous_event is not None:
        details["previous_reference"] = _reference(previous_event)
    if interpreter is not None:
        details["interpreter"] = interpreter
    event = _event(session, actor, "response", question_id=key, data=details,
                   origin=origin, channel_incoming=channel_incoming)
    _resolved_answer(session, outcome, source_text if outcome in {"answered", "partial"} else None, event,
                     previous_event=previous_event)
    if interpreter and interpreter.get("field_origins"):
        origins = session.events.filter(pk__in=set(interpreter["field_origins"].values()))
        session.answers[key]["references"].extend(_reference(origin) for origin in origins)
    if key == "P1":
        session.routine_visit = routine_visit
    _advance(session, use_memory=interpreter is not None or channel_incoming is not None)


def _commit_agreement(session, actor, source_text, accepted, channel_event_id=None, channel_incoming=None):
    details = {"source_text": source_text}
    if channel_event_id is not None:
        details.update(origin="whatsapp_evolution", channel_event_id=channel_event_id)
    event = _event(session, None if channel_incoming else actor,
                   "accepted" if accepted else "declined", question_id="P0", data=details,
                   origin="whatsapp_evolution" if channel_incoming else "internal",
                   channel_incoming=channel_incoming)
    _resolved_answer(session, "answered" if accepted else "declined", source_text if accepted else None, event)
    if accepted:
        _advance(session)
    else:
        _end(session, "declined")
    return _finish(session)


@transaction.atomic
def simulate_response(session_id, *, actor, expected_revision, question_id, source_text,
                      outcome="answered", fields=None, routine_visit=False, recap_version=None,
                      channel_incoming=None):
    """Submit explicit fictitious evidence through the assigned doctor's rehearsal."""
    session, actor = _locked(session_id, actor, expected_revision, doctor_only=channel_incoming is None)
    source_text = _text(source_text)
    command = _command(source_text)
    if session.state == "completed":
        _event(session, actor, "late_response", data={"source_text": source_text}, late=True)
        return _progress(session)
    _require(session.state in PAUSABLE_STATES)
    if command in STOP_PHRASES:
        released = session.clarification_reservation == "reserved"
        _pause(session)
        _event(session, None if channel_incoming else actor, "participant_pause", question_id=session.current_question,
               data={"source_text": source_text, "released_reservation": released},
               origin="whatsapp_evolution" if channel_incoming else "internal",
               channel_incoming=channel_incoming)
        return _finish(session)
    _require(question_id == session.current_question and session.question_state in WAITING_STATES)
    _require(session.clarification_reservation != "uncertain", "uncertain_clarification")
    if session.clarification_reservation == "reserved":
        session.clarification_reservation = None
    if question_id in {"P0", "P9"}:
        _require(outcome == "answered" and fields in (None, {}) and routine_visit is False, "invalid_input")
    if question_id == "P0":
        _require(command in ACCEPT_PHRASES | DECLINE_PHRASES, "explicit_acceptance_required")
        return _commit_agreement(session, actor, source_text, command in ACCEPT_PHRASES,
                                 channel_incoming=channel_incoming)
    elif question_id == "P9":
        _require(command in CONFIRM_PHRASES, "explicit_confirmation_required")
        _require(recap_version is not None and recap_version == session.recap_version, "stale_recap")
        event = _event(session, None if channel_incoming else actor, "confirmed", question_id="P9", data={
            "source_text": source_text, "recap_version": recap_version,
        }, origin="whatsapp_evolution" if channel_incoming else "internal",
            channel_incoming=channel_incoming)
        _resolved_answer(session, "answered", source_text, event)
        session.closure = {
            "confirmed_recap_version": recap_version,
            "confirmed_at": event.recorded_at.isoformat(),
            "confirmation_reference": _reference(event),
        }
        _end(session, "completed")
    else:
        _answer_regular(session, None if channel_incoming else actor, source_text, outcome,
                        {} if fields is None else fields, routine_visit,
                        origin="whatsapp_evolution" if channel_incoming else "internal",
                        channel_incoming=channel_incoming)
    return _finish(session)


@transaction.atomic
def request_correction(session_id, *, actor, expected_revision, question_id, source_text, channel_incoming=None):
    session, actor = _locked(session_id, actor, expected_revision, doctor_only=channel_incoming is None)
    _require(session.state == "awaiting_confirmation" and session.question_state == "awaiting_answer")
    _require(question_id in QUESTIONS[1:9] and question_id in session.answers, "invalid_input")
    _require(session.answers[question_id]["outcome"] != "not_applicable", "invalid_input")
    old_answer = session.answers.pop(question_id)
    _event(session, None if channel_incoming else actor, "correction_requested", question_id=question_id, data={
        "source_text": _text(source_text), "previous": old_answer, "recap_version": session.recap_version,
    }, origin="whatsapp_evolution" if channel_incoming else "internal", channel_incoming=channel_incoming)
    session.state = "in_progress"
    session.recap_version = None
    _set_question(session, question_id)
    return _finish(session)


def _partial_evidence(session):
    if session.current_question not in {"P2", "P5"}:
        return None
    events = session.events.filter(question_id=session.current_question)
    boundary = events.filter(kind__in=("response", "correction_requested")).order_by("-pk").first()
    if boundary is not None:
        events = events.filter(pk__gt=boundary.pk)
    return events.filter(kind="response_evaluated", data__classification="partial").exclude(
        data__fields={},
    ).order_by("-pk").first()


def _has_document_activity(session):
    """Whether this session has a document manifest or an authenticated file event."""
    return bool(session.documents) or PilotConversationMedia.objects.filter(
        incoming__invite__session=session, kind__in=("image", "pdf"),
    ).exists()


def _document_activity(session):
    states = list(PilotConversationMedia.objects.filter(
        incoming__invite__session=session, kind__in=("image", "pdf"),
    ).values_list("state", flat=True))
    manual = list(session.documents or [])
    pending = {"download_pending", "downloading", "queued", "processing", "pending"}
    failed = {"failed", "rejected"}
    return {
        "received": len(states) + len(manual),
        "pending": sum(state in pending for state in states)
                  + sum(item.get("status") in pending for item in manual if type(item) is dict),
        "failed": sum(state in failed for state in states)
                 + sum(item.get("status") in failed for item in manual if type(item) is dict),
    }


def semantic_catalog(session):
    """Allowlisted interview facts, including the patient's P7 document intent."""
    return {key: definition["question_id"] for definition in session.script["questions"]
            if definition["question_id"] in {"P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8"}
            for key in definition["allowed_fields"]}


def _observation_status(value):
    words = _command(value).strip(" .!?,;:")
    if words == "unknown":
        return "unknown"
    if words == "declined":
        return "declined"
    if re.search(r"\b(?:prefiro não|não quero) (?:responder|informar|dizer)\b", words):
        return "declined"
    if re.search(r"\b(?:não sei|não lembro|não me lembro)\b", words):
        return "unknown"
    if re.search(r"\b(?:talvez|acho|não tenho certeza|possivelmente)\b", words):
        return "uncertain"
    if re.match(r"^(?:não|n|nenhum[a]?|sem)\b", words):
        return "negated"
    return "known"


def semantic_memory(session, *, since=None, verified_channel_only=False):
    """Project memory from session-local evidence without rewriting E3 answers."""
    catalog = semantic_catalog(session)
    memory = {key: {"status": "missing"} for key in catalog}
    events = session.events.filter(kind__in=("response", "response_evaluated", "multimodal_interpretation"))
    if since is not None:
        events = events.filter(recorded_at__gte=since)
    if verified_channel_only:
        events = events.filter(channel_incoming__external_ai_identity_verified=True)
    for event in events.order_by("pk"):
        data = event.data
        if data.get("derived_from_observations"):
            continue
        for key, observation in data.get("interpreter", {}).get("observations", {}).items():
            if key in memory:
                _merge_observation(memory, key, {**observation, "source_event_id": event.pk})
        if event.kind == "multimodal_interpretation":
            for key, observation in data.get("observations", {}).items():
                if key in memory and type(observation) is dict and isinstance(observation.get("value"), str):
                    origin_id = observation.get("source_event_id") or data.get("source_event_id") or event.pk
                    _merge_observation(memory, key, {
                        **observation, "source_event_id": origin_id,
                        "source_kind": observation.get("source_kind", data.get("source_kind", "patient_document")),
                    })
            continue
        if event.kind != "response":
            continue
        for key, question_id in catalog.items():
            if question_id != event.question_id:
                continue
            value = data.get("fields", {}).get(key)
            if key in data.get("interpreter", {}).get("field_origins", {}):
                continue
            source = data.get("source_text") or ""
            outcome = data.get("outcome")
            if outcome in {"unknown", "declined"} and key in session.script["questions"][int(question_id[1:])]["required_fields"]:
                prior = memory[key]
                memory[key] = {"status": outcome, "source_event_id": event.pk}
                if "value" in prior:
                    memory[key]["previous"] = prior
            elif value and (not verified_channel_only or value in source):
                literal = [item["quote"] for item in data.get("interpreter", {}).get("anchors", [])
                           if item["field"] == key and item.get("source") == "this_response"]
                if literal:
                    value = " … ".join(literal)
                corrected = _is_correction(source)
                prior = memory[key]
                if prior["status"] == "contradictory":
                    variants = (prior["value"], prior["alternative"]["value"])
                    corrected = corrected or any(conversational_ai.same_normalized_value(value, item)
                                                 for item in variants)
                _merge_observation(memory, key, {"status": _observation_status(value), "value": value,
                                                "source_event_id": event.pk, "source_kind": "patient_text",
                                                "correction": corrected})
        # A semantic turn may use an earlier transcription or document as its
        # evidence. Attribute those fields to the original multimodal event so
        # later publication and conflict handling keep both source origins.
        for key, origin_id in data.get("interpreter", {}).get("field_origins", {}).items():
            value = data.get("fields", {}).get(key)
            if key not in memory or not value or type(origin_id) is not int:
                continue
            origin = session.events.filter(pk=origin_id, kind="multimodal_evidence").only("data").first()
            if origin is None:
                continue
            _merge_observation(memory, key, {
                "status": _observation_status(value), "value": value,
                "source_event_id": origin.pk, "source_kind": origin.data.get("source_kind", "patient_document"),
            })
    return memory


def _is_correction(text):
    return bool(re.match(
        r"^(?:corrigindo\b|me enganei\b|eu me enganei\b|quis dizer\b|eu quis dizer\b|"
        r"na verdade\b|retificando\b)", _command(text),
    ))


def _patient_recap_text(session):
    """Render an evidence-only patient recap without exposing internal P-stage IDs."""
    labels = {
        "P1": "Motivo da consulta",
        "P2": "Início e evolução",
        "P3": "Impacto no dia a dia",
        "P4": "Histórico de saúde",
        "P5": "Medicamentos",
        "P6": "Alergias",
        "P7": "Documentos",
        "P8": "Outras informações",
    }
    memory = semantic_memory(session) if hasattr(session, "events") and hasattr(session, "script") else {}
    summaries = []
    for question_id in QUESTIONS[1:9]:
        answer = session.answers.get(question_id)
        if not answer:
            continue
        if answer["outcome"] == "not_applicable":
            continue
        label = labels[question_id]
        outcome = answer["outcome"]
        text = (answer.get("text") or "").strip()
        if outcome == "unknown":
            value = "Você não soube informar esse ponto."
        elif outcome == "declined":
            value = "Você preferiu não responder a este ponto."
        elif outcome == "partial":
            value = f"Você informou parcialmente: {text}" if text else "Você informou parcialmente este ponto."
        else:
            value = text or "Você não acrescentou detalhes neste ponto."
        if question_id == "P7" and hasattr(session, "events"):
            source_ids = [item.get("source_id") for item in answer.get("references", [])
                          if type(item) is dict and type(item.get("source_id")) is int]
            decision = next((event.data.get("fields", {}).get("documents_decision")
                             for event in session.events.filter(pk__in=source_ids).order_by("-pk")
                             if event.data.get("fields", {}).get("documents_decision")), None)
            value = {
                "none": "Você informou que não pretende enviar documentos.",
                "intends": "Você pretende enviar documentos.",
                "finished": "Você informou que terminou de enviar documentos.",
                "unknown": "Você não sabe ainda se pretende enviar documentos.",
                "declined": "Você preferiu não responder sobre o envio de documentos.",
            }.get(decision, value)
        if question_id == "P5" and memory.get("medication_use", {}).get("status") == "known":
            optional_labels = {"medication_name": "nome", "dose": "dose", "frequency": "frequência"}
            absent = [label for key, label in optional_labels.items()
                      if memory.get(key, {}).get("status") == "missing"]
            if absent:
                value += f" Detalhes não informados: {', '.join(absent)}."
        summaries.append(f"{label}: {value}")

    # Keep source modality visible in the recap. These entries are evidence
    # summaries, not additional patient answers or clinician conclusions.
    if hasattr(session, "events"):
        for event in session.events.filter(kind="multimodal_evidence").order_by("pk"):
            source_text = (event.data.get("source_text") or "").strip()
            if not source_text:
                continue
            if event.data.get("source_kind") == "patient_audio_transcript":
                label = "Transcrição do áudio enviado"
            else:
                page_numbers = [str(page.get("number")) for page in event.data.get("pages", [])
                                if type(page) is dict and type(page.get("number")) is int]
                label = "Conteúdo extraído do documento enviado"
                if page_numbers:
                    label += " · páginas " + ", ".join(page_numbers[:8])
            summaries.append(f"{label}: {source_text[:700]}")

    field_labels = {
        "reason": "motivo", "onset": "início", "evolution": "evolução", "impact": "impacto no dia a dia",
        "history": "histórico de saúde", "medication_use": "uso de medicamentos",
        "medication_name": "nome do medicamento", "dose": "dose", "frequency": "frequência",
        "allergies": "alergias", "additional_information": "outras informações",
    }
    conflicts = [field_labels[key] for key, item in memory.items()
                 if item.get("status") == "contradictory" and key in field_labels]
    if conflicts:
        summaries.append("Pontos com informações divergentes: " + ", ".join(conflicts) + ".")
    receipt = document_receipt_summary(session.pk) if getattr(session, "pk", None) else ""
    if receipt and ("não pôde ser processado" in receipt or "não puderam ser processados" in receipt):
        summaries.append(receipt)

    return "\n".join((
        "Confira se este registro representa o que você contou:",
        *summaries,
        "Se quiser corrigir algo, diga em suas palavras o que precisa mudar. "
        "Para confirmar o encerramento, responda CONFIRMO.",
    ))[:3500]


def _resolve_observed_answers(session):
    """Commit supported observations through the existing answer projection."""
    memory = semantic_memory(session)
    corrections = dict(session.events.filter(kind="correction_requested").order_by("pk").values_list("question_id", "pk"))
    for definition in session.script["questions"][1:9]:
        question_id = definition["question_id"]
        answer = session.answers.get(question_id)
        if answer and answer["outcome"] != "answered":
            continue
        reference = answer["references"][0]["source_id"] if answer else 0
        observations = {
            key: memory[key] for key in definition["allowed_fields"]
            if key in memory and memory[key]["status"] in {"known", "negated"}
            and memory[key]["source_event_id"] > corrections.get(question_id, 0)
        }
        if answer:
            contested = any(
                key in memory and memory[key]["status"] == "contradictory"
                and memory[key]["alternative"]["source_event_id"] > reference
                for key in definition["required_fields"]
            )
            if contested:
                session.answers.pop(question_id)
                continue
            if not any(item.get("correction") and item["source_event_id"] > reference
                       for item in observations.values()):
                continue
        if set(definition["required_fields"]) - observations.keys():
            continue
        sources = InterviewEvent.objects.filter(
            session=session, pk__in={item["source_event_id"] for item in observations.values()},
        ).in_bulk()
        fields = {key: item["value"] for key, item in observations.items()}
        text = " / ".join(dict.fromkeys(fields.values()))
        if question_id == "P7":
            text = {
                "none": "Você informou que não pretende enviar documentos.",
                "intends": "Você pretende enviar documentos.",
                "finished": "Você informou que terminou de enviar os documentos.",
                "unknown": "Você não sabe ainda se pretende enviar documentos.",
                "declined": "Você preferiu não responder sobre o envio de documentos.",
            }.get(fields.get("documents_decision"), text)
        if len(text) > 2000:
            continue
        origins = {key: item["source_event_id"] for key, item in observations.items()}
        event = _event(
            session, None, "response", question_id=question_id, late=True,
            data={"fields": fields, "outcome": "answered", "classification": "sufficient",
                  "derived_from_observations": True, "field_origins": origins},
        )
        _resolved_answer(session, "answered", text, event)
        session.answers[question_id]["references"].extend(_reference(source) for source in sources.values())


def _correction_boundary(session, question_id):
    return (session.events.filter(question_id=question_id, kind="correction_requested")
            .order_by("-pk").values_list("pk", flat=True).first() or 0)


def adaptive_question_prompt(session):
    """Ask only about an unmet part of a question the script still requires."""
    question_id = session.current_question
    if question_id == "P7":
        activity = _document_activity(session)
        if activity["failed"]:
            return "Recebi um arquivo, mas o processamento falhou. Você pode tentar enviá-lo novamente ou seguir sem ele."
        if activity["pending"]:
            return ("Recebi seu arquivo e ele ainda está sendo processado. Você pode enviar outros arquivos; "
                    "quando terminar, diga que terminou.")
        if activity["received"]:
            return "Recebi seus arquivos. Você pode enviar outros, ou dizer que terminou de enviar."
        return None
    if question_id not in {"P2", "P3", "P4", "P5", "P6", "P8"}:
        return None
    memory = semantic_memory(session)
    definition = session.script["questions"][int(question_id[1:])]
    if any(memory.get(key, {}).get("status") == "contradictory" for key in definition["required_fields"]):
        return {
            "P2": "Recebi informações diferentes sobre quando começou ou como evoluiu. Qual delas devo considerar?",
            "P3": "Recebi informações diferentes sobre o impacto na rotina. Qual delas devo considerar?",
            "P4": "Recebi informações diferentes sobre seu histórico. Qual delas devo considerar?",
            "P5": "Recebi informações diferentes sobre o uso de medicamentos. Qual delas devo considerar?",
            "P6": "Recebi informações diferentes sobre alergias. Qual delas devo considerar?",
            "P8": "Recebi complementos diferentes. Qual informação devo considerar?",
        }[question_id]
    if question_id != "P2":
        return None
    boundary = _correction_boundary(session, question_id)
    known = {key for key in ("onset", "evolution")
             if memory.get(key, {}).get("status") in {"known", "negated"}
             and memory[key]["source_event_id"] > boundary}
    return {
        frozenset({"onset"}): "Desde que começou, o que mudou no que você está sentindo?",
        frozenset({"evolution"}): "Quando você percebeu isso pela primeira vez?",
    }.get(frozenset(known))


def _merge_observation(memory, key, observation):
    prior = memory[key]
    if observation.get("correction") or "value" not in prior:
        memory[key] = observation
    elif prior.get("status") in {"unknown", "declined", "uncertain"} and observation.get("status") in {"known", "negated"}:
        # A later direct answer can resolve an earlier non-answer. Both source
        # events remain in the audit history; only the current projection moves.
        memory[key] = observation
    elif not conversational_ai.same_normalized_value(prior["value"], observation["value"]):
        # Only treat an explicit literal extension as a supplement. Temporal or
        # polarity changes remain unresolved unless the patient corrects them.
        prior_phrase = _command(prior["value"])
        next_phrase = _command(observation["value"])
        extra = next_phrase.removeprefix(prior_phrase)
        if (prior["status"] == observation["status"] == "known"
                and extra != next_phrase and extra.startswith((" e também ", ", além de "))):
            memory[key] = observation
        else:
            memory[key] = {**prior, "status": "contradictory", "alternative": observation}



def semantic_history(session, *, since=None, verified_channel_only=False):
    """Return accepted text and processed media source turns for evidence anchoring."""
    sources = {}
    eligible = session.events.all()
    if since is not None:
        eligible = eligible.filter(recorded_at__gte=since)
    if verified_channel_only:
        eligible = eligible.filter(channel_incoming__external_ai_identity_verified=True)
    for question_id, answer in session.answers.items():
        if question_id not in {f"P{i}" for i in range(1, 9)} or answer.get("outcome") != "answered":
            continue
        for reference in answer.get("references", []):
            event_id = reference.get("source_id")
            event = eligible.filter(pk=event_id, question_id=question_id,
                                          kind__in=("response", "response_evaluated")).first()
            if event and event.data.get("source_text"):
                sources[event.pk] = {"event_id": event.pk, "question_id": question_id,
                                     "text": event.data["source_text"]}
    # Include recent spontaneous observations even if the containing reply
    # did not complete its stage. This lets their quotes be validated later.
    observed = eligible.filter(kind__in=("response", "response_evaluated"),
                               data__interpreter__observations__isnull=False)
    for event in observed.order_by("-pk")[:8]:
        if event.data.get("source_text"):
            sources[event.pk] = {"event_id": event.pk, "question_id": event.question_id,
                                 "text": event.data["source_text"]}
    if session.current_question in {f"P{i}" for i in range(1, 9)}:
        events = session.events.filter(question_id=session.current_question)
        correction = events.filter(kind="correction_requested").order_by("-pk").first()
        boundary = events.filter(kind__in=("response", "correction_requested")).order_by("-pk").first()
        if boundary is not None:
            events = events.filter(pk__gt=boundary.pk)
        # A recap correction reopens a stage after removing its old projection.
        # Keep the previous source turn available so unchanged fields can be
        # carried forward with their original evidence.
        if correction is not None:
            previous = correction.data.get("previous", {})
            for reference in previous.get("references", []):
                event = eligible.filter(pk=reference.get("source_id"), question_id=session.current_question,
                                        kind="response").first()
                if event and event.data.get("source_text"):
                    sources[event.pk] = {"event_id": event.pk, "question_id": event.question_id,
                                         "text": event.data["source_text"]}
        for event in eligible.filter(pk__in=events, kind="response_evaluated").order_by("pk"):
            if event.data.get("source_text"):
                sources[event.pk] = {"event_id": event.pk, "question_id": event.question_id,
                                     "text": event.data["source_text"]}
    # Processed media is a first-class evidence turn. Audio remains identified
    # as a patient transcript; OCR/document text remains document-originated.
    for event in eligible.filter(kind="multimodal_evidence").order_by("pk"):
        text = event.data.get("source_text")
        if isinstance(text, str) and text.strip():
            sources[event.pk] = {"event_id": event.pk, "question_id": event.question_id,
                                 "text": text[:2_000], "origin": event.data.get("source_kind", "patient_document")}
    return [sources[key] for key in sorted(sources)][-12:]


def interpret_multimodal_source(media_id, *, provider=None, semantic_work_id=None, semantic_attempt_id=None):
    """Interpret one completed I8 source into session memory through the shared gateway.

    This records evidence only. It does not mark an interview answer complete or
    advance E3. The next ordinary E3 transition may use these observations.
    """
    from . import ai_session_gate, conversation_media

    media = conversation_media.PilotConversationMedia.objects.select_related(
        "incoming__invite__session__consultation",
    ).filter(pk=media_id, state="succeeded").first()
    if media is None or media.metadata.get("transport") != "whatsapp_evolution":
        return False
    try:
        incoming, session = conversation_media._authorized_incoming(media.incoming_id)
    except (PermissionDenied, InterviewSession.DoesNotExist):
        return False
    if session.current_question not in {f"P{i}" for i in range(1, 9)}:
        return False
    gate_event = None
    if ai_session_gate.external_provider_selected():
        if not incoming.external_ai_identity_verified:
            return False
        gate_event = ai_session_gate.active_external_gate_event(session.pk)
        if gate_event is None or incoming.recorded_at < gate_event.created_at:
            return False

    source_event = session.events.filter(
        kind="multimodal_evidence", data__media_id=media.pk,
        data__source_version=media.source_version,
    ).order_by("-pk").first()
    if source_event is None or not source_event.data.get("source_text"):
        return False
    if session.events.filter(kind="multimodal_interpretation",
                             data__result_version=source_event.data.get("result_version")).exists():
        return False

    question = session.script["questions"][int(session.current_question[1:])]
    history = semantic_history(session, since=gate_event.created_at if gate_event else None,
                               verified_channel_only=gate_event is not None)[-8:]
    previous_answers = [{"question_id": item["question_id"], "text": item["text"],
                         "origin": item.get("origin", "patient_text")} for item in history]
    memory = semantic_memory(session, since=gate_event.created_at if gate_event else None,
                             verified_channel_only=gate_event is not None)
    provider_memory = {
        key: ({name: item[name] for name in ("status", "value") if name in item}
              | ({"alternative": item["alternative"]["value"]} if "alternative" in item else {}))
        for key, item in memory.items()
    }
    sources = []
    if media.kind in {"image", "pdf"}:
        sources = [conversation_media.ai_v1_media_source(media)]
    interpreted = conversational_ai.interpret_answer(
        question, source_event.data["source_text"], previous_answers=previous_answers,
        field_catalog=semantic_catalog(session) | {key: question["question_id"] for key in question["allowed_fields"]},
        memory=provider_memory, provider=provider, sources=sources,
        document_activity=_document_activity(session) if question["question_id"] == "P7" else None,
        consultation_id=session.consultation_id,
        current_origin=source_event.data.get("source_kind", "patient_document"),
    )
    if interpreted is None or not interpreted.fields:
        return False

    turn_event_ids = [item["event_id"] for item in history]
    observations = {}
    anchors_by_field = {}
    for field, value in interpreted.fields.items():
        anchors = interpreted.evidence.get(field, [])
        if not anchors:
            continue
        origins = []
        safe_anchors = []
        for anchor in anchors:
            if anchor["turn"] == "current":
                origin_id = source_event.pk
            else:
                turn_index = int(anchor["turn"].removeprefix("prior_")) - 1
                if turn_index < 0 or turn_index >= len(turn_event_ids):
                    continue
                origin_id = turn_event_ids[turn_index]
            origin_event = session.events.filter(pk=origin_id).only("kind", "data").first()
            if origin_event is None:
                continue
            origin_kind = (origin_event.data.get("source_kind") if origin_event.kind == "multimodal_evidence"
                           else "patient_text")
            if anchor["quote"] not in (origin_event.data.get("source_text") or ""):
                continue
            origins.append(origin_id)
            safe_anchors.append({"source_event_id": origin_id, "quote": anchor["quote"],
                                 "source_kind": origin_kind})
        if not safe_anchors:
            continue
        source_kind = safe_anchors[0]["source_kind"] if len({item["source_kind"] for item in safe_anchors}) == 1 else "multiple"
        observations[field] = {"status": _observation_status(value), "value": value,
                              "source_event_id": safe_anchors[0]["source_event_id"],
                              "source_event_ids": sorted(set(origins)), "source_kind": source_kind,
                              "anchors": safe_anchors}
        anchors_by_field[field] = safe_anchors
    if not observations:
        return False

    with transaction.atomic():
        locked = InterviewSession.objects.select_for_update().filter(pk=session.pk).first()
        locked_media = conversation_media.PilotConversationMedia.objects.select_for_update().filter(
            pk=media.pk, state="succeeded", source_version=media.source_version,
        ).first()
        if (locked is None or locked_media is None or locked.revision != session.revision
                or locked.state != "in_progress" or locked.current_question != question["question_id"]):
            return False
        locked_incoming = conversation_media.PilotWhatsAppIncoming.objects.select_for_update().filter(
            pk=incoming.pk, state="media_processed", invite__active=True, invite__state="accepted",
        ).first()
        if locked_incoming is None:
            return False
        if gate_event and not ai_session_gate.candidate_gate_is_current(locked.pk, gate_event.pk):
            return False
        if InterviewEvent.objects.filter(session=locked, kind="multimodal_interpretation",
                                         data__result_version=source_event.data.get("result_version")).exists():
            return True
        active_question = locked.current_question
        _event(locked, None, "multimodal_interpretation", late=True, question_id=active_question,
               origin="semantic_gateway", channel_incoming=locked_incoming,
               data={"source_event_id": source_event.pk, "source_version": media.source_version,
                     "result_version": source_event.data.get("result_version"),
                     "provider": interpreted.provider, "model": interpreted.model,
                     "latency_ms": interpreted.latency_ms, "observations": observations,
                     "anchors": anchors_by_field})
        _resolve_observed_answers(locked)
        if active_question in locked.answers:
            _advance(locked, use_memory=True)
            _finish(locked)
            progress = _progress(locked)
            # E3 transition and outbox intent commit together. Delivery remains
            # the responsibility of the existing WhatsApp outbox worker.
            from .whatsapp import _queue_outbound
            if not (locked.current_question == "P8" and "P8" in locked.answers
                    and documents_processing_pending(locked)):
                _queue_outbound(locked_incoming.invite, progress,
                                correlation_digest=locked_incoming.correlation_digest)
        else:
            progress = True  # Evidence was accepted, although this input did not complete the active stage.
        if semantic_work_id is not None:
            from django.utils import timezone
            from .models import PilotSemanticAttempt, PilotSemanticWork
            work = PilotSemanticWork.objects.select_for_update().filter(
                pk=semantic_work_id, incoming_id=locked_incoming.pk,
            ).first()
            if work is not None and work.source_version == media.source_version:
                work.state = "applied"
                work.failure_code = ""
                work.lease_until = None
                work.completed_at = timezone.now()
                work.provider_id = interpreted.provider
                work.model_id = interpreted.model
                work.save(update_fields=["state", "failure_code", "lease_until", "completed_at",
                                         "provider_id", "model_id", "updated_at"])
                if semantic_attempt_id is not None:
                    semantic_attempt = PilotSemanticAttempt.objects.select_for_update().filter(
                        pk=semantic_attempt_id, work=work, state="processing",
                    ).first()
                    if semantic_attempt is not None:
                        semantic_attempt.state = "applied"
                        semantic_attempt.provider_id = interpreted.provider
                        semantic_attempt.model_id = interpreted.model
                        semantic_attempt.latency_ms = interpreted.latency_ms
                        semantic_attempt.result_version = fingerprint({
                            "source_version": media.source_version, "observations": observations,
                            "anchors": anchors_by_field,
                        })
                        semantic_attempt.completed_at = timezone.now()
                        semantic_attempt.save(update_fields=["state", "provider_id", "model_id", "latency_ms",
                                                             "result_version", "completed_at"])
                        if semantic_attempt.number > 1:
                            from .models import PilotWhatsAppOperationalEvent
                            PilotWhatsAppOperationalEvent.objects.create(
                                consultation_id=locked.consultation_id, kind="semantic_recovered",
                            )
        return progress


def _normalize_clarification(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split()).rstrip(".!?")


def _distinct_clarification(session, definition, result, previous, fields):
    """Avoid repeating the same prompt; ask about only the still-missing facts."""
    prior = [_normalize_clarification(item.get("prompt", "")) for item in session.events.filter(
        kind="response_evaluated", question_id=session.current_question,
    ).values_list("data", flat=True) if item.get("prompt")]
    prior.append(_normalize_clarification(definition["prompt"]))
    current = (result.clarification or "").strip()
    if current and _normalize_clarification(current) not in prior:
        return result
    required = set(definition["required_fields"])
    missing = required - set(previous | fields)
    if session.current_question == "P2":
        if {"onset", "evolution"} <= missing:
            prompt = "Pode contar quando percebeu isso pela primeira vez e o que mudou desde então?"
        elif "onset" in missing:
            prompt = "Em que momento você percebeu isso pela primeira vez?"
        else:
            prompt = "Desde que começou, o que mudou na situação?"
    else:
        specific = {
            "P1": "Ainda não identifiquei o motivo. É uma consulta de rotina ou há algo específico que queira conversar com o médico?",
            "P3": "Qual atividade ficou mais difícil ou mudou? Pode ser, por exemplo, dormir, trabalhar ou caminhar.",
            "P4": "O que você lembra sobre alguma condição de saúde, cirurgia ou internação anterior? Se não souber, pode registrar isso.",
            "P5": "Você usa algum medicamento atualmente? Pode responder sim, não, não sabe ou preferir não responder.",
            "P6": "Você tem alguma alergia conhecida? Se não souber ou não tiver, diga qual dessas opções descreve melhor sua resposta.",
            "P7": "Você pode enviar fotos ou PDFs quando quiser durante a entrevista. Se já enviou tudo, diga que terminou; se não pretende enviar, diga isso.",
            "P8": "Que outra informação você gostaria de deixar registrada? Se não houver, pode dizer que não deseja acrescentar.",
        }
        if session.script.get("script", {}).get("version") in {"generic-2", "generic-3"} and session.current_question in specific:
            prompt = specific[session.current_question]
        else:
            labels = {"reason": "o motivo da consulta", "impact": "o impacto na rotina", "history": "o histórico mencionado",
                      "medication_use": "o uso de medicamentos",
                      "allergies": "a informação sobre alergias", "documents_decision": "se pretende enviar documentos",
                      "additional_information": "outra informação que queira registrar"}
            detail = ", ".join(labels.get(name, "a informação solicitada") for name in sorted(missing))
            prompt = f"Não consegui identificar {detail}. Pode explicar com outras palavras?"
    if _normalize_clarification(prompt) in prior:
        prompt = "Para eu registrar sua resposta com clareza, pode explicar esse ponto de outra forma?"
    return type(result)(result.classification, result.intent, result.fields, result.routine_visit, prompt)


@transaction.atomic
def evaluate_response(session_id, *, actor, expected_revision, question_id, source_text, recap_version=None,
                      channel_incoming=None, semantic_result=None, semantic_history_since=None,
                      allow_semantic_correction=False):
    """Apply a free-text answer in the fictitious pilot using the local evaluator."""
    session, actor = _locked(session_id, actor, expected_revision, doctor_only=channel_incoming is None)
    source_text = _text(source_text)
    command = _command(source_text)
    if session.state == "completed" or command in STOP_PHRASES or question_id in {"P0", "P9"}:
        progress = simulate_response(
            session_id, actor=actor, expected_revision=expected_revision, question_id=question_id,
            source_text=source_text, recap_version=recap_version, channel_incoming=channel_incoming,
        )
        intent = "stop" if progress.state == "paused" else "decline" if progress.state == "declined" else "answer"
        return EvaluatedReply(progress, "sufficient", intent)

    allowed_question_states = WAITING_STATES - {"evaluating"}
    if allow_semantic_correction:
        # A P9 correction and its evidence-backed answer are applied in one
        # inbox transaction before the reopened prompt is dispatched.
        allowed_question_states = allowed_question_states | {"not_presented"}
    _require(session.state == "in_progress" and question_id == session.current_question
             and session.question_state in allowed_question_states)
    participation = session.answers.get("P0", {})
    _require(participation.get("outcome") == "answered" and participation.get("references"),
             "explicit_acceptance_required")
    _require(session.clarification_reservation != "uncertain", "uncertain_clarification")
    # A fresh answer supersedes a proposal that has not been sent.
    session.clarification_reservation = None
    definition = session.script["questions"][int(question_id[1:])]
    previous_event = _partial_evidence(session)
    previous = previous_event.data["fields"] if previous_event is not None else {}
    prior_turns = semantic_history(session, since=semantic_history_since,
                                   verified_channel_only=semantic_history_since is not None)
    turn_sources = {f"prior_{index + 1}": item["text"] for index, item in enumerate(prior_turns)}
    turn_sources["current"] = source_text
    result = assess(definition, source_text, command, previous,
                    has_documents=_has_document_activity(session))
    negative_field = {"P5": "medication_use", "P6": "allergies"}.get(question_id)
    contextual_negative = (not previous and result.intent == "answer"
                           and conversational_ai.contextual_negative(negative_field, source_text))
    if contextual_negative:
        result = type(result)("sufficient", fields={negative_field: source_text.strip()})
    if question_id == "P5" and "medication_use" in previous and result.intent in {"unknown", "decline"}:
        # The patient declined or did not know the optional detail, not the already reported use.
        result = type(result)("sufficient")
    # Preserve deterministic control decisions. A language model is permitted
    # to interpret free text, but it cannot turn an E5-detected off-topic or
    # contradictory answer into a completed clinical step.
    if (result.intent != "answer" or result.conflict
            or result.classification == "off_topic"
            or result.classification == "contradictory" and not (_is_correction(source_text) or allow_semantic_correction)
            or command.startswith("corrigindo:") and result.classification == "sufficient"):
        if not (allow_semantic_correction and result.intent == "answer" and result.classification != "off_topic"):
            semantic_result = None
    interpreter = None
    if semantic_result is not None:
        try:
            fields = semantic_result["fields"]
            allowed = set(definition["allowed_fields"])
            catalog = semantic_catalog(session)
            classification = semantic_result["classification"]
            if (set(semantic_result) != {"session_id", "revision", "question_id", "answer_digest", "classification",
                                        "fields", "evidence", "clarification", "clarification_field",
                                        "provider", "model", "latency_ms"}
                    or semantic_result["session_id"] != session.pk or semantic_result["revision"] != session.revision
                    or semantic_result["question_id"] != question_id
                    or semantic_result["answer_digest"] != hashlib.sha256(source_text.encode("utf-8")).hexdigest()
                    or classification not in {"sufficient", "partial", "ambiguous", "contradictory", "off_topic"}
                    or type(fields) is not dict or set(fields) - (allowed | catalog.keys())
                    or type(semantic_result["latency_ms"]) is not int or not 0 <= semantic_result["latency_ms"] <= 20000
                    or any(not isinstance(semantic_result[name], str) or not semantic_result[name]
                           or len(semantic_result[name]) > 120
                           for name in ("provider", "model"))
                    or any(type(value) is not str or not value or len(value) > 500
                           for value in fields.values())
                    or semantic_result["clarification"] is not None
                    and (not isinstance(semantic_result["clarification"], str)
                         or len(semantic_result["clarification"]) > 220)
                    or semantic_result["clarification_field"] is not None
                    and semantic_result["clarification_field"] not in set(definition["required_fields"])):
                raise ValueError("invalid semantic proposal")
            evidence = semantic_result["evidence"]
            if type(evidence) is not dict or set(fields) != set(evidence):
                raise ValueError("invalid semantic evidence map")
            # Validate each proposed field independently. One unsupported
            # cross-stage value must not erase other correctly anchored facts.
            accepted_fields = {}
            accepted_evidence = {}
            for key, value in fields.items():
                try:
                    field_evidence = {key: evidence[key]}
                    conversational_ai.validate_anchored_fields(
                        {key: value}, field_evidence, turn_sources, previous_fields=previous,
                        document_activity=_document_activity(session) if question_id == "P7" else None,
                    )
                    conversational_ai.validate_spontaneous_fields(
                        {key: value}, field_evidence, allowed, source_text,
                    )
                except (KeyError, TypeError, ValueError):
                    continue
                accepted_fields[key] = value
                accepted_evidence[key] = evidence[key]
            fields = accepted_fields
            semantic_result = {**semantic_result, "fields": fields, "evidence": accepted_evidence}
            semantic_statuses = {key: _observation_status(value) for key, value in fields.items()}
            observations = {
                key: {"value": value, "status": _observation_status(value),
                      "correction": _is_correction(source_text)}
                for key, value in fields.items()
                if key not in allowed or semantic_statuses[key] in {"unknown", "declined"}
            } if classification != "off_topic" else {}
            semantically_unknown = {key for key, status in semantic_statuses.items()
                                    if key in allowed and status == "unknown"}
            semantically_declined = {key for key, status in semantic_statuses.items()
                                     if key in allowed and status == "declined"}
            fields = {key: value for key, value in fields.items()
                      if key in allowed and (_observation_status(value) not in {"unknown", "declined"}
                                             or question_id == "P8" and _observation_status(value) == "declined")}
            conflicts = {key for key, value in fields.items()
                         if key in previous and not conversational_ai.same_normalized_value(previous[key], value)}
            explicit_correction = (
                bool(conflicts) and (_is_correction(source_text) or allow_semantic_correction)
                and all(any(anchor["turn"] == "current" for anchor in semantic_result["evidence"][key])
                        for key in conflicts)
            )
            combined = previous | fields
            required = set(definition["required_fields"])
            if (conflicts and not explicit_correction) or classification == "contradictory":
                result = type(result)("contradictory", clarification=
                                      "Essa informação parece diferente do que você já informou. Qual resposta devo considerar?")
            elif classification in {"ambiguous", "partial"} and not fields:
                # A targeted semantic follow-up is permitted only for one
                # still-missing required field. E3 remains the coverage gate.
                if (semantic_result.get("clarification")
                        and semantic_result.get("clarification_field") in required - combined.keys()):
                    result = type(result)("partial", clarification=semantic_result["clarification"])
            elif classification == "off_topic":
                result = type(result)("off_topic", clarification=semantic_result.get("clarification") or definition["prompt"])
            else:
                proposed_clarification = semantic_result.get("clarification")
                proposed_target = semantic_result.get("clarification_field")
                unknown_conflicts = {
                    key for key in semantically_unknown
                    if key in previous and _observation_status(previous[key]) != "unknown"
                }
                if unknown_conflicts:
                    result = type(result)("contradictory", clarification=
                                          "Recebi informações diferentes sobre esse ponto. Qual delas devo considerar?")
                elif (classification == "sufficient" and required and required <= semantically_unknown
                      and definition["allow_unknown"]):
                    # An anchored semantic "I don't know" is an answer to the question, not missing syntax.
                    # Record it through E3's existing unknown outcome instead of letting E5 ask again.
                    result = type(result)("sufficient", "unknown")
                elif (classification == "sufficient" and required and required <= semantically_declined
                      and definition["allow_decline"]):
                    result = type(result)("sufficient", "decline")
                elif set(definition["required_fields"]) <= combined.keys():
                    result = type(result)("sufficient", fields=fields)
                elif fields:
                    result = type(result)("partial", fields=fields,
                                          clarification=(proposed_clarification
                                                         if proposed_target in required - combined.keys()
                                                         else None))
                else:
                    result = type(result)("ambiguous", clarification=semantic_result.get("clarification") or definition["prompt"])
            anchor_records = []
            for field_name, anchors in semantic_result["evidence"].items():
                for anchor in anchors:
                    record = {"field": field_name, "quote": anchor["quote"]}
                    if anchor["turn"] == "current":
                        record["source"] = "this_response"
                    else:
                        turn_index = int(anchor["turn"].removeprefix("prior_")) - 1
                        record["source_event_id"] = prior_turns[turn_index]["event_id"]
                    anchor_records.append(record)
            interpreter = {"provider": semantic_result["provider"], "model": semantic_result["model"],
                           "latency_ms": semantic_result["latency_ms"],
                           "evidence_contract": "anchored_quote_v1", "anchors": anchor_records}
            field_origins = {}
            for key in result.fields.keys() & semantic_result["evidence"].keys():
                anchors = semantic_result["evidence"][key]
                if all(anchor["turn"] == anchors[0]["turn"] for anchor in anchors) and anchors[0]["turn"] != "current":
                    index = int(anchors[0]["turn"].removeprefix("prior_")) - 1
                    field_origins[key] = prior_turns[index]["event_id"]
            if field_origins:
                interpreter["field_origins"] = field_origins
            if observations:
                interpreter["observations"] = observations
        except (KeyError, TypeError, ValueError):
            # A malformed or stale model proposal never changes the deterministic E5 result.
            interpreter = {"provider": "rejected", "evidence": "fallback_e5"}
    if question_id == "P2" and result.intent == "answer" and result.classification in {"partial", "sufficient"}:
        memory = semantic_memory(session)
        boundary = _correction_boundary(session, question_id)
        carried = {key: memory[key] for key in ("onset", "evolution")
                   if memory.get(key, {}).get("status") in {"known", "negated"} and key not in result.fields
                   and memory[key]["source_event_id"] > boundary}
        sourced = {key: item["value"] for key, item in carried.items()}
        combined = sourced | previous | result.fields
        if carried and result.fields and set(definition["required_fields"]) <= combined.keys():
            interpreter = interpreter or {"provider": "memory", "model": "literal"}
            interpreter.setdefault("field_origins", {}).update(
                {key: item["source_event_id"] for key, item in carried.items() if key not in previous},
            )
            result = type(result)("sufficient", fields=combined)
    if result.classification != "sufficient" and result.intent == "answer":
        result = _distinct_clarification(session, definition, result, previous, result.fields)
    prompt = prompt_kind = None

    if result.intent in {"unknown", "decline"} or result.classification == "sufficient":
        outcome = {"unknown": "unknown", "decline": "declined"}.get(result.intent, "answered")
        fields = result.fields
        carried = outcome == "answered" and bool(previous.keys() - fields.keys())
        if carried:
            fields = previous | fields
        _answer_regular(
            session, None if channel_incoming else actor, source_text, outcome, fields, result.routine_visit,
            classification=result.classification, previous_event=previous_event if carried else None,
            origin="whatsapp_evolution" if channel_incoming else "internal",
            channel_incoming=channel_incoming, interpreter=interpreter,
        )
    else:
        if _count(session) < definition["clarification_limit"]:
            session.clarification_reservation = "reserved"
            prompt, prompt_kind = result.clarification, "clarification"
        else:
            session.question_state = "awaiting_decision"
            if question_id == "P7" and session.documents:
                prompt = "Você pode confirmar o fim do envio de documentos ou pedir uma pausa."
            else:
                prompt = "Você pode informar que não sabe, preferir não responder ou pedir uma pausa."
            prompt_kind = "decision"
        _event(session, None if channel_incoming else actor, "response_evaluated", question_id=question_id, data={
            "source_text": source_text, "classification": result.classification, "fields": result.fields,
            "prompt": prompt, "prompt_kind": prompt_kind,
            **({"interpreter": interpreter} if interpreter else {}),
        }, origin="whatsapp_evolution" if channel_incoming else "internal",
            channel_incoming=channel_incoming)
    return EvaluatedReply(_finish(session), result.classification, result.intent, prompt, prompt_kind)


@transaction.atomic
def clarify(session_id, *, actor, expected_revision, action, channel_outbound=None):
    """Track a slot and a simulated send receipt. No evaluator or dispatcher runs here."""
    session, actor = _locked(session_id, actor, expected_revision, doctor_only=channel_outbound is None)
    _require(session.state == "in_progress"
             or (session.state == "paused" and session.resume_state == "in_progress"
                 and action in {"accepted", "not_sent"} and session.clarification_reservation == "uncertain"))
    reservation = session.clarification_reservation
    count = _count(session)
    details = {"slot": count + 1}
    if action in {"reserve", "decision"}:
        _require(session.question_state in WAITING_STATES - {"awaiting_decision"} and reservation is None)
        if action == "reserve":
            _require(count < 2, "clarification_limit")
            session.clarification_reservation = "reserved"
        else:
            _require(count == 2, "clarification_limit")
            session.question_state = "awaiting_decision"
            details = {}
    elif action == "uncertain":
        _require(reservation == "reserved")
        session.clarification_reservation = "uncertain"
    elif action in {"accepted", "not_sent"}:
        _require(reservation is not None)
        session.clarification_reservation = None
        if action == "accepted":
            session.clarification_counts[session.current_question] = count + 1
            session.question_state = "awaiting_clarification"
    else:
        raise InterviewError("Operação de esclarecimento desconhecida.", code="invalid_input")
    _event(session, None if channel_outbound else actor, f"clarification_{action}",
           question_id=session.current_question, data=details,
           origin="whatsapp_evolution" if channel_outbound else "internal",
           channel_outbound=channel_outbound)
    return _finish(session)


@transaction.atomic
def add_demo_document(session_id, *, actor, expected_revision, document_id, version):
    """Associate a fictitious document already marked as processing."""
    session, actor = _locked(session_id, actor, expected_revision, doctor_only=True)
    _require(session.state == "in_progress" and session.current_question == "P7"
             and session.question_state in WAITING_STATES)
    _require(type(document_id) is int and type(version) is str and re.fullmatch(r"[0-9a-f]{64}", version),
             "invalid_input")
    _require(not any(doc["document_id"] == document_id for doc in session.documents), "duplicate_document")
    document = {"document_id": document_id, "version": version, "status": "processing"}
    session.documents.append(document)
    _event(session, actor, "document_pending", question_id="P7", data=deepcopy(document))
    return _finish(session)




@transaction.atomic
def evaluation_state(session_id, *, actor, expected_revision, action):
    """Mark evaluation in flight or record a technical failure in the rehearsal."""
    session, actor = _locked(session_id, actor, expected_revision, doctor_only=True)
    _require(session.state == "in_progress" and session.clarification_reservation is None)
    if action == "begin":
        _require(session.question_state in {"awaiting_answer", "awaiting_clarification"})
        session.question_state = "evaluating"
    elif action == "failed":
        _require(session.question_state == "evaluating")
        session.question_state = "awaiting_clarification" if _count(session) else "awaiting_answer"
    else:
        raise InterviewError("Operação de avaliação desconhecida.", code="invalid_input")
    _event(session, actor, f"evaluation_{action}", question_id=session.current_question)
    return _finish(session)




@transaction.atomic
def record_whatsapp_agreement(session_id, *, actor, expected_revision, source_text, accepted,
                             channel_event_id, channel_incoming=None):
    """Apply an explicit P0 decision from the authenticated, persisted pilot inbox."""
    session, actor = _locked(session_id, actor, expected_revision, doctor_only=channel_incoming is None)
    _require(session.state == "awaiting_acceptance" and session.current_question == "P0"
             and session.question_state == "awaiting_answer")
    return _commit_agreement(session, actor, _text(source_text), accepted, channel_event_id,
                             channel_incoming=channel_incoming)


@transaction.atomic
def record_whatsapp_resume(session_id, *, actor, expected_revision, channel_incoming):
    session, actor = _locked(session_id, actor, expected_revision)
    _require(session.state == "paused")
    session.state, session.resume_state = session.resume_state, None
    _event(session, None, "participant_resume", question_id=session.current_question,
           origin="whatsapp_evolution", channel_incoming=channel_incoming)
    return _finish(session)
