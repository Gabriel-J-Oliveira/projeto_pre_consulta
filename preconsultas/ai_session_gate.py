"""Explicit, reversible authorization for fictitious external-AI interviews."""
import os

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from .models import (Consultation, InterviewSession, PilotConversationalAISessionGateEvent,
                     PilotWhatsAppInvite, PilotWhatsAppIncoming,
                     PilotWhatsAppOutbound)
from .phone_numbers import normalize_phone, PhoneNumberError


class AISessionGateError(Exception):
    """Sanitized operational error; never contains session or patient content."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _enabled(name):
    return os.getenv(name, "false").strip().casefold() in {"true", "1", "yes"}


def external_provider_selected():
    return (os.getenv("PRECONSULTA_CONVERSATIONAL_AI_PROVIDER", "ollama").strip().casefold()
            == "openai_compatible")


def _external_runtime_ready():
    return (
        _enabled("PRECONSULTA_CONVERSATIONAL_AI_ENABLED")
        and external_provider_selected()
        and _enabled("PRECONSULTA_AI_ALLOW_EXTERNAL_DATA")
        and _enabled("PRECONSULTA_AI_SESSION_GATE_ENABLED")
        and os.getenv("PRECONSULTA_DEPLOYMENT_ENV", "production").strip().casefold() == "homologation"
        and bool(os.getenv("PRECONSULTA_AI_API_KEY", "").strip())
        and bool(os.getenv("PRECONSULTA_AI_BASE_URL", "").strip())
        and bool(os.getenv("PRECONSULTA_AI_MODEL", "").strip())
    )


def _policy_operator():
    username = os.getenv("PRECONSULTA_AI_DEMO_POLICY_OPERATOR", "").strip()
    return get_user_model().objects.filter(username=username, is_active=True, is_staff=True).first() if username else None


def contact_policy_entry(consultation, invite):
    """Pin the approved contact and its scope so editing a phone cannot extend the grant."""
    return f"{consultation.patient_id}:{consultation.clinic_id}:{invite.instance}:{normalize_phone(invite.recipient)}"


def recipient_route_is_unique(invite):
    """Fail closed across clinics when untagged WhatsApp replies share a destination."""
    try:
        number = normalize_phone(invite.recipient)
    except PhoneNumberError:
        return False
    others = PilotWhatsAppInvite.objects.filter(
        instance=invite.instance, active=True, state__in=("pending", "sending", "uncertain", "accepted"),
        session__state__in=("created", "awaiting_acceptance", "in_progress", "awaiting_confirmation", "paused"),
    ).exclude(pk=invite.pk)
    for recipient in others.values_list("recipient", flat=True):
        try:
            if normalize_phone(recipient) == number:
                return False
        except PhoneNumberError:
            continue
    return True


def _eligible_fictitious_invite(session):
    consultation = session.consultation
    if (session.state != "in_progress" or session.current_question not in {f"P{i}" for i in range(1, 9)}
            or consultation.appointment_status != Consultation.APPOINTMENT_SCHEDULED
            or consultation.status == Consultation.STATUS_CANCELLED):
        return False
    invite = PilotWhatsAppInvite.objects.filter(session_id=session.pk).first()
    if not (invite and invite.active and invite.state == "accepted" and recipient_route_is_unique(invite)):
        return False
    approved = {item.strip() for item in os.getenv("PRECONSULTA_AI_DEMO_APPROVED_CONTACTS", "").split(",")}
    try:
        if (contact_policy_entry(consultation, invite) not in approved
                or normalize_phone(consultation.patient.phone) != normalize_phone(invite.recipient)):
            return False
    except PhoneNumberError:
        return False
    return session.events.filter(
        kind="accepted", question_id="P0", origin="whatsapp_evolution",
        channel_incoming__invite=invite, channel_incoming__external_ai_identity_verified=True,
    ).exists()


def grant_after_whatsapp_acceptance(session_id):
    """Called under the P0 transition lock. A prior revocation prevents re-grant."""
    if not _external_runtime_ready():
        return None
    session = InterviewSession.objects.get(pk=session_id)
    operator = _policy_operator()
    if (operator is None or session.current_question != "P1" or not _eligible_fictitious_invite(session)
            or session.conversational_ai_gate_events.exists()):
        return None
    return PilotConversationalAISessionGateEvent.objects.create(
        session=session, enabled=True, operator=operator, fictitious_data_confirmed=True,
        reason="Aceite WhatsApp verificado sob a política administrativa de contatos fictícios.",
    )


def active_external_gate_event(session_id):
    """Return the current audit grant only while all runtime/environment gates agree."""
    if not _external_runtime_ready() or _policy_operator() is None:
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
    if not _external_runtime_ready() or _policy_operator() is None:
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
