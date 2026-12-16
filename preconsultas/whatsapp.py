"""Durable inbox and outbox for the invitation and explicit P0 pilot reply."""
from datetime import datetime, timedelta, timezone as utc
import json
import logging
import os
import re
import hmac
import hashlib
from secrets import randbelow, token_hex
from django.db.models import Q

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from . import interview, conversational_ai, ai_session_gate
from .answer_evaluation import DECLINE as DECLINE_ANSWERS, UNKNOWN as UNKNOWN_ANSWERS
from .models import (Consultation, InterviewEvent, InterviewSession, PilotWhatsAppDeliveryAttempt,
                     Patient, PilotWhatsAppIdentityBinding, PilotWhatsAppIncoming, PilotWhatsAppInvite,
                     PilotWhatsAppOperationalEvent, PilotWhatsAppOutbound,
                     PilotWhatsAppQuarantinedEvent, PilotWhatsAppIdentityProof,
                     PilotWhatsAppTestIdentityLink, PilotWhatsAppTestContactAuthorization,
                     PilotWhatsAppInvitationIdentityLink)
from .pilot_contracts import fingerprint, validate
from .pilot_contracts.validation import event_identity
from .phone_numbers import PhoneNumberError, normalize_phone
from .state_engine import authorized_roles
from .permissions import reception_clinics
from .whatsapp_evolution import (EvolutionClient, EvolutionConfig, SendReceipt, TransportError,
                                 phone_jid, valid_message_id)
from .whatsapp_identity import (decrypt_payload, encrypt_payload, event_digest, identities_from_key,
                                identity_digest, voice_challenge_digest)

REPLY = re.compile(r"(ACEITO|RECUSO) ([A-F0-9]{12})", re.ASCII | re.IGNORECASE)
MAX_WEBHOOK_BYTES = 65536
CLAIM_TIMEOUT = timedelta(seconds=90)
BACKOFF = (5, 30)
logger = logging.getLogger(__name__)


def single_operator_identity_proof_enabled():
    """Opt-in pilot mode; independent review remains the safe default."""
    return os.getenv("PILOT_WA_SINGLE_OPERATOR_IDENTITY_PROOF", "false").strip().lower() in {
        "1", "true", "yes", "on",
    }


def test_identity_link_enabled():
    """Two explicit settings are required; every other environment is closed."""
    enabled = os.getenv("PILOT_WA_TEST_IDENTITY_LINK_ENABLED", "false").strip().lower() in {
        "1", "true", "yes", "on",
    }
    environment = os.getenv("PRECONSULTA_DEPLOYMENT_ENV", "production").strip().lower()
    return enabled and environment == "homologation"


def test_identity_allowlist_patient_ids():
    """Patient records explicitly allowed for the single-operator test tool."""
    raw = os.getenv("PILOT_WA_TEST_ALLOWED_PATIENT_IDS", "")
    values = set()
    for item in raw.split(","):
        item = item.strip()
        if not item or not item.isascii() or not item.isdecimal():
            return set()
        patient_id = int(item)
        if patient_id <= 0:
            return set()
        values.add(patient_id)
    return values


def test_automation_enabled():
    """Auto-invite and invite-code identity linking are opt-in for homologation only."""
    enabled = os.getenv("PILOT_WA_TEST_AUTOMATION_ENABLED", "false").strip().lower() in {
        "1", "true", "yes", "on",
    }
    environment = os.getenv("PRECONSULTA_DEPLOYMENT_ENV", "production").strip().lower()
    return enabled and environment == "homologation"


def _is_test_identity_operator(actor):
    return bool(actor and actor.is_authenticated and actor.is_active
                and actor.is_staff and actor.is_superuser and test_identity_link_enabled())


def _is_homologation_reception_operator(actor, clinic_id, patient_id=None):
    if not (actor and actor.is_authenticated and actor.is_active and test_identity_link_enabled()
            and test_automation_enabled() and patient_id in test_identity_allowlist_patient_ids()):
        return False
    try:
        return reception_clinics(actor).filter(pk=clinic_id).exists()
    except PermissionDenied:
        return False


def _plain_consent_decision(text):
    """New P0 wording: simple exact commands, with only outer whitespace ignored."""
    if not isinstance(text, str):
        return None
    value = text.strip().casefold()
    if value == "confirmo":
        return "CONFIRMO"
    if value == "recuso":
        return "RECUSO"
    return None


def _untagged_consent_invites(instance, recipient, decision, occurred_at):
    """Find one time-valid P0/P9 destination without guessing between sessions."""
    eligible_states = {"sending", "accepted", "uncertain"}
    queryset = PilotWhatsAppInvite.objects.select_for_update().filter(
        instance=instance, active=True, state__in=eligible_states,
        session__consultation__appointment_status=Consultation.APPOINTMENT_SCHEDULED,
    ).select_related("session", "session__consultation__patient")
    candidates = []
    for invite in queryset.order_by("pk"):
        session = invite.session
        if session.state in {"created", "awaiting_acceptance"}:
            is_p0 = session.current_question in {None, "P0"}
            valid_stage = is_p0
        elif decision == "CONFIRMO" and session.state in {"in_progress", "awaiting_confirmation"}:
            valid_stage = session.current_question == "P9"
        else:
            valid_stage = False
        started = invite.started_at
        if (valid_stage and started and started.replace(microsecond=0) <= occurred_at
                and _recipient_matches(invite, recipient)):
            candidates.append(invite)
            if len(candidates) > 1:
                break
    return candidates


def _safe_jid_indicators(key):
    """Return categorical JID diagnostics; never include a JID or phone digits."""
    result = {}
    for name in ("remoteJid", "remoteJidAlt", "senderPn"):
        value = key.get(name)
        if value is None:
            result[name] = {"present": False}
            continue
        if not isinstance(value, str):
            result[name] = {"present": True, "type": type(value).__name__}
            continue
        local, separator, domain = value.rpartition("@")
        digits = re.sub(r"[^0-9]", "", local)
        length = len(digits)
        bucket = "<10" if length < 10 else "10-11" if length <= 11 else "12-13" if length <= 13 else ">13"
        domain = domain if domain in {"s.whatsapp.net", "lid", "g.us", "c.us", "hosted"} else ("other" if separator else "none")
        result[name] = {
            "present": True,
            "type": "string",
            "domain": domain,
            "shape": "numeric" if local.isdigit() else "non_numeric",
            "device_suffix": bool(re.search(r":[0-9]+$", local)),
            "length_bucket": bucket,
        }
    return result


class ChannelError(ValueError):
    pass


def normalize_recipient(number):
    try:
        return normalize_phone(number)
    except PhoneNumberError:
        raise ChannelError("invalid_recipient")


def _recipient_matches(invite, recipient):
    try:
        return normalize_recipient(invite.recipient) == recipient
    except ChannelError:
        return False


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ChannelError("invalid_event")
        result[key] = value
    return result


def _bad_constant(_value):
    raise ChannelError("invalid_event")


def _parse(raw, instance):
    try:
        payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_object, parse_constant=_bad_constant)
    except (ValueError, RecursionError):
        raise ChannelError("invalid_event") from None
    if not isinstance(payload, dict):
        raise ChannelError("invalid_event")
    if payload.get("instance") != instance or payload.get("event") != "messages.upsert":
        return None
    data = payload.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("key"), dict):
        raise ChannelError("invalid_event")
    key = data["key"]
    if key.get("fromMe") is not False:
        logger.warning("pilot_wa stage=direction outcome=ignored reason=not_inbound")
        return None
    primary_jid = key.get("remoteJid")
    if isinstance(primary_jid, str) and primary_jid.endswith(("@g.us", "@broadcast", "@newsletter")):
        logger.info("pilot_wa stage=direction outcome=ignored reason=non_private_chat")
        return None
    identities = identities_from_key(key)
    if not identities:
        logger.info("pilot_wa stage=direction outcome=ignored reason=primary_identity_missing")
        return None
    # Baileys may supply the usable PN in an alternate key field. Preserve the
    # group-chat rejection above, but do not require remoteJid to be the field
    # containing the direct-chat identity.
    recipient = next((identity.phone for identity in identities if identity.phone), None)
    canonical_pns = {identity.phone for identity in identities
                     if identity.kind == "pn" and identity.phone is not None}
    identity_conflict = len(canonical_pns) > 1
    if identity_conflict:
        recipient = None
        logger.warning("pilot_wa stage=sender_normalization outcome=unresolved reason=pn_identity_conflict")
    if recipient is None:
        logger.warning("pilot_wa stage=sender_normalization outcome=unresolved indicators=%s",
                       _safe_jid_indicators(key))
    else:
        logger.info("pilot_wa stage=sender_normalization outcome=normalized")
    message = data.get("message")
    text = message.get("conversation") if isinstance(message, dict) else None
    if text is None and isinstance(message, dict) and isinstance(message.get("extendedTextMessage"), dict):
        text = message["extendedTextMessage"].get("text")
    if not isinstance(text, str) or len(text) > 2000:
        text = None
    provider_id = key.get("id")
    timestamp = data.get("messageTimestamp")
    if not valid_message_id(provider_id) or type(timestamp) is not int:
        raise ChannelError("invalid_event")
    try:
        occurred = datetime.fromtimestamp(timestamp, tz=utc.utc)
    except (ValueError, OSError, OverflowError):
        raise ChannelError("invalid_event") from None
    return {"recipient": recipient, "identities": identities, "identity_conflict": identity_conflict,
            "text": text.strip() if text else None,
            "provider_id": provider_id, "occurred": occurred}


@transaction.atomic
def queue_invite(session_id, *, actor, expected_revision, recipient, config):
    session, operator = interview._locked(session_id, actor, expected_revision)
    if session.state != "created":
        raise ChannelError("not_invitable")
    recipient = normalize_recipient(recipient)
    existing = PilotWhatsAppInvite.objects.filter(session=session).first()
    if existing:
        if (existing.recipient, existing.instance, existing.operator_id) != (
            recipient, config.instance, operator.pk,
        ):
            raise ChannelError("invite_conflict")
        return existing.pk
    return PilotWhatsAppInvite.objects.create(
        session=session, operator=operator, instance=config.instance, recipient=recipient,
        expected_revision=expected_revision, reply_code=token_hex(6).upper(),
    ).pk


@transaction.atomic
def start_from_consultation(consultation_id, *, actor, recipient, config, send_authorized=False):
    """Start against an existing appointment. This function never creates Patient/Consultation."""
    if send_authorized is not True:
        raise PermissionDenied("Envio exige confirmação explícita.")
    case = Consultation.objects.select_for_update().select_related("patient", "doctor").filter(
        pk=consultation_id,
    ).first()
    if case is None:
        raise PermissionDenied
    if not authorized_roles(actor, case):
        raise PermissionDenied
    if (case.appointment_status == Consultation.APPOINTMENT_CANCELLED
            or case.status == Consultation.STATUS_CANCELLED):
        raise ChannelError("appointment_cancelled")
    if not case.doctor.clinics.filter(pk=case.clinic_id).exists():
        raise PermissionDenied
    recipient = normalize_recipient(recipient)
    try:
        registered_number = normalize_recipient(case.patient.phone)
    except ChannelError:
        raise ChannelError("patient_contact_missing") from None
    if recipient != registered_number:
        raise ChannelError("recipient_mismatch")
    current = case.interviews.filter(state__in=("created", "awaiting_acceptance", "in_progress",
                                                 "awaiting_confirmation", "paused")).order_by("-pk").first()
    if current is not None:
        interview._session(current.pk, actor)
        existing = getattr(current, "wa_invite", None)
        if existing and (existing.recipient, existing.instance) == (recipient, config.instance):
            return current.pk, existing.pk
        if existing is None and current.state == "created":
            progress = interview.progress(current.pk, actor=actor)
            invite_id = queue_invite(current.pk, actor=actor, expected_revision=progress.revision,
                                     recipient=recipient, config=config)
            PilotWhatsAppOperationalEvent.objects.create(consultation=case, kind="invitation_queued")
            return current.pk, invite_id
        raise ChannelError("active_interview_conflict")
    previous = case.interviews.order_by("-pk").first()
    progress = interview.create_session(case.pk, actor=actor,
                                        previous_session_id=previous.pk if previous else None)
    invite_id = queue_invite(progress.session_id, actor=actor, expected_revision=progress.revision,
                             recipient=recipient, config=config)
    PilotWhatsAppOperationalEvent.objects.create(consultation=case, kind="invitation_queued")
    return progress.session_id, invite_id


def preview_interview_cancellation(session_id, *, actor):
    """Read-only, authorization-scoped snapshot for the controlled cancel command."""
    session, _ = interview._session(session_id, actor)
    invite = PilotWhatsAppInvite.objects.filter(session_id=session.pk).first()
    outbound_counts = {}
    if invite:
        for state in PilotWhatsAppOutbound.objects.filter(invite=invite).values_list("state", flat=True):
            outbound_counts[state] = outbound_counts.get(state, 0) + 1
    return {
        "session_id": session.pk,
        "state": session.state,
        "revision": session.revision,
        "question_id": session.current_question,
        "consultation": session.consultation,
        "invite_id": invite.pk if invite else None,
        "invite_state": invite.state if invite else None,
        "invite_active": invite.active if invite else False,
        "recipient": invite.recipient if invite else None,
        "outbound_counts": outbound_counts,
        "conflicting_active_sessions": InterviewSession.objects.filter(
            consultation__patient_id=session.consultation.patient_id,
            consultation__clinic_id=session.consultation.clinic_id,
            state__in=("created", "awaiting_acceptance", "in_progress", "awaiting_confirmation", "paused"),
        ).exclude(pk=session.pk).count(),
    }


@transaction.atomic
def cancel_interview_session(session_id, *, actor, expected_revision, reason):
    """Cancel E3 and deactivate its WhatsApp invite atomically, preserving receipts.

    Lock order follows workers: invite, outbound, session. When a session has no
    invite, its row is locked first and the invite is rechecked; a racing queue
    operation causes a clean retry rather than an inverted lock acquisition.
    An invite or outbound already in ``sending`` makes cancellation fail closed;
    the caller can retry after that external request has a known or uncertain result.
    """
    invite_id = PilotWhatsAppInvite.objects.filter(session_id=session_id).values_list("pk", flat=True).first()
    invite = (PilotWhatsAppInvite.objects.select_for_update().filter(pk=invite_id).first()
              if invite_id is not None else None)
    outbounds = list(PilotWhatsAppOutbound.objects.select_for_update().filter(
        invite_id=invite_id,
    ).order_by("pk")) if invite_id is not None else []
    session, authorized_actor = interview._session(session_id, actor, lock=True)
    if invite_id is None and PilotWhatsAppInvite.objects.filter(session_id=session_id).exists():
        raise ChannelError("invite_changed_retry")

    if ((invite and invite.state == "sending")
            or any(item.state == "sending" for item in outbounds)):
        raise ChannelError("dispatch_in_progress")

    if session.state == "cancelled":
        progress = interview._progress(session)
        result_state = "already_cancelled"
    else:
        if session.state in interview.FINAL_STATES:
            raise ChannelError("session_terminal")
        if type(expected_revision) is not int or expected_revision != session.revision:
            raise interview.InterviewError("A revisão da entrevista mudou.", code="stale_revision")
        progress = interview.operate(
            session.pk, actor=authorized_actor, expected_revision=expected_revision,
            action="cancel", reason=reason,
        )
        result_state = "cancelled"

    if invite:
        invite.active = False
        if invite.state == "pending":
            invite.state, invite.failure_code = "cancelled", "session_cancelled"
        invite.save(update_fields=["active", "state", "failure_code"])
    outbounds_cancelled = 0
    for outbound in outbounds:
        if outbound.state == "pending":
            outbound.state, outbound.failure_code = "cancelled", "session_cancelled"
            outbound.save(update_fields=["state", "failure_code"])
            outbounds_cancelled += 1

    return {"status": result_state, "progress": progress,
            "invite_state": invite.state if invite else None,
            "outbounds_cancelled": outbounds_cancelled}


@transaction.atomic
def recover_uncertain_invite(consultation_id, *, actor, config, send_authorized=False):
    """Authorize one manual retry on the same invite after the patient contact is corrected."""
    if send_authorized is not True:
        raise PermissionDenied("Envio exige confirmação explícita.")
    case = Consultation.objects.select_for_update().select_related("patient", "doctor").filter(
        pk=consultation_id,
    ).first()
    if case is None or not authorized_roles(actor, case):
        raise PermissionDenied
    if (case.appointment_status == Consultation.APPOINTMENT_CANCELLED
            or case.status == Consultation.STATUS_CANCELLED):
        raise ChannelError("appointment_cancelled")
    if not case.doctor.clinics.filter(pk=case.clinic_id).exists():
        raise PermissionDenied
    invite = PilotWhatsAppInvite.objects.select_for_update().select_related("session").filter(
        session__consultation=case,
    ).first()
    if invite is None or invite.instance != config.instance:
        raise ChannelError("invite_not_found")
    if invite.state != "uncertain" or invite.recovery_used:
        raise ChannelError("recovery_not_available")
    if invite.session.state != "created":
        raise ChannelError("interview_already_progressed")
    if PilotWhatsAppIncoming.objects.filter(invite=invite, state="pending").exists():
        raise ChannelError("late_reply_pending")
    try:
        corrected_recipient = normalize_recipient(case.patient.phone)
    except ChannelError:
        raise ChannelError("patient_contact_missing") from None
    invite.recipient = corrected_recipient
    invite.state = "pending"
    invite.failure_code = ""
    invite.available_at = timezone.now()
    invite.recovery_used = True
    invite.recovery_authorized_by = actor
    invite.recovery_authorized_at = timezone.now()
    invite.save(update_fields=["recipient", "state", "failure_code", "available_at", "recovery_used",
                               "recovery_authorized_by", "recovery_authorized_at"])
    PilotWhatsAppOperationalEvent.objects.create(consultation=case, kind="invitation_queued")
    return invite.session_id, invite.pk


def _prompt_text(session, *, override=None):
    if override:
        return override
    from .pilot_contracts.roster import PROMPTS
    index = int(session.current_question[1:])
    prompt = PROMPTS[index]
    if index == 9:
        lines = ["Recapitulação das suas respostas (sem interpretação clínica):"]
        for key in sorted(session.answers, key=lambda value: int(value[1:])):
            answer = session.answers[key]
            text = answer.get("text")
            if text:
                lines.append(f"{key}: {text}")
        lines.append(
            f"{prompt} Se estiver correto, responda CONFIRMO. "
            "Para corrigir uma resposta, responda CORRIGIR P seguido do número da etapa (por exemplo, CORRIGIR P2)."
        )
        return "\n".join(lines)[:3500]
    if index == 7:
        prompt += " Nesta etapa não envie arquivos pelo WhatsApp; informe apenas sua decisão."
    return prompt


def _queue_outbound(invite, progress, *, kind="question", text=None, correlation_digest=""):
    session = InterviewSession.objects.get(pk=progress.session_id)
    if session.state not in {"in_progress", "awaiting_confirmation"} or not session.current_question:
        return None
    body = _prompt_text(session, override=text)
    key = f"wa:{invite.pk}:{session.revision}:{session.current_question}:{kind}"
    message, created = PilotWhatsAppOutbound.objects.get_or_create(
        idempotency_key=key,
        defaults={"invite": invite, "revision": session.revision, "question_id": session.current_question,
                  "kind": kind, "text": body, "correlation_digest": correlation_digest},
    )
    if created:
        PilotWhatsAppOperationalEvent.objects.create(
            consultation_id=session.consultation_id, kind="outbound_queued",
        )
        logger.info("pilot_wa stage=outbound outcome=queued kind=%s correlation=%s",
                    kind, correlation_digest[:16])
    return message.pk


@transaction.atomic
def receive_webhook(raw, config):
    parsed = _parse(raw, config.instance)
    if parsed is None:
        logger.info("pilot_wa stage=webhook_parser outcome=ignored")
        return "ignored"
    recipient, text, provider_id, occurred = (parsed["recipient"], parsed["text"], parsed["provider_id"],
                                               parsed["occurred"])
    correlation = event_digest(config.instance, provider_id)
    logger.info("pilot_wa stage=webhook_event outcome=parsed correlation=%s", correlation[:16])
    if parsed["identity_conflict"]:
        return _quarantine_unresolved(parsed, config)
    bindings = []
    if recipient is None:
        accepted_provenances = ["provider_pair", "independent_voice_call"]
        if test_identity_link_enabled():
            accepted_provenances.append("pilot_test_manual")
        if test_automation_enabled():
            accepted_provenances.append("homologation_invite_code")
        for identity in parsed["identities"]:
            bindings.extend(PilotWhatsAppIdentityBinding.objects.select_related("patient", "clinic").filter(
                instance=config.instance,
                identity_digest=identity_digest(config.instance, identity),
                provenance__in=accepted_provenances,
            ))
        bindings = list({item.pk: item for item in bindings}.values())
        patients = {item.patient_id for item in bindings}
        if len(patients) == 1 and bindings:
            patient = bindings[0].patient
            try:
                recipient = normalize_phone(patient.phone)
            except PhoneNumberError:
                recipient = None
        if recipient is None:
            return _quarantine_unresolved(parsed, config)
    else:
        for identity in parsed["identities"]:
            bindings.extend(PilotWhatsAppIdentityBinding.objects.select_related("patient", "clinic").filter(
                instance=config.instance,
                identity_digest=identity_digest(config.instance, identity),
            ))
        # A provider ID already bound to another patient is a conflict even if a
        # second JID field happens to look like a canonical phone.
        for item in bindings:
            try:
                mapped_phone = normalize_phone(item.patient.phone)
            except PhoneNumberError:
                return _quarantine_unresolved(parsed, config)
            if mapped_phone != recipient:
                return _quarantine_unresolved(parsed, config)
    if text is None:
        return "ignored"
    tagged = REPLY.fullmatch(text)
    plain_decision = _plain_consent_decision(text)
    if tagged:
        decision, code = (part.upper() for part in tagged.groups())
        invites = PilotWhatsAppInvite.objects.select_for_update().filter(
            Q(state__in=("sending", "accepted", "uncertain"))
            | Q(state="pending", recovery_used=True),
            instance=config.instance, reply_code=code,
        ).select_related("session")
    elif plain_decision:
        # CONFIRMO/RECUSO can identify P0; CONFIRMO can also identify P9.
        # The state/question and a unique exact recipient match disambiguate them.
        decision, code = plain_decision, None
        invites = _untagged_consent_invites(config.instance, recipient, decision, occurred)
    else:
        decision, code = None, None
        invites = PilotWhatsAppInvite.objects.select_for_update().filter(
            instance=config.instance, active=True, state="accepted",
            session__state__in=("in_progress", "awaiting_confirmation", "paused"),
        ).select_related("session").order_by("pk")
        candidates = [item for item in invites if _recipient_matches(item, recipient)][:2]
        if not candidates:
            # Retain a late message only when its historical session is unambiguous;
            # apply_reply records it without reopening a terminal interview.
            invites = PilotWhatsAppInvite.objects.select_for_update().filter(
                instance=config.instance, active=False, state="accepted",
                session__state__in=("completed", "declined", "cancelled"),
            ).select_related("session").order_by("-started_at", "-pk")
            candidates = [item for item in invites if _recipient_matches(item, recipient)][:2]
        invites = candidates
    invites = list(invites)
    if bindings:
        binding_scopes = {(item.patient_id, item.clinic_id) for item in bindings}
        invites = [item for item in invites
                   if (item.session.consultation.patient_id,
                       item.session.consultation.clinic_id) in binding_scopes]
    candidates = [item for item in invites if _recipient_matches(item, recipient)]
    logger.info("pilot_wa stage=invite_match candidates=%s identity_bindings=%s recipient_matches=%s",
                len(invites), len(bindings), len(candidates))
    invite = candidates[0] if len(candidates) == 1 else None
    if invite and invite.active and not ai_session_gate.recipient_route_is_unique(invite):
        logger.warning("pilot_wa stage=invite_match outcome=rejected reason=ambiguous_active_recipient")
        return "ignored"
    if invite is None:
        logger.warning("pilot_wa stage=invite_match outcome=rejected tagged_reply=%s plain_consent=%s",
                       bool(tagged), bool(plain_decision))
    else:
        logger.info("pilot_wa stage=invite_match outcome=matched")
    first_started = (invite.delivery_attempts.order_by("started_at").values_list("started_at", flat=True).first()
                     if invite else None)
    first_started = first_started or (invite.started_at if invite else None)
    if invite is None:
        if invite is None and parsed["recipient"] is None:
            return _quarantine_unresolved(parsed, config)
        logger.warning("pilot_wa stage=inbox outcome=ignored reason=invite_not_unique")
        return "ignored"
    if first_started is None:
        logger.warning("pilot_wa stage=inbox outcome=ignored reason=invite_not_started")
        return "ignored"
    if occurred < first_started.replace(microsecond=0):
        logger.warning("pilot_wa stage=inbox outcome=ignored reason=before_invite")
        return "ignored"
    # Baileys v7 sends alternate PN/LID values on message keys. Persist a LID
    # binding only when the provider supplied a canonical PN that exactly
    # matches this invited patient's phone in this instance and clinic.
    clinic_id = invite.session.consultation.clinic_id
    patient_id = invite.session.consultation.patient_id
    identity_verified = (
        any(item.kind == "pn" and item.phone == recipient for item in parsed["identities"])
        or any(item.patient_id == patient_id and item.clinic_id == clinic_id
               and item.provenance in {"provider_pair", "independent_voice_call"}
               for item in bindings)
        or (test_identity_link_enabled() and any(
            item.patient_id == patient_id and item.clinic_id == clinic_id
            and item.provenance == "pilot_test_manual"
            and item.test_link_audits.filter(fictitious_record_confirmed=True).exists()
            for item in bindings
        ))
    )
    for identity in parsed["identities"]:
        if identity.kind != "lid":
            continue
        provider_pair = any(item.kind == "pn" and item.phone == recipient
                            for item in parsed["identities"])
        if not provider_pair:
            continue
        binding, created_binding = PilotWhatsAppIdentityBinding.objects.get_or_create(
            instance=config.instance, clinic_id=clinic_id,
            identity_digest=identity_digest(config.instance, identity),
            defaults={"patient_id": patient_id, "identity_kind": "lid", "provenance": "provider_pair"},
        )
        if not created_binding and binding.patient_id != patient_id:
            return _quarantine_unresolved(parsed, config)
    stable = {"provider_message_id": provider_id, "text": text, "occurred_at": occurred.isoformat()}
    event_version = fingerprint(stable)
    event = validate({
        "contract_version": "channel.v1", "operation": "message_received",
        "request_id": f"wa-{event_version}", "session_id": invite.session_id, "expected_revision": None,
        "data": {
            "origin": "whatsapp_evolution", "instance_id": invite.instance,
            "participant_ref": f"pilot-{invite.pk}", "provider_message_id": provider_id,
            "event_version": event_version, "occurred_at": occurred.isoformat(),
            "received_at": timezone.now().isoformat(), "direction": "inbound",
            "content": {"kind": "text", "text": text},
        },
    })
    identity = event_identity(event)
    known, created = PilotWhatsAppIncoming.objects.get_or_create(
        identity=identity, defaults={"invite": invite, "event_version": event_version,
                                    "correlation_digest": correlation,
                                    "normalized": event, "occurred_at": occurred,
                                    "external_ai_identity_verified": identity_verified},
    )
    if not created and known.event_version != event_version:
        logger.warning("pilot_wa stage=inbox outcome=rejected reason=event_conflict correlation=%s",
                       correlation[:16])
        return "conflict"
    if not created and not known.correlation_digest:
        known.correlation_digest = correlation
        known.save(update_fields=["correlation_digest"])
    if created:
        PilotWhatsAppOperationalEvent.objects.create(
            consultation_id=invite.session.consultation_id, kind="inbound_received",
        )
        logger.info("pilot_wa stage=inbox outcome=recorded correlation=%s", correlation[:16])
        return "recorded"
    logger.info("pilot_wa stage=inbox outcome=duplicate correlation=%s", correlation[:16])
    return "duplicate"


@transaction.atomic
def _quarantine_unresolved(parsed, config):
    """Store only a minimal payload, encrypted and expiring after 24 hours."""
    if not valid_message_id(parsed["provider_id"]):
        return "ignored"
    key_fields = {identity.field: identity.value for identity in parsed["identities"]}
    payload = {
        "version": 1,
        "key": key_fields,
        "provider_id": parsed["provider_id"],
        "occurred_at": parsed["occurred"].isoformat(),
        "text": parsed["text"],
    }
    now = timezone.now()
    event, created = PilotWhatsAppQuarantinedEvent.objects.get_or_create(
        event_digest=event_digest(config.instance, parsed["provider_id"]),
        defaults={"instance": config.instance, "encrypted_payload": encrypt_payload(payload),
                  "received_at": now, "expires_at": now + timedelta(hours=24)},
    )
    if created:
        logger.warning("pilot_wa stage=identity_quarantine outcome=stored reason=sender_unresolved correlation=%s",
                       event.event_digest[:16])
    else:
        logger.info("pilot_wa stage=identity_quarantine outcome=duplicate state=%s correlation=%s",
                    event.state, event.event_digest[:16])
    if event.state == "pending" and test_automation_enabled():
        try:
            result = _auto_link_homologation_acceptance(event, config)
        except IntegrityError:
            logger.info("pilot_wa stage=homologation_identity outcome=deferred "
                        "reason=concurrent_identity_conflict correlation=%s", event.event_digest[:16])
            result = None
        except (ChannelError, PermissionDenied, ValidationError) as error:
            # Expected eligibility/race failures must not discard the already
            # authenticated encrypted event from quarantine.
            logger.info("pilot_wa stage=homologation_identity outcome=deferred reason=%s correlation=%s",
                        str(error)[:48], event.event_digest[:16])
            result = None
        if result in {"recorded", "duplicate"}:
            return result
    return "quarantined" if created else "duplicate"


@transaction.atomic
def verify_and_reprocess_quarantined_event(event_id, *, actor, patient_id, clinic_id,
                                           identity_proof=None, test_identity_link=None,
                                           invitation_identity_links=()):
    """Reprocess with exact PN, provider mapping, or a completed voice proof.

    A caller-supplied confirmation flag is not identity evidence. An independent
    proof must include a valid one-time challenge and independently reviewable
    call record before it can authorize a new identity binding.
    """
    event = PilotWhatsAppQuarantinedEvent.objects.select_for_update().filter(
        pk=event_id, state="pending", expires_at__gt=timezone.now(),
    ).first()
    if event is None:
        raise ChannelError("quarantine_not_reprocessable")
    payload = decrypt_payload(event.encrypted_payload)
    text = payload.get("text")
    match = REPLY.fullmatch(text or "")
    plain_decision = _plain_consent_decision(text)
    test_plain = bool(
        match is None and plain_decision in {"CONFIRMO", "RECUSO"}
        and test_identity_link is not None and test_identity_link.event_id == event.pk
        and test_identity_link.justification == "homologation_one_click_allowlisted_test"
        and _is_homologation_reception_operator(actor, clinic_id, patient_id)
    )
    if not match and not test_plain:
        raise ChannelError("verified_reply_not_supported")
    occurred_at = datetime.fromisoformat(payload["occurred_at"])
    identities = identities_from_key(payload.get("key", {}))
    if not identities:
        raise ChannelError("quarantine_identity_missing")
    patient = Patient.objects.filter(pk=patient_id).first()
    if patient is None:
        raise ChannelError("verified_identity_invite_mismatch")
    try:
        recipient = normalize_phone(patient.phone)
    except PhoneNumberError:
        raise ChannelError("patient_contact_missing") from None
    canonical_pns = {identity.phone for identity in identities
                     if identity.kind == "pn" and identity.phone is not None}
    if len(canonical_pns) > 1:
        raise ChannelError("identity_provider_conflict")
    exact_pn = any(identity.kind == "pn" and identity.phone == recipient for identity in identities)
    digests = [identity_digest(event.instance, identity) for identity in identities]
    bindings = list(PilotWhatsAppIdentityBinding.objects.filter(
        instance=event.instance, clinic_id=clinic_id, identity_digest__in=digests,
    ))
    if any(item.patient_id != patient_id for item in bindings):
        raise ChannelError("identity_already_bound")
    trusted_provenances = {"provider_pair", "independent_voice_call"}
    if test_identity_link_enabled():
        trusted_provenances.add("pilot_test_manual")
    provider_bound = {item.identity_digest for item in bindings if item.provenance in trusted_provenances}
    auto_links = list(invitation_identity_links or ())
    auto_link_bound = bool(
        test_automation_enabled() and auto_links
        and all(link.event_id == event.pk and link.instance == event.instance
                and link.patient_id == patient_id and link.clinic_id == clinic_id
                and link.identity_digest in digests
                and link.binding_id and link.binding.provenance == "homologation_invite_code"
                and link.binding.patient_id == patient_id
                and link.authorization.participant_authorized
                and link.authorization.instance == event.instance
                and link.authorization.consultation_id == link.invite.session.consultation_id
                and match is not None and link.invite.reply_code == match.group(2).upper()
                for link in auto_links)
        and {link.identity_digest for link in auto_links} == {
            digest for digest in digests
            if not any(binding.identity_digest == digest and binding.provenance in trusted_provenances
                       for binding in bindings)
        }
    )
    proof_bound = bool(
        identity_proof
        and identity_proof.event_id == event.pk
        and identity_proof.state == "verified"
        and identity_proof.instance == event.instance
        and identity_proof.patient_id == patient_id
        and identity_proof.clinic_id == clinic_id
        and identity_proof.identity_digest in digests
        and identity_proof.verified_at is not None
        and identity_proof.call_reference
        and identity_proof.evidence_sha256
    )
    test_link_bound = bool(
        test_identity_link
        and (_is_test_identity_operator(actor)
             or _is_homologation_reception_operator(actor, clinic_id, patient_id))
        and test_identity_link.event_id == event.pk
        and test_identity_link.operator_id == actor.pk
        and test_identity_link.patient_id == patient_id
        and test_identity_link.clinic_id == clinic_id
        and test_identity_link.instance == event.instance
        and test_identity_link.fictitious_record_confirmed
        and test_identity_link.identity_digest in digests
        and test_identity_link.binding.provenance in {
            "provider_pair", "independent_voice_call", "pilot_test_manual", "homologation_invite_code",
        }
        and test_identity_link.binding.patient_id == patient_id
        and test_identity_link.justification
    )
    has_provider_identity = (exact_pn or any(digest in provider_bound for digest in digests)
                             or proof_bound or test_link_bound or auto_link_bound)
    if not has_provider_identity:
        raise ChannelError("independent_identity_proof_required")
    provider_pair = exact_pn and any(identity.kind == "lid" for identity in identities)
    if (not exact_pn and not test_link_bound and not auto_link_bound and any(identity.kind == "lid"
                             and identity_digest(event.instance, identity) not in provider_bound
                             for identity in identities)):
        raise ChannelError("independent_identity_proof_required")
    if match:
        candidates = list(PilotWhatsAppInvite.objects.select_for_update().select_related(
            "session__consultation__patient", "operator",
        ).filter(
            instance=event.instance, reply_code=match.group(2).upper(),
            session__consultation__patient_id=patient_id,
            session__consultation__clinic_id=clinic_id,
            state__in=("sending", "accepted", "uncertain"),
            active=True, session__consultation__appointment_status=Consultation.APPOINTMENT_SCHEDULED,
            session__consultation__status__in=(Consultation.STATUS_NOT_STARTED,
                                                Consultation.STATUS_IN_PROGRESS,
                                                Consultation.STATUS_READY),
        )[:2])
    else:
        # The code-free consent path is available only for the explicitly
        # audited, allowlisted homologation action and must resolve to one P0.
        candidates = [item for item in _untagged_consent_invites(
            event.instance, recipient, plain_decision, occurred_at,
        ) if item.session.consultation.patient_id == patient_id
            and item.session.consultation.clinic_id == clinic_id][:2]
    if len(candidates) != 1:
        raise ChannelError("verified_identity_invite_mismatch")
    invite = candidates[0]
    consultation = invite.session.consultation
    if not (test_link_bound and _is_test_identity_operator(actor)) and (
            not authorized_roles(actor, consultation)):
        raise PermissionDenied
    try:
        consultation_recipient = normalize_phone(consultation.patient.phone)
    except PhoneNumberError:
        raise ChannelError("patient_contact_missing") from None
    if consultation_recipient != recipient:
        raise ChannelError("verified_identity_invite_mismatch")
    if not _recipient_matches(invite, recipient):
        raise ChannelError("verified_identity_invite_mismatch")
    if auto_link_bound:
        authorization = PilotWhatsAppTestContactAuthorization.objects.filter(
            consultation=consultation, patient_id=patient_id, clinic_id=clinic_id,
            instance=event.instance, participant_authorized=True,
        ).first()
        if authorization is None or any(link.authorization_id != authorization.pk for link in auto_links):
            raise ChannelError("test_contact_authorization_missing")
    binding = next((item for item in bindings if item.provenance in trusted_provenances), None)
    if auto_link_bound:
        binding = auto_links[0].binding
    if proof_bound:
        binding = next((item for item in bindings
                        if item.identity_digest == identity_proof.identity_digest), binding)
    if exact_pn:
        for identity in identities:
            if identity.kind != "pn" or identity.phone != recipient:
                continue
            digest = identity_digest(event.instance, identity)
            binding, created = PilotWhatsAppIdentityBinding.objects.get_or_create(
                instance=event.instance, clinic_id=clinic_id, identity_digest=digest,
                defaults={"patient_id": patient_id, "identity_kind": "pn", "provenance": "provider_pair"},
            )
            if not created and binding.patient_id != patient_id:
                raise ChannelError("identity_already_bound")
    if provider_pair:
        for identity in identities:
            if identity.kind != "lid":
                continue
            digest = identity_digest(event.instance, identity)
            binding, created = PilotWhatsAppIdentityBinding.objects.get_or_create(
                instance=event.instance, clinic_id=clinic_id, identity_digest=digest,
                defaults={"patient_id": patient_id, "identity_kind": "lid", "provenance": "provider_pair"},
            )
            if not created and binding.patient_id != patient_id:
                raise ChannelError("identity_already_bound")
    replay = {
        "event": "messages.upsert", "instance": event.instance,
        "data": {"key": {**payload["key"], "id": payload["provider_id"], "fromMe": False},
                 "message": {"conversation": text},
                 "messageTimestamp": int(datetime.fromisoformat(payload["occurred_at"]).timestamp())},
    }
    result = receive_webhook(json.dumps(replay, separators=(",", ":")).encode(),
                             EvolutionConfig(event.instance, "0" * 64, "0" * 64))
    if result not in {"recorded", "duplicate"}:
        raise ChannelError("quarantine_reprocess_failed")
    event.state, event.verified_binding = "reprocessed", binding
    event.processed_by, event.processed_at = actor, timezone.now()
    event.save(update_fields=["state", "verified_binding", "processed_by", "processed_at"])
    if proof_bound:
        identity_proof.state = "reprocessed"
        identity_proof.reprocessed_at = timezone.now()
        identity_proof.save(update_fields=["state", "reprocessed_at"])
    logger.info("pilot_wa stage=identity_quarantine outcome=reprocessed provenance=provider_verified correlation=%s",
                event.event_digest[:16])
    return result


@transaction.atomic
def _auto_link_homologation_acceptance(event, config):
    """Use a unique, authorized invitation reply as test-channel possession evidence.

    This is deliberately limited to the explicitly enabled homologation mode. It
    proves access to the invited conversation for this test, not legal ownership
    of the phone number. No PN digits are edited or guessed.
    """
    if (not test_automation_enabled() or config is None or event.instance != config.instance
            or event.state != "pending" or event.expires_at <= timezone.now()):
        return None
    payload = decrypt_payload(event.encrypted_payload)
    match = REPLY.fullmatch(payload.get("text") or "")
    if not match or match.group(1).upper() != "ACEITO":
        return None
    identities = identities_from_key(payload.get("key", {}))
    pn_digests = {identity_digest(event.instance, identity)
                  for identity in identities if identity.kind == "pn"}
    if len(pn_digests) != 1 or not identities:
        return None
    try:
        occurred_at = datetime.fromisoformat(payload["occurred_at"])
    except (KeyError, TypeError, ValueError):
        return None
    invite_candidates = list(PilotWhatsAppInvite.objects.select_for_update().select_related(
        "session__consultation__patient", "session__consultation__doctor",
    ).filter(
        instance=event.instance, reply_code=match.group(2).upper(), active=True,
        state__in=("sending", "accepted", "uncertain"),
        session__consultation__appointment_status=Consultation.APPOINTMENT_SCHEDULED,
    )[:2])
    if len(invite_candidates) != 1:
        return None
    invite = invite_candidates[0]
    consultation = invite.session.consultation
    if (consultation.status == Consultation.STATUS_CANCELLED
            or not consultation.doctor.clinics.filter(pk=consultation.clinic_id).exists()
            or invite.started_at is None or occurred_at < invite.started_at.replace(microsecond=0)):
        return None
    authorization = PilotWhatsAppTestContactAuthorization.objects.select_for_update().filter(
        consultation=consultation, patient_id=consultation.patient_id,
        clinic_id=consultation.clinic_id, instance=event.instance,
        participant_authorized=True,
    ).first()
    if authorization is None or not authorized_roles(authorization.authorized_by, consultation):
        return None
    try:
        recipient = normalize_phone(consultation.patient.phone)
    except PhoneNumberError:
        return None
    if not _recipient_matches(invite, recipient):
        return None
    eligible_for_destination = list(PilotWhatsAppInvite.objects.select_for_update().filter(
        instance=event.instance, recipient=recipient, active=True,
        state__in=("sending", "accepted", "uncertain"),
        session__consultation__appointment_status=Consultation.APPOINTMENT_SCHEDULED,
        started_at__isnull=False,
    ).values_list("pk", "started_at")[:2])
    # Provider message timestamps have second precision; match the same
    # boundary rule used by normal webhook processing.
    eligible_for_destination = [pk for pk, started_at in eligible_for_destination
                                if started_at.replace(microsecond=0) <= occurred_at]
    if eligible_for_destination != [invite.pk]:
        return None
    digests = {identity_digest(event.instance, identity): identity for identity in identities}
    existing = PilotWhatsAppIdentityBinding.objects.filter(
        instance=event.instance, identity_digest__in=digests,
    )
    if existing.exists():
        return None

    links = []
    for digest, identity in digests.items():
        binding = PilotWhatsAppIdentityBinding.objects.create(
            instance=event.instance, clinic_id=consultation.clinic_id,
            patient_id=consultation.patient_id, identity_kind=identity.kind,
            identity_digest=digest, provenance="homologation_invite_code",
            verified_by=authorization.authorized_by,
        )
        links.append(PilotWhatsAppInvitationIdentityLink.objects.create(
            event=event, invite=invite, authorization=authorization, binding=binding,
            instance=event.instance, clinic_id=consultation.clinic_id,
            patient_id=consultation.patient_id, identity_digest=digest,
            identity_kind=identity.kind,
        ))
    try:
        result = verify_and_reprocess_quarantined_event(
            event.pk, actor=authorization.authorized_by, patient_id=consultation.patient_id,
            clinic_id=consultation.clinic_id, invitation_identity_links=links,
        )
    except (ChannelError, PermissionDenied, ValidationError):
        raise
    logger.info("pilot_wa stage=identity_quarantine outcome=reprocessed "
                "provenance=homologation_invite_code correlation=%s", event.event_digest[:16])
    return result


@transaction.atomic
def start_voice_identity_verification(event_id, *, actor, patient_id, clinic_id):
    """Create a short-lived spoken challenge for a pending quarantined ACEITO.

    The challenge is read to the person during a call to the already registered
    canonical phone. Completion also requires a reference and SHA-256 checksum
    of the independently reviewable call record; a boolean/attestation alone
    cannot authorize the binding.
    """
    event = PilotWhatsAppQuarantinedEvent.objects.select_for_update().filter(
        pk=event_id, state="pending", expires_at__gt=timezone.now(),
    ).first()
    if event is None:
        raise ChannelError("quarantine_not_reprocessable")
    payload = decrypt_payload(event.encrypted_payload)
    match = REPLY.fullmatch(payload.get("text") or "")
    if not match or match.group(1).upper() != "ACEITO":
        raise ChannelError("verified_acceptance_required")
    identities = identities_from_key(payload.get("key", {}))
    pns = {identity_digest(event.instance, identity): identity
           for identity in identities if identity.kind == "pn"}
    if len(pns) != 1:
        raise ChannelError("identity_provider_conflict")
    digest, identity = next(iter(pns.items()))
    if identity.phone is not None:
        # Exact E.164 PN does not need a manual verification workflow.
        raise ChannelError("exact_provider_identity_available")
    invite = PilotWhatsAppInvite.objects.select_for_update().select_related(
        "session__consultation__patient",
    ).filter(
        instance=event.instance, reply_code=match.group(2).upper(),
        session__consultation__patient_id=patient_id,
        session__consultation__clinic_id=clinic_id,
        state__in=("sending", "accepted", "uncertain"),
    ).first()
    try:
        recipient = normalize_phone(invite.session.consultation.patient.phone) if invite else None
    except PhoneNumberError:
        recipient = None
    if invite is None or not _recipient_matches(invite, recipient):
        raise ChannelError("verified_identity_invite_mismatch")
    consultation = invite.session.consultation
    if "reception" not in authorized_roles(actor, consultation):
        raise PermissionDenied
    existing = PilotWhatsAppIdentityBinding.objects.filter(
        instance=event.instance, clinic_id=clinic_id, identity_digest=digest,
    ).first()
    if existing and existing.patient_id != patient_id:
        raise ChannelError("identity_already_bound")
    PilotWhatsAppIdentityProof.objects.filter(
        event=event, state__in=("pending", "awaiting_review"), expires_at__lte=timezone.now(),
    ).update(state="expired")
    if PilotWhatsAppIdentityProof.objects.filter(
            event=event, state__in=("pending", "awaiting_review")).exists():
        raise ChannelError("identity_proof_already_pending")
    code = f"{randbelow(100_000_000):08d}"
    proof = PilotWhatsAppIdentityProof.objects.create(
        event=event, instance=event.instance, clinic_id=clinic_id, patient_id=patient_id,
        identity_digest=digest, challenge_digest="", requested_by=actor,
        expires_at=timezone.now() + timedelta(minutes=10),
    )
    proof.challenge_digest = voice_challenge_digest(proof.pk, code)
    proof.save(update_fields=["challenge_digest"])
    logger.info("pilot_wa stage=identity_proof outcome=challenge_created correlation=%s", event.event_digest[:16])
    return proof.pk, code


@transaction.atomic
def complete_voice_identity_verification(proof_id, *, actor, challenge, call_reference,
                                         evidence_sha256):
    """Record the voice challenge and call artifact for an independent review."""
    proof = PilotWhatsAppIdentityProof.objects.select_for_update().select_related(
        "event", "patient", "clinic",
    ).filter(pk=proof_id, state="pending", expires_at__gt=timezone.now()).first()
    if proof is None:
        raise ChannelError("identity_proof_expired")
    if "reception" not in authorized_roles(actor, _consultation_for_proof(proof)):
        raise PermissionDenied
    if actor.pk != proof.requested_by_id:
        raise ChannelError("identity_verifier_mismatch")
    if not isinstance(challenge, str) or not re.fullmatch(r"[0-9]{8}", challenge):
        raise ChannelError("identity_challenge_invalid")
    if not hmac.compare_digest(proof.challenge_digest, voice_challenge_digest(proof.pk, challenge)):
        raise ChannelError("identity_challenge_invalid")
    if (not isinstance(call_reference, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{5,119}", call_reference)
            or not isinstance(evidence_sha256, str)
            or not re.fullmatch(r"[a-f0-9]{64}", evidence_sha256)):
        raise ChannelError("independent_call_evidence_required")
    proof.call_reference = call_reference
    proof.evidence_sha256 = evidence_sha256
    proof.verified_by = actor
    proof.verified_at = timezone.now()
    proof.state = "awaiting_review"
    proof.save(update_fields=["call_reference", "evidence_sha256", "verified_by",
                              "verified_at", "state"])
    logger.info("pilot_wa stage=identity_proof outcome=awaiting_independent_review correlation=%s",
                proof.event.event_digest[:16])
    return "awaiting_review"


@transaction.atomic
def review_voice_identity_verification(proof_id, *, actor, evidence_sha256):
    """Review the evidence; self-review is opt-in for the isolated pilot only."""
    proof = PilotWhatsAppIdentityProof.objects.select_for_update().select_related(
        "event", "patient", "clinic",
    ).filter(pk=proof_id, state="awaiting_review", expires_at__gt=timezone.now()).first()
    if proof is None or proof.event.state != "pending" or proof.event.expires_at <= timezone.now():
        raise ChannelError("identity_proof_expired")
    single_operator = single_operator_identity_proof_enabled()
    if actor.pk in {proof.verified_by_id, proof.requested_by_id} and not (
            single_operator and actor.pk == proof.verified_by_id == proof.requested_by_id):
        raise ChannelError("independent_reviewer_required")
    if "reception" not in authorized_roles(actor, _consultation_for_proof(proof)):
        raise PermissionDenied
    if not isinstance(evidence_sha256, str) or not hmac.compare_digest(
            proof.evidence_sha256, evidence_sha256):
        raise ChannelError("independent_call_evidence_mismatch")
    identity = _identity_for_proof(proof)
    binding, created = PilotWhatsAppIdentityBinding.objects.get_or_create(
        instance=proof.instance, clinic=proof.clinic, identity_digest=proof.identity_digest,
        defaults={"patient": proof.patient, "identity_kind": identity.kind,
                  "provenance": "independent_voice_call", "verified_by": actor},
    )
    if not created and (binding.patient_id != proof.patient_id
                        or binding.provenance not in {"provider_pair", "independent_voice_call"}):
        raise ChannelError("identity_already_bound")
    proof.reviewed_by = actor
    proof.reviewed_at = timezone.now()
    proof.state = "verified"
    proof.save(update_fields=["reviewed_by", "reviewed_at", "state"])
    result = verify_and_reprocess_quarantined_event(
        proof.event_id, actor=actor, patient_id=proof.patient_id,
        clinic_id=proof.clinic_id, identity_proof=proof,
    )
    if result not in {"recorded", "duplicate"}:
        raise ChannelError("quarantine_reprocess_failed")
    proof.refresh_from_db()
    logger.info("pilot_wa stage=identity_proof outcome=reprocessed correlation=%s",
                proof.event.event_digest[:16])
    return result


@transaction.atomic
def link_test_identity_and_reprocess(event_id, *, actor, patient_id, clinic_id,
                                     confirm_fictitious_record, justification, config):
    """Explicitly associate one unresolved PN in isolated homologation only.

    This is an operational test override, not identity proof or a patient-facing
    consent mechanism. The operator must explicitly attest that the selected
    patient record is fictitious and controlled for the pilot.
    """
    if not _is_test_identity_operator(actor):
        raise PermissionDenied
    if confirm_fictitious_record is not True:
        raise ChannelError("fictitious_record_confirmation_required")
    if (not isinstance(justification, str) or len(justification.strip()) < 12
            or len(justification.strip()) > 500):
        raise ChannelError("test_link_justification_required")
    event = PilotWhatsAppQuarantinedEvent.objects.select_for_update().filter(
        pk=event_id, state="pending", expires_at__gt=timezone.now(),
    ).first()
    if event is None or config is None or event.instance != config.instance:
        raise ChannelError("quarantine_not_reprocessable")
    payload = decrypt_payload(event.encrypted_payload)
    match = REPLY.fullmatch(payload.get("text") or "")
    if not match or match.group(1).upper() != "ACEITO":
        raise ChannelError("verified_acceptance_required")
    identities = identities_from_key(payload.get("key", {}))
    pns = {identity_digest(event.instance, identity): identity
           for identity in identities if identity.kind == "pn"}
    if len(pns) != 1:
        raise ChannelError("test_link_requires_one_unambiguous_pn")
    digest, identity = next(iter(pns.items()))
    if PilotWhatsAppTestIdentityLink.objects.filter(event=event).exists():
        raise ChannelError("test_link_already_recorded")
    patient = Patient.objects.filter(pk=patient_id).first()
    if patient is None:
        raise ChannelError("test_patient_unavailable")
    invites = list(PilotWhatsAppInvite.objects.select_for_update().select_related(
        "session__consultation__patient",
    ).filter(
        instance=event.instance, reply_code=match.group(2).upper(),
        session__consultation__patient_id=patient_id,
        session__consultation__clinic_id=clinic_id,
        state__in=("sending", "accepted", "uncertain"),
    )[:2])
    if len(invites) != 1:
        raise ChannelError("test_patient_does_not_match_unique_invite")
    invite = invites[0]
    consultation = invite.session.consultation
    try:
        recipient = normalize_phone(patient.phone)
        consultation_recipient = normalize_phone(consultation.patient.phone)
    except PhoneNumberError:
        raise ChannelError("test_patient_contact_unavailable") from None
    if recipient != consultation_recipient or not _recipient_matches(invite, recipient):
        raise ChannelError("test_patient_does_not_match_unique_invite")
    existing = PilotWhatsAppIdentityBinding.objects.filter(
        instance=event.instance, identity_digest=digest,
    )
    if existing.exists():
        raise ChannelError("test_identity_already_bound")
    binding, created = PilotWhatsAppIdentityBinding.objects.get_or_create(
        instance=event.instance, clinic_id=clinic_id, identity_digest=digest,
        defaults={"patient": patient, "identity_kind": identity.kind,
                  "provenance": "pilot_test_manual", "verified_by": actor},
    )
    if not created:
        raise ChannelError("test_identity_already_bound")
    audit = PilotWhatsAppTestIdentityLink.objects.create(
        event=event, binding=binding, instance=event.instance,
        clinic_id=clinic_id, patient=patient, identity_digest=digest,
        operator=actor, justification=justification.strip(),
        fictitious_record_confirmed=True,
    )
    result = verify_and_reprocess_quarantined_event(
        event.pk, actor=actor, patient_id=patient.pk, clinic_id=clinic_id,
        test_identity_link=audit,
    )
    logger.warning("pilot_wa stage=test_identity_link outcome=reprocessed correlation=%s",
                   event.event_digest[:16])
    return result


def _homologation_acceptance_context(event, *, actor, config, for_update=False):
    """Resolve one pending consent event to a single allowlisted P0 invitation."""
    if (not test_identity_link_enabled() or not test_automation_enabled() or config is None
            or event.instance != config.instance or event.state != "pending"
            or event.expires_at <= timezone.now()):
        raise ChannelError("quarantine_not_reprocessable")
    payload = decrypt_payload(event.encrypted_payload)
    text = payload.get("text")
    tagged = REPLY.fullmatch(text or "")
    plain = _plain_consent_decision(text)
    if tagged:
        decision, code = (part.upper() for part in tagged.groups())
        if decision not in {"ACEITO", "RECUSO"}:
            raise ChannelError("verified_acceptance_required")
        invite_query = PilotWhatsAppInvite.objects
        if for_update:
            invite_query = invite_query.select_for_update()
        invites = list(invite_query.select_related(
            "session__consultation__patient", "session__consultation__doctor", "session__consultation__clinic",
        ).filter(instance=event.instance, reply_code=code,
                 active=True, state__in=("sending", "accepted", "uncertain"))[:2])
    elif plain in {"CONFIRMO", "RECUSO"}:
        decision, code = plain, None
        occurred = datetime.fromisoformat(payload["occurred_at"])
        allowlisted = test_identity_allowlist_patient_ids()
        invite_query = PilotWhatsAppInvite.objects
        if for_update:
            invite_query = invite_query.select_for_update()
        invites = list(invite_query.select_related(
            "session__consultation__patient", "session__consultation__doctor", "session__consultation__clinic",
        ).filter(
            instance=event.instance, active=True, state__in=("sending", "accepted", "uncertain"),
            session__state__in=("created", "awaiting_acceptance"),
            session__consultation__patient_id__in=allowlisted,
            session__consultation__appointment_status=Consultation.APPOINTMENT_SCHEDULED,
        ).order_by("pk")[:2])
        invites = [item for item in invites
                   if item.session.current_question in {None, "P0"}
                   and PilotWhatsAppTestContactAuthorization.objects.filter(
                       consultation=item.session.consultation,
                       patient_id=item.session.consultation.patient_id,
                       clinic_id=item.session.consultation.clinic_id,
                       instance=event.instance, participant_authorized=True,
                   ).exists()]
    else:
        raise ChannelError("verified_acceptance_required")
    if len(invites) != 1:
        raise ChannelError("ambiguous_invitation")
    invite = invites[0]
    session = invite.session
    consultation = session.consultation
    if (session.state not in {"created", "awaiting_acceptance"}
            or session.current_question not in {None, "P0"}
            or consultation.status == Consultation.STATUS_CANCELLED
            or consultation.appointment_status != Consultation.APPOINTMENT_SCHEDULED
            or not consultation.doctor.clinics.filter(pk=consultation.clinic_id).exists()):
        raise ChannelError("acceptance_not_at_p0")
    try:
        occurred = datetime.fromisoformat(payload["occurred_at"])
        recipient = normalize_phone(consultation.patient.phone)
    except (KeyError, TypeError, ValueError, PhoneNumberError):
        raise ChannelError("test_patient_contact_unavailable") from None
    if not invite.started_at or occurred < invite.started_at.replace(microsecond=0):
        raise ChannelError("stale_quarantined_event")
    if consultation.patient_id not in test_identity_allowlist_patient_ids():
        raise PermissionDenied
    if not _is_homologation_reception_operator(actor, consultation.clinic_id, consultation.patient_id):
        raise PermissionDenied
    authorization = PilotWhatsAppTestContactAuthorization.objects.filter(
        consultation=consultation, patient_id=consultation.patient_id,
        clinic_id=consultation.clinic_id, instance=event.instance,
        participant_authorized=True,
    ).first()
    if authorization is None or not authorized_roles(authorization.authorized_by, consultation):
        raise ChannelError("test_contact_not_authorized")
    if not _recipient_matches(invite, recipient):
        raise ChannelError("test_patient_does_not_match_unique_invite")
    identities = identities_from_key(payload.get("key", {}))
    pns = {identity_digest(event.instance, item): item for item in identities if item.kind == "pn"}
    if not pns:
        raise ChannelError("test_link_requires_pn")
    canonical_pns = {item.phone for item in pns.values() if item.phone is not None}
    if len(canonical_pns) > 1:
        raise ChannelError("identity_provider_conflict")
    for digest in pns:
        if PilotWhatsAppIdentityBinding.objects.filter(
                instance=event.instance, identity_digest=digest,
        ).exclude(patient_id=consultation.patient_id).exists():
            raise ChannelError("identity_already_bound")
    if not tagged:
        eligible = _untagged_consent_invites(event.instance, recipient, decision, occurred)
        if [item.pk for item in eligible] != [invite.pk]:
            raise ChannelError("ambiguous_invitation")
    return payload, invite, authorization, pns


def list_homologation_acceptance_events(*, actor, config):
    """Return only sanitized, allowlisted consent events scoped to this receptionist."""
    if not test_identity_link_enabled() or not test_automation_enabled() or config is None:
        return []
    now = timezone.now()
    events = PilotWhatsAppQuarantinedEvent.objects.filter(
        instance=config.instance, state="pending", expires_at__gt=timezone.now(),
        received_at__gte=now - timedelta(hours=24),
    ).order_by("received_at", "pk")[:50]
    result = []
    for event in events:
        try:
            _, invite, _, _ = _homologation_acceptance_context(event, actor=actor, config=config)
        except (ChannelError, PermissionDenied, ValueError, TypeError, KeyError):
            continue
        consultation = invite.session.consultation
        result.append({
            "event": event.pk,
            "correlation": event.event_digest[:16],
            "received_at": event.received_at.isoformat(),
            "patient": consultation.patient_id,
            "patient_name": consultation.patient.name,
            "masked_phone": consultation.patient.masked_phone,
            "clinic": consultation.clinic_id,
            "clinic_name": consultation.clinic.name,
            "consultation": consultation.pk,
            "scheduled_for": consultation.scheduled_for.isoformat(),
            "result": "pending",
        })
    recent = PilotWhatsAppQuarantinedEvent.objects.filter(
        instance=config.instance, state="reprocessed", processed_at__gte=now - timedelta(hours=24),
        test_identity_link__isnull=False,
    ).select_related("test_identity_link__patient").order_by("-processed_at", "-pk")[:20]
    for event in recent:
        audit = event.test_identity_link
        if not _is_homologation_reception_operator(actor, audit.clinic_id, audit.patient_id):
            continue
        incoming = PilotWhatsAppIncoming.objects.filter(correlation_digest=event.event_digest).select_related(
            "invite__session__consultation__clinic",
        ).first()
        if incoming is None:
            continue
        invite = incoming.invite
        consultation = invite.session.consultation
        outbound = PilotWhatsAppOutbound.objects.filter(
            invite=invite, question_id="P1", kind="question",
        ).order_by("-pk").first()
        result.append({
            "event": event.pk,
            "correlation": event.event_digest[:16],
            "received_at": event.received_at.isoformat(),
            "patient": consultation.patient_id,
            "patient_name": consultation.patient.name,
            "masked_phone": consultation.patient.masked_phone,
            "clinic": consultation.clinic_id,
            "clinic_name": consultation.clinic.name,
            "consultation": consultation.pk,
            "scheduled_for": consultation.scheduled_for.isoformat(),
            "result": "reprocessed",
            "inbox_state": incoming.state,
            "interview_state": invite.session.state,
            "current_stage": invite.session.current_question,
            "first_question_delivery": outbound.state if outbound else None,
        })
    return result


@transaction.atomic
def continue_homologation_acceptance(event_id, *, actor, config):
    """One-click, reception-scoped test binding and replay of the preserved event."""
    event = PilotWhatsAppQuarantinedEvent.objects.select_for_update().filter(pk=event_id).first()
    if event is None:
        raise ChannelError("quarantine_not_reprocessable")
    _, invite, _, pns = _homologation_acceptance_context(event, actor=actor, config=config, for_update=True)
    consultation = invite.session.consultation
    bindings = []
    for digest, identity in pns.items():
        any_scope = list(PilotWhatsAppIdentityBinding.objects.select_for_update().filter(
            instance=event.instance, identity_digest=digest,
        ))
        if any(binding.patient_id != consultation.patient_id for binding in any_scope):
            raise ChannelError("identity_already_bound")
        binding = next((item for item in any_scope
                        if item.clinic_id == consultation.clinic_id), None)
        if binding is None:
            binding = PilotWhatsAppIdentityBinding.objects.create(
                instance=event.instance, clinic_id=consultation.clinic_id,
                patient_id=consultation.patient_id, identity_kind="pn",
                identity_digest=digest, provenance="pilot_test_manual", verified_by=actor,
            )
        bindings.append((digest, binding))
    if not bindings:
        raise ChannelError("test_link_requires_pn")
    audit = PilotWhatsAppTestIdentityLink.objects.create(
        event=event, binding=bindings[0][1], instance=event.instance,
        clinic_id=consultation.clinic_id, patient_id=consultation.patient_id,
        identity_digest=bindings[0][0], operator=actor,
        justification="homologation_one_click_allowlisted_test",
        fictitious_record_confirmed=True,
    )
    result = verify_and_reprocess_quarantined_event(
        event.pk, actor=actor, patient_id=consultation.patient_id,
        clinic_id=consultation.clinic_id, test_identity_link=audit,
    )
    logger.warning("pilot_wa stage=test_identity_link outcome=reprocessed method=homologation_single_click "
                   "correlation=%s", event.event_digest[:16])
    return result


def _consultation_for_proof(proof):
    payload = decrypt_payload(proof.event.encrypted_payload)
    match = REPLY.fullmatch(payload.get("text") or "")
    if not match:
        raise ChannelError("verified_acceptance_required")
    invite = PilotWhatsAppInvite.objects.select_related("session__consultation").filter(
        instance=proof.instance, reply_code=match.group(2).upper(),
        session__consultation__patient_id=proof.patient_id,
        session__consultation__clinic_id=proof.clinic_id,
    ).first()
    if invite is None:
        raise ChannelError("verified_identity_invite_mismatch")
    return invite.session.consultation


def _identity_for_proof(proof):
    payload = decrypt_payload(proof.event.encrypted_payload)
    identities = {identity_digest(proof.instance, identity): identity
                  for identity in identities_from_key(payload.get("key", {}))
                  if identity_digest(proof.instance, identity) == proof.identity_digest}
    if len(identities) != 1:
        raise ChannelError("quarantine_identity_missing")
    identity = next(iter(identities.values()))
    if identity.kind != "pn":
        raise ChannelError("quarantine_identity_missing")
    return identity


def identity_proof_review_details(proof_id, *, actor):
    """Expose only the audit material needed by a different scoped reviewer."""
    proof = PilotWhatsAppIdentityProof.objects.select_related(
        "event", "patient", "clinic", "requested_by", "verified_by",
    ).filter(pk=proof_id, state="awaiting_review").first()
    if proof is None:
        raise ChannelError("identity_proof_not_reviewable")
    single_operator = single_operator_identity_proof_enabled()
    if actor.pk in {proof.verified_by_id, proof.requested_by_id} and not (
            single_operator and actor.pk == proof.verified_by_id == proof.requested_by_id):
        raise ChannelError("independent_reviewer_required")
    if "reception" not in authorized_roles(actor, _consultation_for_proof(proof)):
        raise PermissionDenied
    return {
        "proof": proof.pk,
        "event": proof.event_id,
        "patient": proof.patient_id,
        "patient_name": proof.patient.name,
        "clinic": proof.clinic_id,
        "received_at": proof.event.received_at.isoformat(),
        "method": proof.method,
        "call_reference": proof.call_reference,
        "call_verified": bool(proof.verified_by_id and proof.verified_at),
        "call_verified_at": proof.verified_at.isoformat() if proof.verified_at else None,
        "expires_at": proof.expires_at.isoformat(),
    }


def expire_quarantined_events():
    """Remove encrypted quarantine payloads after the fixed 24-hour TTL."""
    deleted, _ = PilotWhatsAppQuarantinedEvent.objects.filter(expires_at__lte=timezone.now()).delete()
    return deleted


@transaction.atomic
def _claim(invite_id, config):
    invite = PilotWhatsAppInvite.objects.select_for_update().select_related("operator").filter(
        pk=invite_id, instance=config.instance, state="pending", available_at__lte=timezone.now(),
    ).first()
    if invite is None:
        return None
    try:
        session, _ = interview._locked(
            invite.session_id, invite.operator, invite.expected_revision,
        )
        if session.state != "created":
            raise ChannelError("not_invitable")
    except (PermissionDenied, ValidationError, ChannelError):
        invite.state, invite.failure_code = "cancelled", "stale_or_unauthorized"
        invite.save(update_fields=["state", "failure_code"])
        return None
    # A reply can arrive late after an uncertain provider response. Never start
    # the one authorized recovery while an earlier response is waiting to apply.
    if PilotWhatsAppIncoming.objects.filter(invite=invite, state="pending").exists():
        return None
    invite.state, invite.started_at = "sending", timezone.now()
    invite.attempts += 1
    invite.save(update_fields=["state", "started_at", "attempts"])
    attempt = PilotWhatsAppDeliveryAttempt.objects.create(
        invite=invite, attempt_number=invite.attempts, is_recovery=invite.recovery_used,
        state="sending", stage="connection_check",
        authorized_by=invite.recovery_authorized_by if invite.recovery_used else invite.operator,
        started_at=invite.started_at,
    )
    return invite, attempt


@transaction.atomic
def _finalize(invite_id, state, message_id=None, failure="", *, attempt_id=None,
              status_code=None, error_category="", stage="send", provider_identity_result=""):
    invite = PilotWhatsAppInvite.objects.select_for_update().select_related("operator").get(pk=invite_id)
    if invite.state != "sending":
        return
    invite.state, invite.failure_code = state, failure
    invite.provider_message_id = message_id
    if state == "retry":
        if invite.attempts > len(BACKOFF):
            invite.state = "failed"
        else:
            invite.state = "pending"
            invite.available_at = timezone.now() + timedelta(seconds=BACKOFF[invite.attempts - 1])
    if state == "accepted":
        try:
            interview.operate(invite.session_id, actor=invite.operator,
                              expected_revision=invite.expected_revision, action="invite")
        except (PermissionDenied, ValidationError):
            # Delivery may already have happened; never resend.
            invite.state, invite.failure_code = "uncertain", "session_changed_after_send"
        else:
            PilotWhatsAppOperationalEvent.objects.create(
                consultation_id=invite.session.consultation_id, kind="invitation_sent",
            )
    invite.save(update_fields=["state", "failure_code", "provider_message_id", "available_at"])
    attempt = (PilotWhatsAppDeliveryAttempt.objects.select_for_update().filter(pk=attempt_id).first()
               if attempt_id else invite.delivery_attempts.filter(completed_at__isnull=True).order_by("-started_at").first())
    if attempt:
        attempt.state = invite.state
        attempt.stage = stage
        attempt.status_code = status_code
        attempt.error_category = error_category or failure
        attempt.failure_code = failure
        attempt.provider_identity_result = provider_identity_result
        attempt.completed_at = timezone.now()
        attempt.save(update_fields=["state", "stage", "status_code", "error_category", "failure_code",
                                    "provider_identity_result", "completed_at"])
    if invite.state in {"failed", "uncertain"}:
        PilotWhatsAppOperationalEvent.objects.create(
            consultation_id=invite.session.consultation_id, kind="delivery_attention",
        )


def _dispatch(invite_id, client):
    claimed = _claim(invite_id, client.config)
    if claimed is None:
        return
    invite, attempt = claimed
    try:
        state = client.state()
    except TransportError as error:
        result = "failed" if invite.recovery_used or error.status in (401, 403, 404) else "retry"
        _finalize(invite.pk, result, failure=error.code, attempt_id=attempt.pk,
                  status_code=error.status, error_category=error.category, stage=error.stage)
        return
    if state != "open":
        _finalize(invite.pk, "failed" if invite.recovery_used else "retry", failure="not_connected", attempt_id=attempt.pk,
                  error_category="instance_unavailable", stage="connection_check")
        return
    try:
        receipt = client.send_invite(invite.recipient, invite.reply_code)
    except TransportError as error:
        # POST errors are uncertain unless authentication/routing proves the
        # provider rejected the request before delivery. HTTP 400 stays uncertain.
        result = "failed" if error.status in (401, 403, 404) else "uncertain"
        _finalize(invite.pk, result, failure=error.code, attempt_id=attempt.pk,
                  status_code=error.status, error_category=error.category, stage=error.stage)
    else:
        if isinstance(receipt, SendReceipt) and not receipt.recipient_verified:
            _finalize(invite.pk, "uncertain", message_id=receipt.message_id,
                      failure="provider_recipient_unverified", attempt_id=attempt.pk,
                      error_category="provider_recipient_unverified", stage="send",
                      provider_identity_result=receipt.recipient_identity)
            return
        message_id = receipt.message_id if isinstance(receipt, SendReceipt) else receipt
        _finalize(invite.pk, "accepted", message_id=message_id, attempt_id=attempt.pk,
                  error_category="accepted", stage="send",
                  provider_identity_result=(receipt.recipient_identity if isinstance(receipt, SendReceipt) else ""))


def _semantic_reply_candidate(reply_id):
    """Run inference outside the transaction; its context is rechecked under lock."""
    try:
        reply = PilotWhatsAppIncoming.objects.select_related("invite").filter(pk=reply_id, state="pending").first()
        if reply is None:
            return None
        invite = reply.invite
        session = InterviewSession.objects.filter(pk=invite.session_id).first()
        if (session is None or invite.state != "accepted" or session.state != "in_progress"
                or session.current_question not in {f"P{i}" for i in range(1, 9)}
                or session.question_state not in {"not_presented", "awaiting_answer", "awaiting_clarification"}):
            return None
        prompt = invite.outbound_messages.filter(question_id=session.current_question).order_by(
            "-revision", "-pk",
        ).first()
        if prompt is None or prompt.state not in {"accepted", "uncertain"}:
            return None
        recover_presentation = session.question_state == "not_presented"
        if recover_presentation and (prompt.state != "uncertain" or prompt.started_at is None
                                     or reply.recorded_at < prompt.started_at):
            return None
        if prompt.started_at and reply.occurred_at < prompt.started_at.replace(microsecond=0):
            return None
        gate_event_id = None
        if ai_session_gate.external_provider_selected():
            if not reply.external_ai_identity_verified:
                return None
            gate_event = ai_session_gate.active_external_gate_event(session.pk)
            if gate_event is None:
                logger.info("pilot_wa stage=semantic_interpretation outcome=blocked reason=session_gate")
                return None
            if reply.occurred_at.replace(microsecond=0) < gate_event.created_at.replace(microsecond=0):
                return None
            gate_event_id = gate_event.pk
        text = reply.normalized["data"]["content"]["text"]
        command = interview._command(text)
        if (REPLY.fullmatch(text) or _plain_consent_decision(text) or command in interview.STOP_PHRASES
                or command in UNKNOWN_ANSWERS or command in DECLINE_ANSWERS
                or command.startswith("corrigir ")):
            return None
        question = session.script["questions"][int(session.current_question[1:])]
        previous = interview._partial_evidence(session)
        history = interview.semantic_history(session, since=gate_event.created_at if gate_event_id else None,
                                             verified_channel_only=gate_event_id is not None)
        prompts = session.events.filter(
            kind="response_evaluated", question_id=session.current_question,
        )
        if gate_event_id is not None:
            # Partial fields can carry values accumulated before the grant.
            previous = None
            prompts = prompts.filter(recorded_at__gte=gate_event.created_at,
                                     channel_incoming__external_ai_identity_verified=True)
        previous_fields = previous.data.get("fields", {}) if previous else {}
        previous_answers = [{"question_id": item["question_id"], "text": item["text"]} for item in history]
        prompt_history = list(prompts.order_by("-pk").values_list("data", flat=True)[:2])
        prompt_history = [item.get("prompt", "") for item in reversed(prompt_history) if item.get("prompt")]
        interpretation = conversational_ai.interpret_answer(
            question, text, previous_fields=previous_fields, previous_prompts=prompt_history,
            previous_answers=previous_answers,
        )
        if interpretation is None:
            return None
        logger.info("pilot_wa stage=semantic_interpretation outcome=proposal provider=%s model=%s latency_ms=%s classification=%s",
                    interpretation.provider, interpretation.model, interpretation.latency_ms,
                    interpretation.classification)
        return {
            "session_id": session.pk, "revision": session.revision, "question_id": session.current_question,
            "answer_digest": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "classification": interpretation.classification, "fields": interpretation.fields,
            "evidence": interpretation.evidence,
            "clarification": interpretation.clarification, "provider": interpretation.provider,
            "model": interpretation.model, "latency_ms": interpretation.latency_ms,
            "gate_event_id": gate_event_id,
            "presentation_outbound_id": prompt.pk if recover_presentation else None,
        }
    except conversational_ai.InterpretationError as error:
        logger.warning("pilot_wa stage=semantic_interpretation outcome=fallback reason=%s", str(error))
    except (KeyError, TypeError, ValueError):
        logger.warning("pilot_wa stage=semantic_interpretation outcome=fallback reason=invalid_context")
    except Exception:  # provider bugs must fail closed to E5 and must not leak exception bodies
        logger.warning("pilot_wa stage=semantic_interpretation outcome=fallback reason=provider_failure")
    return None


def apply_reply(reply_id):
    candidate = _semantic_reply_candidate(reply_id)
    return _apply_reply_locked(reply_id, candidate)


@transaction.atomic
def _apply_reply_locked(reply_id, semantic_candidate=None):
    # Lock order is invitation, reply, session across both transport directions.
    invite_id = PilotWhatsAppIncoming.objects.values_list("invite_id", flat=True).get(pk=reply_id)
    invite = PilotWhatsAppInvite.objects.select_for_update().select_related("operator").get(pk=invite_id)
    reply = PilotWhatsAppIncoming.objects.select_for_update().get(pk=reply_id)
    correlation = reply.correlation_digest[:16]
    logger.info("pilot_wa stage=inbox_worker outcome=started correlation=%s", correlation)
    if reply.state != "pending":
        return
    text = reply.normalized["data"]["content"]["text"]
    match = REPLY.fullmatch(text)
    plain_decision = _plain_consent_decision(text)
    session = InterviewSession.objects.select_for_update().get(pk=invite.session_id)
    if invite.active and not ai_session_gate.recipient_route_is_unique(invite):
        reply.state = "recorded"
        reply.save(update_fields=["state"])
        logger.warning("pilot_wa stage=inbox_worker outcome=blocked reason=ambiguous_active_recipient")
        return
    initial_revision = session.revision
    observed_presentation_id = None
    gate_event = None
    if (semantic_candidate and semantic_candidate.get("gate_event_id") is not None
            and not ai_session_gate.candidate_gate_is_current(
                session.pk, semantic_candidate["gate_event_id"],
            )):
        # A revoked or superseded authorization invalidates an in-flight proposal;
        # E5 may still handle the reply under its ordinary deterministic rules.
        semantic_candidate = None
        logger.info("pilot_wa stage=semantic_interpretation outcome=discarded reason=session_gate_changed")
    if semantic_candidate and semantic_candidate.get("gate_event_id") is not None:
        gate_event = ai_session_gate.active_external_gate_event(session.pk)
    plain_p0 = bool(
        plain_decision and session.state in {"created", "awaiting_acceptance"}
        and session.current_question in {None, "P0"} and invite.active
        and _untagged_consent_invites(
            invite.instance, invite.recipient, plain_decision, reply.occurred_at,
        ) == [invite]
    )
    can_reconcile_late_reply = (
        match and (invite.state == "uncertain" or (invite.state == "pending" and invite.recovery_used))
        and session.state == "created" and match.group(2).upper() == invite.reply_code
    ) or (plain_p0 and invite.state in {"uncertain", "pending"} and session.state == "created")
    if can_reconcile_late_reply:
        try:
            interview.operate(session.pk, actor=invite.operator,
                              expected_revision=invite.expected_revision, action="invite")
        except (PermissionDenied, ValidationError, ChannelError):
            reply.state = "recorded"
            reply.save(update_fields=["state"])
            return
        invite.state = "accepted"
        invite.save(update_fields=["state"])
        PilotWhatsAppOperationalEvent.objects.create(
            consultation_id=session.consultation_id, kind="invitation_sent",
        )
        logger.info("pilot_wa stage=invite_reconciliation outcome=accepted_by_authenticated_reply correlation=%s",
                    correlation)
        session.refresh_from_db()
    if invite.state != "accepted":
        logger.warning("pilot_wa stage=reply_worker outcome=blocked reason=invite_not_accepted")
        return
    if match or (plain_decision and session.current_question == "P0"):
        if match:
            decision, code = (part.upper() for part in match.groups())
        else:
            decision = "ACEITO" if plain_decision == "CONFIRMO" else "RECUSO"
            code = None
        if (session.state != "awaiting_acceptance" or session.current_question != "P0"
                or (code is not None and code != invite.reply_code)
                or (code is None and not plain_p0)):
            reply.state = "recorded"
            reply.save(update_fields=["state"])
            PilotWhatsAppOperationalEvent.objects.create(
                consultation_id=session.consultation_id, kind="inbound_attention",
            )
            logger.warning("pilot_wa stage=consent outcome=blocked reason=session_or_code_mismatch")
            return
        try:
            with transaction.atomic():
                progress = interview.record_whatsapp_agreement(
                    session.pk, actor=invite.operator, expected_revision=session.revision,
                    source_text=decision.casefold(), accepted=decision == "ACEITO", channel_event_id=reply.pk,
                    channel_incoming=reply,
                )
        except (PermissionDenied, ValidationError):
            reply.state = "recorded"
        else:
            reply.state = "applied"
            PilotWhatsAppOperationalEvent.objects.create(
                consultation_id=session.consultation_id, kind="inbound_processed",
            )
            logger.info("pilot_wa stage=consent outcome=applied correlation=%s", correlation)
            if decision == "ACEITO":
                ai_session_gate.grant_after_whatsapp_acceptance(session.pk)
                PilotWhatsAppOperationalEvent.objects.create(
                    consultation_id=session.consultation_id, kind="interview_started",
                )
                _queue_outbound(invite, progress, correlation_digest=reply.correlation_digest)
            else:
                invite.active = False
                invite.save(update_fields=["active"])
                PilotWhatsAppOperationalEvent.objects.create(
                    consultation_id=session.consultation_id, kind="interview_declined",
                )
        reply.save(update_fields=["state"])
        return

    if plain_decision and session.current_question != "P9":
        reply.state = "recorded"
        reply.save(update_fields=["state"])
        PilotWhatsAppOperationalEvent.objects.create(
            consultation_id=session.consultation_id, kind="inbound_attention",
        )
        return

    last = invite.replies.filter(state="applied").exclude(pk=reply.pk).order_by("-occurred_at", "-pk").first()
    latest_prompt = invite.outbound_messages.filter(state="accepted").order_by("-revision", "-pk").first()
    sent_at = latest_prompt.started_at.replace(microsecond=0) if latest_prompt and latest_prompt.started_at else None
    if ((last and (reply.occurred_at, reply.pk) < (last.occurred_at, last.pk))
            or (sent_at and reply.occurred_at < sent_at)):
        reply.state = "stale"
        reply.save(update_fields=["state"])
        return
    latest_prompt = invite.outbound_messages.filter(question_id=session.current_question).order_by(
        "-revision", "-pk",
    ).first()
    if latest_prompt is None:
        reply.state = "recorded"
        reply.save(update_fields=["state"])
        return
    if latest_prompt.state in {"pending", "sending"}:
        # Give the provider request a chance to finalize before interpreting a
        # fast reply. If it later becomes uncertain, the next worker pass can
        # use this same authenticated event as interaction evidence.
        return
    if latest_prompt.state == "uncertain":
        prompt_started_at = latest_prompt.started_at.replace(microsecond=0) if latest_prompt.started_at else None
        if (prompt_started_at is not None and (
                reply.occurred_at < prompt_started_at
                or reply.recorded_at < latest_prompt.started_at
        )):
            reply.state = "stale"
            reply.save(update_fields=["state"])
            return
        if session.question_state == "not_presented":
            try:
                interview.record_prompt_interaction_from_reply(
                    session.pk, actor=invite.operator, expected_revision=session.revision,
                    channel_outbound=latest_prompt, channel_incoming=reply,
                )
            except (PermissionDenied, ValidationError):
                reply.state = "recorded"
                reply.save(update_fields=["state"])
                return
            session.refresh_from_db()
            observed_presentation_id = latest_prompt.pk
            PilotWhatsAppOperationalEvent.objects.create(
                consultation_id=session.consultation_id, kind="outbound_response_observed", outbound=latest_prompt,
            )
            logger.info("pilot_wa stage=outbound_reconciliation outcome=interaction_observed "
                        "provider_receipt=uncertain correlation=%s", correlation)
    elif latest_prompt.state != "accepted":
        reply.state = "recorded"
        reply.save(update_fields=["state"])
        return
    if session.state == "paused" and text.strip().casefold() in {"continuar", "retomar"}:
        try:
            progress = interview.record_whatsapp_resume(
                session.pk, actor=invite.operator, expected_revision=session.revision, channel_incoming=reply,
            )
        except (PermissionDenied, ValidationError):
            reply.state = "recorded"
        else:
            reply.state = "applied"
            PilotWhatsAppOperationalEvent.objects.create(
                consultation_id=session.consultation_id, kind="interview_resumed",
            )
            _queue_outbound(invite, progress)
        reply.save(update_fields=["state"])
        return
    if session.current_question is None:
        reply.state = "recorded"
        reply.save(update_fields=["state"])
        return
    if session.question_state == "not_presented":
        # Persist and defer an unusually fast inbound answer until the provider
        # receipt commits the presentation transition.
        return
    try:
        if session.current_question == "P9":
            correction = re.fullmatch(r"CORRIGIR\s+(P[1-8])", text.strip(), re.I)
            if correction:
                progress = interview.request_correction(
                    session.pk, actor=invite.operator, expected_revision=session.revision,
                    question_id=correction.group(1).upper(), source_text=text, channel_incoming=reply,
                )
                kind, override = "question", None
            else:
                confirmation = re.fullmatch(r"CONFIRMO(?:\s+([A-F0-9]{64}))?", text.strip(), re.I)
                expected = session.recap_version.upper() if session.recap_version else None
                recap_was_presented = InterviewEvent.objects.filter(
                    session=session, question_id="P9", channel_outbound=latest_prompt,
                    kind__in=("present", "prompt_interaction_observed"),
                    data__recap_version=session.recap_version,
                ).exists()
                if (confirmation is None or expected is None
                        or (confirmation.group(1) is not None and confirmation.group(1).upper() != expected)
                        or latest_prompt.question_id != "P9" or not recap_was_presented):
                    reply.state = "recorded"
                    reply.save(update_fields=["state"])
                    return
                progress = interview.simulate_response(
                    session.pk, actor=invite.operator, expected_revision=session.revision,
                    question_id="P9", source_text="confirmo", recap_version=session.recap_version,
                    channel_incoming=reply,
                )
                kind, override = "question", None
        elif text.strip().casefold() in {"parar", "pausar", "quero parar", "quero pausar"}:
            progress = interview.simulate_response(
                session.pk, actor=invite.operator, expected_revision=session.revision,
                question_id=session.current_question, source_text=text, channel_incoming=reply,
            )
            kind, override = "question", None
        else:
            semantic_result = None
            presentation_id = semantic_candidate.get("presentation_outbound_id") if semantic_candidate else None
            if (semantic_candidate and semantic_candidate["session_id"] == session.pk
                    and semantic_candidate["revision"] == initial_revision
                    and presentation_id == observed_presentation_id
                    and session.revision == initial_revision + int(observed_presentation_id is not None)
                    and semantic_candidate["question_id"] == session.current_question
                    and semantic_candidate["answer_digest"] == hashlib.sha256(text.encode("utf-8")).hexdigest()):
                semantic_result = {key: semantic_candidate[key] for key in (
                    "session_id", "revision", "question_id", "answer_digest", "classification",
                    "fields", "evidence", "clarification", "provider", "model", "latency_ms",
                )}
                semantic_result["revision"] = session.revision
            evaluated = interview.evaluate_response(
                session.pk, actor=invite.operator, expected_revision=session.revision,
                question_id=session.current_question, source_text=text, channel_incoming=reply,
                semantic_result=semantic_result, semantic_history_since=gate_event.created_at if gate_event else None,
            )
            progress = evaluated.progress
            kind = "clarification" if evaluated.prompt_kind == "clarification" else "decision" if evaluated.prompt_kind == "decision" else "question"
            override = evaluated.prompt
    except (PermissionDenied, ValidationError):
        reply.state = "recorded"
    else:
        reply.state = "applied"
        PilotWhatsAppOperationalEvent.objects.create(
            consultation_id=invite.session.consultation_id, kind="inbound_processed",
        )
        logger.info("pilot_wa stage=reply_worker outcome=applied correlation=%s", correlation)
        current = InterviewSession.objects.get(pk=invite.session_id)
        if current.state == "paused":
            PilotWhatsAppOperationalEvent.objects.create(
                consultation_id=current.consultation_id, kind="interview_paused",
            )
        elif current.state == "completed":
            invite.active = False
            invite.save(update_fields=["active"])
            PilotWhatsAppOperationalEvent.objects.create(
                consultation_id=current.consultation_id, kind="interview_completed",
            )
        else:
            _queue_outbound(invite, progress, kind=kind, text=override,
                            correlation_digest=reply.correlation_digest)
    reply.save(update_fields=["state"])


@transaction.atomic
def _claim_outbound(message_id, config):
    item = PilotWhatsAppOutbound.objects.select_for_update().select_related("invite", "invite__operator").filter(
        pk=message_id, invite__instance=config.instance, state="pending", available_at__lte=timezone.now(),
    ).first()
    if item is None:
        return None
    session = InterviewSession.objects.filter(pk=item.invite.session_id).first()
    if (not item.invite.active or item.invite.state != "accepted" or session is None
            or session.revision != item.revision or session.current_question != item.question_id):
        item.state, item.failure_code = "cancelled", "stale_outbound"
        item.save(update_fields=["state", "failure_code"])
        return None
    item.state, item.started_at = "sending", timezone.now()
    item.attempts += 1
    item.save(update_fields=["state", "started_at", "attempts"])
    PilotWhatsAppDeliveryAttempt.objects.create(
        outbound=item, attempt_number=item.attempts, state="sending", stage="connection_check",
        authorized_by=item.invite.operator, started_at=item.started_at,
    )
    return item


def _dispatch_outbound(message_id, client):
    item = _claim_outbound(message_id, client.config)
    if item is None:
        return
    correlation = item.correlation_digest[:16]
    logger.info("pilot_wa stage=outbound_worker outcome=claimed correlation=%s", correlation)
    attempt = item.delivery_attempts.filter(completed_at__isnull=True).order_by("-started_at").first()
    try:
        if client.state() != "open":
            terminal = item.attempts > len(BACKOFF)
            PilotWhatsAppOutbound.objects.filter(pk=item.pk, state="sending").update(
                state="failed" if terminal else "pending", failure_code="not_connected",
                available_at=timezone.now() + timedelta(seconds=(BACKOFF[item.attempts - 1]
                                                                 if not terminal else 0)),
            )
            if attempt:
                attempt.state = "failed" if terminal else "pending"
                attempt.stage, attempt.error_category = "connection_check", "instance_unavailable"
                attempt.failure_code, attempt.completed_at = "not_connected", timezone.now()
                attempt.save(update_fields=["state", "stage", "error_category", "failure_code", "completed_at"])
            if terminal:
                PilotWhatsAppOperationalEvent.objects.create(
                    consultation_id=item.invite.session.consultation_id, kind="delivery_attention", outbound=item,
                )
            return
        receipt = client.send_text(item.invite.recipient, item.text)
    except TransportError as error:
        # A POST may have reached WhatsApp; HTTP 400 alone never proves otherwise.
        if error.stage == "connection_check":
            terminal = item.attempts > len(BACKOFF)
            state = "failed" if terminal else "pending"
            available_at = timezone.now() + timedelta(seconds=(BACKOFF[item.attempts - 1]
                                                                 if not terminal else 0))
        else:
            state = "failed" if error.status in (401, 403, 404) else "uncertain"
            available_at = item.available_at
        PilotWhatsAppOutbound.objects.filter(pk=item.pk, state="sending").update(
            state=state, failure_code=error.code, available_at=available_at,
        )
        if attempt:
            attempt.state, attempt.stage = state, error.stage
            attempt.status_code, attempt.error_category = error.status, error.category
            attempt.failure_code, attempt.completed_at = error.code, timezone.now()
            attempt.save(update_fields=["state", "stage", "status_code", "error_category",
                                        "failure_code", "completed_at"])
        PilotWhatsAppOperationalEvent.objects.create(
            consultation_id=item.invite.session.consultation_id, kind="delivery_attention", outbound=item,
        )
        logger.warning("pilot_wa stage=outbound outcome=error stage_code=%s category=%s http_status=%s correlation=%s",
                       error.stage, error.category, error.status, correlation)
        return
    if isinstance(receipt, SendReceipt) and not receipt.recipient_verified:
        with transaction.atomic():
            current = PilotWhatsAppOutbound.objects.select_for_update().get(pk=item.pk)
            if current.state != "sending":
                return
            current.state = "uncertain"
            current.provider_message_id = receipt.message_id
            current.failure_code = "provider_recipient_unverified"
            current.save(update_fields=["state", "provider_message_id", "failure_code"])
            PilotWhatsAppOperationalEvent.objects.create(
                consultation_id=item.invite.session.consultation_id, kind="delivery_attention", outbound=current,
            )
            if attempt:
                attempt.state, attempt.stage = "uncertain", "send"
                attempt.error_category = "provider_recipient_unverified"
                attempt.provider_identity_result = receipt.recipient_identity
                attempt.failure_code = "provider_recipient_unverified"
                attempt.completed_at = timezone.now()
                attempt.save(update_fields=["state", "stage", "error_category", "provider_identity_result",
                                            "failure_code", "completed_at"])
        logger.warning("pilot_wa stage=outbound outcome=uncertain reason=provider_recipient_unverified correlation=%s",
                       correlation)
        return
    provider_id = receipt.message_id if isinstance(receipt, SendReceipt) else receipt
    with transaction.atomic():
        current = PilotWhatsAppOutbound.objects.select_for_update().get(pk=item.pk)
        if current.state != "sending":
            return
        current.state, current.provider_message_id = "accepted", provider_id
        current.save(update_fields=["state", "provider_message_id"])
        PilotWhatsAppOperationalEvent.objects.create(
            consultation_id=item.invite.session.consultation_id, kind="outbound_accepted",
        )
        logger.info("pilot_wa stage=outbound outcome=accepted_by_provider correlation=%s", correlation)
        if attempt:
            attempt.state, attempt.stage = "accepted", "send"
            attempt.error_category, attempt.completed_at = "accepted", timezone.now()
            attempt.provider_identity_result = receipt.recipient_identity if isinstance(receipt, SendReceipt) else ""
            attempt.save(update_fields=["state", "stage", "error_category", "provider_identity_result", "completed_at"])
        session = InterviewSession.objects.get(pk=item.invite.session_id)
        if session.revision != current.revision or session.current_question != current.question_id:
            current.state, current.failure_code = "uncertain", "session_changed_after_send"
            current.save(update_fields=["state", "failure_code"])
            PilotWhatsAppOperationalEvent.objects.create(
                consultation_id=item.invite.session.consultation_id, kind="delivery_attention", outbound=current,
            )
            return
        if current.kind == "question" and session.question_state == "not_presented":
            try:
                interview.operate(session.pk, actor=item.invite.operator, expected_revision=session.revision,
                                  action="present", channel_outbound=current)
            except (PermissionDenied, ValidationError):
                current.state, current.failure_code = "uncertain", "session_changed_after_send"
                current.save(update_fields=["state", "failure_code"])
                PilotWhatsAppOperationalEvent.objects.create(
                    consultation_id=item.invite.session.consultation_id, kind="delivery_attention", outbound=current,
                )
        elif current.kind == "clarification" and session.clarification_reservation == "reserved":
            try:
                interview.clarify(session.pk, actor=item.invite.operator, expected_revision=session.revision,
                                  action="accepted", channel_outbound=current)
            except (PermissionDenied, ValidationError):
                current.state, current.failure_code = "uncertain", "session_changed_after_send"
                current.save(update_fields=["state", "failure_code"])
                PilotWhatsAppOperationalEvent.objects.create(
                    consultation_id=item.invite.session.consultation_id, kind="delivery_attention", outbound=current,
                )


def dispatch_invite(invite_id, client=None):
    """Claim and send one committed invite. Repeated Celery deliveries are harmless."""
    if client is None:
        config = EvolutionConfig.load()
        if config is None:
            return
        client = EvolutionClient(config)
    _dispatch(invite_id, client)


def drain(client=None):
    """Poll committed work; only identifiers are sent through the Celery broker."""
    if client is None:
        config = EvolutionConfig.load()
        if config is None:
            return
        client = EvolutionClient(config)
    instance = client.config.instance
    stale_invites = list(PilotWhatsAppInvite.objects.filter(
        instance=instance, state="sending", started_at__lt=timezone.now() - CLAIM_TIMEOUT,
    ).values_list("pk", flat=True))
    PilotWhatsAppInvite.objects.filter(pk__in=stale_invites).update(state="uncertain", failure_code="interrupted_send")
    PilotWhatsAppDeliveryAttempt.objects.filter(invite_id__in=stale_invites, completed_at__isnull=True).update(
        state="uncertain", stage="interrupted", error_category="worker_interrupted",
        failure_code="interrupted_send", completed_at=timezone.now(),
    )
    due = PilotWhatsAppInvite.objects.filter(
        instance=instance, state="pending", available_at__lte=timezone.now(),
    ).order_by("pk").values_list("pk", flat=True)
    for invite_id in list(due[:10]):
        _dispatch(invite_id, client)
    pending = PilotWhatsAppIncoming.objects.filter(
        invite__instance=instance, invite__state__in=("accepted", "uncertain", "pending"), state="pending",
    ).order_by("occurred_at", "pk").values_list("pk", flat=True)
    for reply_id in list(pending[:30]):
        apply_reply(reply_id)
    PilotWhatsAppOutbound.objects.filter(
        invite__instance=instance, state="sending", started_at__lt=timezone.now() - CLAIM_TIMEOUT,
    ).update(state="uncertain", failure_code="interrupted_send")
    PilotWhatsAppDeliveryAttempt.objects.filter(
        outbound__invite__instance=instance, outbound__state="uncertain",
        completed_at__isnull=True, started_at__lt=timezone.now() - CLAIM_TIMEOUT,
    ).update(state="uncertain", stage="interrupted", error_category="worker_interrupted",
             failure_code="interrupted_send", completed_at=timezone.now())
    outbound = PilotWhatsAppOutbound.objects.filter(
        invite__instance=instance, state="pending", available_at__lte=timezone.now(),
    ).order_by("pk").values_list("pk", flat=True)
    for message_id in list(outbound[:20]):
        _dispatch_outbound(message_id, client)
