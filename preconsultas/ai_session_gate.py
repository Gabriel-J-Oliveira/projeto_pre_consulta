"""Explicit, reversible authorization for one fictitious external-AI session."""
import os

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from .models import (InterviewSession, PilotConversationalAISessionGateEvent,
                     PilotWhatsAppInvite, PilotWhatsAppIncoming, PilotWhatsAppTestContactAuthorization,
                     PilotWhatsAppOutbound)


class AISessionGateError(Exception):
    """Sanitized operational error; never contains session or patient content."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _enabled(name):
    return os.getenv(name, "false").strip().casefold() in {"true", "1", "yes"}


def _ids(name):
    result = set()
    for value in os.getenv(name, "").split(","):
        value = value.strip()
        if value.isdecimal() and int(value) > 0:
            result.add(int(value))
    return result


def external_provider_selected():
    return (os.getenv("PRECONSULTA_CONVERSATIONAL_AI_PROVIDER", "ollama").strip().casefold()
            == "openai_compatible")


def _external_runtime_ready(session_id):
    allowed_sessions = _ids("PRECONSULTA_AI_DEMO_ALLOWED_SESSION_IDS")
    return (
        _enabled("PRECONSULTA_CONVERSATIONAL_AI_ENABLED")
        and external_provider_selected()
        and _enabled("PRECONSULTA_AI_ALLOW_EXTERNAL_DATA")
        and _enabled("PRECONSULTA_AI_SESSION_GATE_ENABLED")
        and os.getenv("PRECONSULTA_DEPLOYMENT_ENV", "production").strip().casefold() == "homologation"
        and bool(os.getenv("PRECONSULTA_AI_API_KEY", "").strip())
        and bool(os.getenv("PRECONSULTA_AI_BASE_URL", "").strip())
        and bool(os.getenv("PRECONSULTA_AI_MODEL", "").strip())
        and len(allowed_sessions) == 1
        and session_id in allowed_sessions
    )


def _eligible_fictitious_invite(session):
    consultation = session.consultation
    consultation_ids = _ids("PRECONSULTA_AI_DEMO_ALLOWED_CONSULTATION_IDS")
    if (consultation.pk is None
            or len(consultation_ids) != 1 or consultation.pk not in consultation_ids):
        return False
    patient_ids = _ids("PILOT_WA_TEST_ALLOWED_PATIENT_IDS")
    if len(patient_ids) != 1 or consultation.patient_id not in patient_ids:
        return False
    authorization = PilotWhatsAppTestContactAuthorization.objects.filter(
        consultation_id=consultation.pk, patient_id=consultation.patient_id,
        clinic_id=consultation.clinic_id, participant_authorized=True,
    ).first()
    if authorization is None:
        return False
    invite = PilotWhatsAppInvite.objects.filter(session_id=session.pk).first()
    return bool(invite and invite.active and invite.state == "accepted"
                and invite.instance == authorization.instance)


def active_external_gate_event(session_id):
    """Return the current audit grant only while all runtime/environment gates agree."""
    if not _external_runtime_ready(session_id):
        return None
    session = InterviewSession.objects.select_related("consultation").filter(pk=session_id).first()
    if session is None or not _eligible_fictitious_invite(session):
        return None
    event = PilotConversationalAISessionGateEvent.objects.filter(session_id=session_id).order_by("-pk").first()
    if event is None or not event.enabled or not event.fictitious_data_confirmed:
        return None
    return event


def current_external_gate_event_id(session_id):
    event = active_external_gate_event(session_id)
    return event.pk if event else None


def _validate_enable_request(session, actor, *, reason, fictitious_data_confirmed):
    if not actor.is_active or not (actor.is_staff or actor.is_superuser):
        raise PermissionDenied("ai_gate_operator_required")
    if not _external_runtime_ready(session.pk):
        raise AISessionGateError("external_ai_configuration_not_ready")
    if not fictitious_data_confirmed:
        raise AISessionGateError("fictitious_data_confirmation_required")
    if session.state != "in_progress" or session.current_question not in {f"P{i}" for i in range(1, 9)}:
        raise AISessionGateError("session_not_active_in_interview")
    if not _eligible_fictitious_invite(session):
        raise AISessionGateError("session_not_authorized_for_demo")
    invite = PilotWhatsAppInvite.objects.filter(session_id=session.pk).first()
    if (PilotWhatsAppIncoming.objects.filter(invite_id=invite.pk, state="pending").exists()
            or PilotWhatsAppOutbound.objects.filter(invite_id=invite.pk, state__in=("pending", "sending")).exists()):
        raise AISessionGateError("session_has_pending_messages")
    if not isinstance(reason, str) or len(reason.strip()) < 12 or len(reason.strip()) > 300:
        raise ValidationError("O motivo precisa ter entre 12 e 300 caracteres.")


@transaction.atomic
def set_external_ai_session_gate(session_id, *, actor, enabled, reason,
                                 fictitious_data_confirmed=False):
    """Append an auditable enable/revoke event; never edits interview state."""
    if type(enabled) is not bool:
        raise ValidationError("Estado da autorização inválido.")
    if not actor.is_active or not (actor.is_staff or actor.is_superuser):
        raise PermissionDenied("ai_gate_operator_required")
    session = InterviewSession.objects.select_for_update().select_related("consultation").filter(
        pk=session_id,
    ).first()
    if session is None:
        raise AISessionGateError("session_not_found")
    if enabled:
        _validate_enable_request(
            session, actor, reason=reason, fictitious_data_confirmed=fictitious_data_confirmed,
        )
    elif not isinstance(reason, str) or len(reason.strip()) < 8 or len(reason.strip()) > 300:
        raise ValidationError("O motivo de desativação precisa ter entre 8 e 300 caracteres.")

    current = PilotConversationalAISessionGateEvent.objects.filter(session=session).order_by("-pk").first()
    if current and current.enabled is enabled:
        return current
    return PilotConversationalAISessionGateEvent.objects.create(
        session=session, enabled=enabled, operator=actor, reason=reason.strip(),
        fictitious_data_confirmed=bool(enabled and fictitious_data_confirmed),
    )


def candidate_gate_is_current(session_id, event_id):
    current_id = current_external_gate_event_id(session_id)
    return current_id is not None and current_id == event_id
