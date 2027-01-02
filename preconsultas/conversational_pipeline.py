"""Durable orchestration and audit for semantic conversation work.

The module deliberately owns retries/leases only. Interpretation remains in
the provider-neutral gateway, and all domain transitions remain in E3.
"""
import hashlib
import random
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from . import ai_session_gate
from .models import (
    InterviewSession, PilotSemanticAttempt, PilotSemanticWork,
    PilotWhatsAppIncoming, PilotWhatsAppOperationalEvent,
)

LEASE_SECONDS = 150
MAX_ATTEMPTS = 8
RETRYABLE = {
    "provider_rate_limited", "transport_unavailable",
    "evaluation_timeout", "provider_unavailable", "provider_timeout", "provider_server_error",
    "incomplete_response", "generation_truncated", "invalid_json",
    "invalid_model_shape", "provider_envelope_invalid_shape",
    "provider_envelope_invalid_json", "response_too_large",
}


def _source_version(incoming, media=None):
    return media.source_version if media is not None else incoming.event_version


def ensure_work(incoming_id, *, media=None):
    incoming = PilotWhatsAppIncoming.objects.select_related("invite__session").get(pk=incoming_id)
    work, _ = PilotSemanticWork.objects.get_or_create(
        incoming=incoming,
        defaults={
            "media": media,
            "source_version": _source_version(incoming, media),
            "expected_revision": incoming.invite.session.revision,
        },
    )
    # A message is immutable. A media source version may only be associated
    # once; a mismatch is a terminal integrity issue, never silently replaced.
    if (work.source_version != _source_version(incoming, media)
            or (media is not None and work.media_id not in {None, media.pk})):
        raise ValueError("semantic_source_version_conflict")
    if media is not None and work.media_id is None:
        PilotSemanticWork.objects.filter(pk=work.pk, media__isnull=True).update(media=media)
        work.media = media
    return work


def claim(work_id):
    """Claim one semantic item and append its versioned provider attempt."""
    now = timezone.now()
    with transaction.atomic():
        work = PilotSemanticWork.objects.select_for_update().filter(pk=work_id).first()
        if work is None or work.state in {"applied", "no_fields", "obsolete", "blocked", "needs_attention"}:
            return None
        if work.available_at > now or (work.state == "processing" and work.lease_until and work.lease_until > now):
            return None
        if work.state == "processing":
            previous = work.attempts.order_by("-number").first()
            if previous and previous.state == "processing":
                previous.state = "retrying"
                previous.failure_code = "worker_interrupted"
                previous.completed_at = now
                previous.save(update_fields=["state", "failure_code", "completed_at"])
        if work.attempt_count >= MAX_ATTEMPTS:
            prior_state = work.state
            work.state = "needs_attention"
            work.failure_code = "retries_exhausted"
            work.lease_until = None
            work.completed_at = now
            work.save(update_fields=["state", "failure_code", "lease_until", "completed_at", "updated_at"])
            if prior_state != "needs_attention":
                PilotWhatsAppOperationalEvent.objects.create(
                    consultation_id=work.incoming.invite.session.consultation_id,
                    kind="semantic_attention",
                )
            return None
        cycle_number = work.attempt_count + 1
        sequence_number = work.attempts.order_by("-number").values_list("number", flat=True).first() or 0
        number = sequence_number + 1
        attempt = PilotSemanticAttempt.objects.create(
            work=work, number=number, source_version=work.source_version,
            expected_revision=work.expected_revision, started_at=now,
        )
        work.attempt_count = cycle_number
        work.state = "processing"
        work.failure_code = ""
        work.lease_until = now + timedelta(seconds=LEASE_SECONDS)
        work.save(update_fields=["attempt_count", "state", "failure_code", "lease_until", "updated_at"])
        if sequence_number == 0:
            PilotWhatsAppOperationalEvent.objects.create(
                consultation_id=work.incoming.invite.session.consultation_id, kind="semantic_processing",
            )
        return work, attempt


def _retry_delay(number, retry_after):
    base = min(8 * (2 ** min(max(number - 1, 0), 5)), 240)
    jittered = random.uniform(base * 0.75, base * 1.25)
    if type(retry_after) in {int, float} and 0 <= retry_after <= 3_600:
        jittered = max(jittered, float(retry_after))
    return min(int(jittered + 0.999), 3_600)


def finish_attempt(attempt_id, *, state, failure_code="", result=None, provider_id="", model_id="",
                   latency_ms=None, retry_after=None, terminal=False):
    """Persist a safe outcome; no raw provider exception/body is stored."""
    now = timezone.now()
    with transaction.atomic():
        attempt = PilotSemanticAttempt.objects.select_for_update().select_related("work").get(pk=attempt_id)
        work = PilotSemanticWork.objects.select_for_update().get(pk=attempt.work_id)
        prior_state = work.state
        if attempt.state != "processing":
            return work
        if result is not None:
            attempt.result = result
            attempt.result_version = hashlib.sha256(
                (work.source_version + ":" + str(attempt.number) + ":" + repr(result)).encode("utf-8"),
            ).hexdigest()
        attempt.state = state
        attempt.failure_code = failure_code[:64]
        attempt.provider_id = provider_id[:80]
        attempt.model_id = model_id[:120]
        attempt.latency_ms = latency_ms if type(latency_ms) is int and latency_ms >= 0 else None
        attempt.completed_at = now
        if state == "retrying" and not terminal and work.attempt_count < MAX_ATTEMPTS:
            delay = _retry_delay(attempt.number, retry_after)
            attempt.retry_at = now + timedelta(seconds=delay)
            work.state = "retrying"
            work.available_at = attempt.retry_at
            work.failure_code = failure_code[:64]
            work.lease_until = None
            work.completed_at = None
        else:
            if state == "retrying":
                state, terminal, failure_code = "failed", True, "retries_exhausted"
                attempt.state, attempt.failure_code = state, failure_code
            work.state = "needs_attention" if terminal else {
                "applied": "applied", "no_fields": "no_fields", "obsolete": "obsolete",
                "blocked": "blocked", "rejected": "needs_attention", "failed": "needs_attention",
            }.get(state, "needs_attention")
            work.failure_code = failure_code[:64]
            work.lease_until = None
            work.completed_at = now
        attempt.save(update_fields=["state", "failure_code", "provider_id", "model_id", "latency_ms",
                                    "result", "result_version", "retry_at", "completed_at"])
        work.save(update_fields=["state", "available_at", "failure_code", "lease_until", "completed_at", "updated_at"])
        if work.state != prior_state and work.state in {"retrying", "needs_attention"}:
            kind = {"retrying": "semantic_waiting_provider", "needs_attention": "semantic_attention"}[work.state]
            PilotWhatsAppOperationalEvent.objects.create(
                consultation_id=work.incoming.invite.session.consultation_id, kind=kind,
            )
        elif (work.state == "applied" and prior_state in {"retrying", "needs_attention"}) or (
                work.state == "applied" and attempt.number > 1):
            PilotWhatsAppOperationalEvent.objects.create(
                consultation_id=work.incoming.invite.session.consultation_id, kind="semantic_recovered",
            )
        return work


def recover_expired_leases():
    """Move abandoned work back to a bounded retry queue after worker restart."""
    expired = PilotSemanticWork.objects.filter(state="processing", lease_until__lte=timezone.now()).order_by("pk")
    recovered = 0
    for work_id in list(expired.values_list("pk", flat=True)[:100]):
        with transaction.atomic():
            work = PilotSemanticWork.objects.select_for_update().filter(
                pk=work_id, state="processing", lease_until__lte=timezone.now(),
            ).first()
            if not work:
                continue
            attempt = work.attempts.order_by("-number").first()
            if attempt and attempt.state == "processing":
                attempt.state = "retrying"
                attempt.failure_code = "worker_interrupted"
                attempt.completed_at = timezone.now()
                attempt.save(update_fields=["state", "failure_code", "completed_at"])
            if work.attempt_count >= MAX_ATTEMPTS:
                work.state = "needs_attention"
                work.failure_code = "retries_exhausted"
                work.completed_at = timezone.now()
            else:
                work.state = "retrying"
                work.failure_code = "worker_interrupted"
                work.available_at = timezone.now() + timedelta(seconds=_retry_delay(work.attempt_count, None))
            work.lease_until = None
            work.save(update_fields=["state", "failure_code", "available_at", "lease_until", "completed_at", "updated_at"])
            if work.state == "needs_attention":
                PilotWhatsAppOperationalEvent.objects.create(
                    consultation_id=work.incoming.invite.session.consultation_id,
                    kind="semantic_attention",
                )
            recovered += 1
    return recovered


def retryable_error(error):
    code = getattr(error, "code", "provider_unavailable")
    if code in {"provider_authentication_failed", "provider_not_configured", "external_data_not_authorized"}:
        return code, False
    if code == "provider_rate_limited" and getattr(error, "retry_after", None) is None:
        # The 429 is temporary unless the provider explicitly categorizes a
        # quota exhaustion; do not infer permanent exhaustion from status alone.
        return code, True
    return code, code in RETRYABLE


def session_queue_status(session):
    works = PilotSemanticWork.objects.filter(incoming__invite__session=session)
    pending = list(works.filter(state__in=["queued", "processing", "retrying"]).order_by("pk")[:1])
    failed = list(works.filter(state="needs_attention").order_by("-updated_at")[:1])
    if pending:
        item = pending[0]
        return {"state": item.state, "failure_code": item.failure_code, "retry_at": item.available_at,
                "work_id": item.pk, "can_recover": False}
    if failed:
        item = failed[0]
        return {"state": item.state, "failure_code": item.failure_code, "retry_at": None,
                "work_id": item.pk, "can_recover": True}
    recovered = works.filter(state="applied", attempts__number__gt=1).order_by("-updated_at").first()
    if recovered:
        return {"state": "recovered", "failure_code": "", "retry_at": None,
                "work_id": recovered.pk, "can_recover": False}
    return {"state": "idle", "failure_code": "", "retry_at": None, "work_id": None, "can_recover": False}


def request_recovery(work_id, *, actor):
    """Audited manual recovery of semantic work only; never re-fetches media."""
    now = timezone.now()
    with transaction.atomic():
        work = PilotSemanticWork.objects.select_for_update().select_related(
            "incoming__invite__session__consultation",
        ).filter(pk=work_id).first()
        if work is None:
            return False
        session = InterviewSession.objects.select_for_update().filter(
            pk=work.incoming.invite.session_id,
            consultation__appointment_status="scheduled",
        ).first()
        eligible_stage = bool(
            session and (
                (session.state == "in_progress" and session.current_question in {f"P{i}" for i in range(1, 9)})
                or (session.state == "awaiting_confirmation" and session.current_question == "P9")
            )
        )
        if session is None or not eligible_stage:
            return False
        if (not work.incoming.invite.active or work.incoming.invite.state != "accepted"
                or work.incoming.state not in {"pending", "media_processed"}):
            return False
        if work.state != "needs_attention":
            return False
        if ai_session_gate.external_provider_selected():
            gate = ai_session_gate.active_external_gate_event(session.pk)
            if (gate is None or not work.incoming.external_ai_identity_verified
                    or work.incoming.recorded_at < gate.created_at):
                return False
        previous_attempts = work.attempt_count
        work.state = "queued"
        work.attempt_count = 0
        work.available_at = now
        work.lease_until = None
        work.failure_code = "operator_recovery_requested"
        work.completed_at = None
        work.save(update_fields=["state", "attempt_count", "available_at", "lease_until", "failure_code",
                                 "completed_at", "updated_at"])
        PilotWhatsAppIncoming.objects.filter(pk=work.incoming_id).update(semantic_retry_at=None)
        from .interview import _event
        _event(session, actor, "semantic_recovery_requested", late=True, question_id=session.current_question,
               origin="aurora_operator", channel_incoming=work.incoming,
               data={"semantic_work_id": work.pk, "attempt_count": previous_attempts})
        return True
