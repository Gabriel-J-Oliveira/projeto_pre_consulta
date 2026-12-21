"""Explicit, reversible authorization for fictitious external-AI interviews."""
import hashlib
import hmac
import os

from django.contrib.auth import get_user_model
from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from .models import (Clinic, Consultation, InterviewSession, Patient, PatientClinic,
                     PilotConversationalAIDemoContactPolicyEvent,
                     PilotConversationalAISessionGateEvent,
                     PilotWhatsAppInvite, PilotWhatsAppIncoming,
                     PilotWhatsAppOutbound, PilotWhatsAppTestContactAuthorization)
from .phone_numbers import normalize_phone, PhoneNumberError


class AISessionGateError(Exception):
    """Sanitized operational error; never contains session or patient content."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _enabled(name):
    return os.getenv(name, "false").strip().casefold() in {"true", "1", "yes"}


def external_provider_selected():
    return os.getenv("PRECONSULTA_CONVERSATIONAL_AI_PROVIDER", "ollama").strip().casefold() in {
        "openai_compatible", "openai_responses",
    }


def _external_runtime_ready():
    provider = os.getenv("PRECONSULTA_CONVERSATIONAL_AI_PROVIDER", "ollama").strip().casefold()
    endpoint = os.getenv("PRECONSULTA_AI_BASE_URL", "").strip()
    if provider == "openai_responses" and not endpoint:
        endpoint = "https://api.openai.com/v1"
    return (
        _enabled("PRECONSULTA_CONVERSATIONAL_AI_ENABLED")
        and external_provider_selected()
        and _enabled("PRECONSULTA_AI_ALLOW_EXTERNAL_DATA")
        and _enabled("PRECONSULTA_AI_SESSION_GATE_ENABLED")
        and os.getenv("PRECONSULTA_DEPLOYMENT_ENV", "production").strip().casefold() == "homologation"
        and bool(os.getenv("PRECONSULTA_AI_API_KEY", "").strip())
        and bool(endpoint)
        and bool(os.getenv("PRECONSULTA_AI_MODEL", "").strip())
    )


def _policy_operator():
    username = os.getenv("PRECONSULTA_AI_DEMO_POLICY_OPERATOR", "").strip()
    return get_user_model().objects.filter(username=username, is_active=True, is_staff=True).first() if username else None


def demo_contact_policy_ui_enabled(actor=None):
    """The contact-policy UI is opt-in and limited to its configured staff operator."""
    if (not _enabled("PRECONSULTA_AI_DEMO_CONTACT_POLICY_UI_ENABLED")
            or os.getenv("PRECONSULTA_DEPLOYMENT_ENV", "production").strip().casefold() != "homologation"):
        return False
    operator = _policy_operator()
    return bool(operator and (actor is None or (actor.is_authenticated and actor.pk == operator.pk)))


def _contact_fingerprint(patient, clinic, instance):
    try:
        phone = normalize_phone(patient.phone)
    except PhoneNumberError:
        return ""
    scoped = f"{patient.pk}:{clinic.pk}:{instance}:{phone}".encode("utf-8")
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), scoped, hashlib.sha256).hexdigest()


@transaction.atomic
def set_demo_contact_policy(*, actor, patient_id, clinic_id, instance, enabled, reason,
                            fictitious_data_confirmed=False):
    """Append an auditable, scoped approval or revocation for a test contact."""
    if not demo_contact_policy_ui_enabled(actor):
        raise PermissionDenied("ai_demo_contact_policy_operator_required")
    if type(enabled) is not bool:
        raise ValidationError("Estado da autorização inválido.")
    if enabled and not fictitious_data_confirmed:
        raise ValidationError("Confirme que o contato pertence a um cadastro fictício controlado.")
    if not isinstance(reason, str) or len(reason.strip()) < 12 or len(reason.strip()) > 300:
        raise ValidationError("A justificativa precisa ter entre 12 e 300 caracteres.")
    patient = Patient.objects.select_for_update().filter(pk=patient_id).first()
    clinic = Clinic.objects.select_for_update().filter(pk=clinic_id).first()
    if patient is None or clinic is None:
        raise ValidationError("Paciente ou clínica indisponível.")
    if not (PatientClinic.objects.filter(patient=patient, clinic=clinic).exists()
            or Consultation.objects.filter(patient=patient, clinic=clinic).exists()):
        raise ValidationError("O cadastro não está vinculado a esta clínica.")
    instance = str(instance or "").strip()
    if not instance or len(instance) > 64:
        raise ValidationError("A instância WhatsApp não está configurada.")
    previous = PilotConversationalAIDemoContactPolicyEvent.objects.filter(
        patient=patient, clinic=clinic, instance=instance,
    ).order_by("-pk").first()
    if not enabled:
        if previous is None or not previous.enabled:
            raise ValidationError("Não existe autorização ativa para revogar.")
        fingerprint = previous.contact_fingerprint
    else:
        fingerprint = _contact_fingerprint(patient, clinic, instance)
        if not fingerprint:
            raise ValidationError("O telefone cadastrado não está válido.")
        test_authorized = PilotWhatsAppTestContactAuthorization.objects.filter(
            patient=patient, clinic=clinic, instance=instance, participant_authorized=True,
        ).exists()
        invitation_matches = False
        for recipient in PilotWhatsAppInvite.objects.filter(
                instance=instance, session__consultation__patient=patient,
                session__consultation__clinic=clinic).values_list("recipient", flat=True):
            try:
                if normalize_phone(recipient) == normalize_phone(patient.phone):
                    invitation_matches = True
                    break
            except PhoneNumberError:
                continue
        if not (test_authorized and invitation_matches):
            raise ValidationError("É necessária uma autorização de participante e um convite de teste para este contato.")
        if previous and previous.enabled and previous.contact_fingerprint == fingerprint:
            return previous
    if previous and previous.enabled is enabled and previous.contact_fingerprint == fingerprint:
        return previous
    return PilotConversationalAIDemoContactPolicyEvent.objects.create(
        patient=patient, clinic=clinic, instance=instance, contact_fingerprint=fingerprint,
        enabled=enabled, operator=actor, reason=reason.strip(),
        fictitious_data_confirmed=bool(enabled and fictitious_data_confirmed),
    )


def _contact_is_approved(session, invite):
    consultation = session.consultation
    try:
        current_entry = contact_policy_entry(consultation, invite)
    except PhoneNumberError:
        return False
    if _enabled("PRECONSULTA_AI_DEMO_CONTACT_POLICY_UI_ENABLED"):
        fingerprint = _contact_fingerprint(consultation.patient, consultation.clinic, invite.instance)
        if fingerprint:
            event = PilotConversationalAIDemoContactPolicyEvent.objects.filter(
                patient=consultation.patient, clinic=consultation.clinic, instance=invite.instance,
            ).order_by("-pk").first()
            if event:
                return bool(event.contact_fingerprint == fingerprint and event.enabled
                            and event.fictitious_data_confirmed)
    return current_entry in {
        item.strip() for item in os.getenv("PRECONSULTA_AI_DEMO_APPROVED_CONTACTS", "").split(",")
    }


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
        session__consultation__appointment_status=Consultation.APPOINTMENT_SCHEDULED,
    ).exclude(pk=invite.pk)
    others = others.exclude(session__consultation__status=Consultation.STATUS_CANCELLED)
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
    try:
        if (not _contact_is_approved(session, invite)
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


@transaction.atomic
def revoke_external_ai_session_gate(session_id, *, actor, reason):
    """Allow an authorized lifecycle operation to revoke a gate without staff privilege."""
    user_model = get_user_model()
    actor = user_model.objects.filter(pk=getattr(actor, "pk", None), is_active=True).first()
    if actor is None or not isinstance(reason, str) or not 8 <= len(reason.strip()) <= 300:
        raise PermissionDenied("ai_gate_revoke_not_authorized")
    session = InterviewSession.objects.select_for_update().select_related("consultation").filter(
        pk=session_id,
    ).first()
    if session is None:
        raise PermissionDenied("ai_gate_revoke_not_authorized")
    from .state_engine import authorized_roles
    if not authorized_roles(actor, session.consultation):
        raise PermissionDenied("ai_gate_revoke_not_authorized")
    current = PilotConversationalAISessionGateEvent.objects.filter(session=session).order_by("-pk").first()
    if current is None or not current.enabled:
        return current
    return PilotConversationalAISessionGateEvent.objects.create(
        session=session, enabled=False, operator=actor, reason=reason.strip(),
        fictitious_data_confirmed=False,
    )


def candidate_gate_is_current(session_id, event_id):
    current_id = current_external_gate_event_id(session_id)
    return current_id is not None and current_id == event_id
