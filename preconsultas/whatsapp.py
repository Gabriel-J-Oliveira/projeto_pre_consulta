"""Durable inbox and outbox for the invitation and explicit P0 pilot reply."""
from datetime import datetime, timedelta, timezone as utc
import json
import logging
import os
import re
import hashlib

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import Q
from django.utils import timezone

from . import interview, conversational_ai, ai_session_gate
from .answer_evaluation import DECLINE as DECLINE_ANSWERS, UNKNOWN as UNKNOWN_ANSWERS
from .models import (Consultation, InterviewEvent, InterviewSession, PilotConversationMedia,
                     PilotWhatsAppDeliveryAttempt,
                     Patient, PilotWhatsAppIdentityBinding, PilotWhatsAppIncoming, PilotWhatsAppInvite,
                     PilotWhatsAppOperationalEvent, PilotWhatsAppOutbound,
                     PilotWhatsAppQuarantinedEvent, PilotSemanticWork)
from .pilot_contracts import fingerprint, validate
from .pilot_contracts.validation import event_identity
from .phone_numbers import PhoneNumberError, normalize_phone
from .state_engine import authorized_roles
from .whatsapp_evolution import (EvolutionClient, EvolutionConfig, SendReceipt, TransportError,
                                 phone_jid, valid_message_id)
from .whatsapp_identity import (decrypt_payload, encrypt_payload, event_digest, identities_from_key,
                                identity_digest, provider_number_digest)

MAX_WEBHOOK_BYTES = 65536
CLAIM_TIMEOUT = timedelta(seconds=90)
BACKOFF = (5, 30)
logger = logging.getLogger(__name__)


def test_automation_enabled():
    """Automatic fictitious pilot actions are opt-in for homologation only."""
    enabled = os.getenv("PILOT_WA_TEST_AUTOMATION_ENABLED", "false").strip().lower() in {
        "1", "true", "yes", "on",
    }
    environment = os.getenv("PRECONSULTA_DEPLOYMENT_ENV", "production").strip().lower()
    return enabled and environment == "homologation"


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


def _has_trusted_identity_evidence(binding):
    return (binding.provenance == "provider_pair"
            or (bool(binding.provider_number_digest) and binding.provider_number_verified_at is not None))


def _binding_matches_phone(binding, instance, phone):
    if binding.provenance == "provider_pair":
        return True
    try:
        return (binding.provider_number_verified_at is not None
                and binding.provider_number_digest == provider_number_digest(instance, phone))
    except PhoneNumberError:
        return False


def _receipt_matches_provider_binding(invite, receipt):
    """Accept an alternate send JID only when this exact identity was provider-resolved."""
    if (not isinstance(receipt, SendReceipt) or not valid_message_id(receipt.message_id)
            or not receipt.provider_identities):
        return False
    consultation = invite.session.consultation
    try:
        phone = normalize_phone(invite.recipient)
        expected_phone_digest = provider_number_digest(invite.instance, phone)
    except PhoneNumberError:
        return False
    verified = False
    for identity in receipt.provider_identities:
        digest = identity_digest(invite.instance, identity)
        bindings = PilotWhatsAppIdentityBinding.objects.filter(
            instance=invite.instance, identity_digest=digest, identity_kind=identity.kind,
        )
        if bindings.exclude(patient_id=consultation.patient_id).exists():
            return False
        scoped = bindings.filter(
            clinic_id=consultation.clinic_id, patient_id=consultation.patient_id,
        )
        if scoped.exists() and any(
            binding.provider_number_digest == expected_phone_digest
            and binding.provider_number_verified_at is not None
            and _binding_matches_phone(binding, invite.instance, phone)
            for binding in scoped
        ):
            verified = True
    return verified


def _untagged_consent_invites(instance, recipient, decision, occurred_at):
    """Find one time-valid P0/P9 destination without guessing between sessions."""
    # An authenticated reply may race the provider's send receipt. Retain a
    # matching inbound for the worker to apply only after acceptance is known.
    eligible_states = {"pending", "sending", "accepted", "uncertain"}
    queryset = PilotWhatsAppInvite.objects.select_for_update().filter(
        instance=instance, active=True, state__in=eligible_states,
        session__consultation__appointment_status=Consultation.APPOINTMENT_SCHEDULED,
    ).exclude(session__consultation__status=Consultation.STATUS_CANCELLED).select_related(
        "session", "session__consultation__patient",
    )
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


def _has_other_active_recipient_route(instance, recipient, *, exclude_session_id=None,
                                      exclude_consultation_id=None):
    invites = PilotWhatsAppInvite.objects.filter(
        instance=instance, active=True, state__in=("pending", "sending", "uncertain", "accepted"),
        session__state__in=("created", "awaiting_acceptance", "in_progress", "awaiting_confirmation", "paused"),
        session__consultation__appointment_status=Consultation.APPOINTMENT_SCHEDULED,
    ).exclude(session__consultation__status=Consultation.STATUS_CANCELLED)
    if exclude_session_id is not None:
        invites = invites.exclude(session_id=exclude_session_id)
    if exclude_consultation_id is not None:
        invites = invites.exclude(session__consultation_id=exclude_consultation_id)
    return any(_recipient_matches(invite, recipient) for invite in invites.select_related(
        "session__consultation__patient",
    ).order_by("pk"))


def _lock_recipient_route(instance, recipient):
    """Serialize route creation for one instance/destination on PostgreSQL."""
    if connection.vendor != "postgresql":
        return
    digest = hashlib.sha256(f"{instance}\0{recipient}".encode("utf-8")).digest()[:8]
    key = int.from_bytes(digest, "big", signed=True)
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [key])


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
    for wrapper in ("ephemeralMessage", "viewOnceMessage", "viewOnceMessageV2"):
        nested = message.get(wrapper) if isinstance(message, dict) else None
        if isinstance(nested, dict) and isinstance(nested.get("message"), dict):
            message = nested["message"]
            break
    text = message.get("conversation") if isinstance(message, dict) else None
    if text is None and isinstance(message, dict) and isinstance(message.get("extendedTextMessage"), dict):
        text = message["extendedTextMessage"].get("text")
    if not isinstance(text, str) or len(text) > 2000:
        text = None
    media = _parse_inbound_media(message)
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
            "media": media,
            # Keep only Baileys' message object fields needed by Evolution's
            # media decoder; never put this envelope in the normalised event.
            "provider_message": ({"key": data["key"], "message": data["message"],
                                  "messageTimestamp": timestamp} if media is not None else None),
            "provider_id": provider_id, "occurred": occurred}


def _parse_inbound_media(message):
    """Normalize supported WhatsApp media metadata without trusting file bytes."""
    if not isinstance(message, dict):
        return None
    found = next(((kind, message[key]) for key, kind in (
        ("audioMessage", "audio"), ("imageMessage", "image"), ("documentMessage", "document"),
    ) if isinstance(message.get(key), dict)), None)
    if found is None:
        return None
    kind, item = found
    raw_mime = item.get("mimetype", "")
    raw_mime = raw_mime.split(";", 1)[0].strip().casefold() if isinstance(raw_mime, str) else ""
    if not re.fullmatch(r"[a-z0-9.+-]{1,32}/[a-z0-9.+-]{1,32}", raw_mime):
        raw_mime = "unknown"
    declared_size = item.get("fileLength")
    if type(declared_size) is not int or not 0 < declared_size <= 2**63 - 1:
        declared_size = None
    extension = {"audio/ogg": "ogg", "audio/mpeg": "mp3", "audio/wav": "wav",
                 "application/pdf": "pdf", "image/png": "png", "image/jpeg": "jpg",
                 "image/webp": "webp"}.get(raw_mime, "bin")
    generated_prefix = {"audio": "whatsapp-audio", "image": "whatsapp-image",
                        "document": "whatsapp-document"}[kind]
    raw_filename = item.get("fileName") if kind == "document" else None
    if isinstance(raw_filename, str) and raw_filename.strip():
        filename = re.sub(r"[\\/\x00-\x1f\x7f]", "_", raw_filename.strip())[:180].strip(" .")
        if not filename:
            filename = f"{generated_prefix}.{extension}"
    else:
        filename = f"{generated_prefix}.{extension}"
    result = {"kind": kind, "mime_type": ("audio/ogg" if kind == "audio" and raw_mime == "audio/ogg"
                                           else raw_mime)[:64] or "unknown",
              "filename": filename, "size_bytes": declared_size}
    if kind == "audio":
        duration = item.get("seconds")
        if type(duration) is not int or duration < 0 or duration > 3600:
            duration = None
        result.update(duration_seconds=duration, voice_note=item.get("ptt") is True)
    else:
        caption = item.get("caption")
        if caption is not None and not isinstance(caption, str):
            caption = None
        if isinstance(caption, str) and len(caption) > 8000:
            raise ChannelError("invalid_event")
        result["caption"] = caption if isinstance(caption, str) and caption.strip() else None
        for key in (("width", "height") if kind == "image" else ("pageCount",)):
            value = item.get(key)
            if type(value) is int and 0 < value <= 2**31 - 1:
                result[key] = value
    return result


@transaction.atomic
def queue_invite(session_id, *, actor, expected_revision, recipient, config):
    consultation_id = InterviewSession.objects.filter(pk=session_id).values_list(
        "consultation_id", flat=True,
    ).first()
    if consultation_id is None:
        raise PermissionDenied
    consultation = Consultation.objects.select_for_update().filter(pk=consultation_id).first()
    if (consultation is None or consultation.appointment_status != Consultation.APPOINTMENT_SCHEDULED
            or consultation.status == Consultation.STATUS_CANCELLED):
        raise ChannelError("appointment_cancelled")
    Patient.objects.select_for_update().get(pk=consultation.patient_id)
    session, operator = interview._locked(session_id, actor, expected_revision)
    if session.state != "created":
        raise ChannelError("not_invitable")
    recipient = normalize_recipient(recipient)
    _lock_recipient_route(config.instance, recipient)
    if _has_other_active_recipient_route(config.instance, recipient, exclude_session_id=session_id):
        raise ChannelError("active_interview_conflict")
    existing = PilotWhatsAppInvite.objects.filter(session=session).first()
    if existing:
        if (existing.recipient, existing.instance, existing.operator_id) != (
            recipient, config.instance, operator.pk,
        ):
            raise ChannelError("invite_conflict")
        return existing.pk
    return PilotWhatsAppInvite.objects.create(
        session=session, operator=operator, instance=config.instance, recipient=recipient,
        expected_revision=expected_revision,
    ).pk


def _invitation_message(invite):
    """Minimal appointment details plus the single, code-free consent choice."""
    consultation = invite.session.consultation
    scheduled = timezone.localtime(consultation.scheduled_for)
    return (
        f"Olá, {consultation.patient.name}! Você tem uma consulta agendada com "
        f"{consultation.doctor.name}, no dia {scheduled:%d/%m/%Y}, às {scheduled:%H:%M}, "
        f"na {consultation.clinic.name}.\n\n"
        "Confirma os dados e concorda em iniciar seu pré-atendimento por WhatsApp?\n\n"
        "Responda CONFIRMO para continuar ou RECUSO caso não queira participar."
    )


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
    Patient.objects.select_for_update().get(pk=case.patient_id)
    recipient = normalize_recipient(recipient)
    try:
        registered_number = normalize_recipient(case.patient.phone)
    except ChannelError:
        raise ChannelError("patient_contact_missing") from None
    if recipient != registered_number:
        raise ChannelError("recipient_mismatch")
    _lock_recipient_route(config.instance, recipient)
    if _has_other_active_recipient_route(config.instance, recipient, exclude_consultation_id=case.pk):
        raise ChannelError("active_interview_conflict")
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
    incoming = list(PilotWhatsAppIncoming.objects.select_for_update().filter(
        invite_id=invite_id, state__in=("pending", "media_pending"),
    ).order_by("pk")) if invite_id is not None else []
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
    elif session.state in interview.FINAL_STATES:
        progress = interview._progress(session)
        result_state = "already_terminal"
    else:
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

    incoming_cancelled = 0
    for reply in incoming:
        reply.state = "stale"
        reply.save(update_fields=["state"])
        PilotConversationMedia.objects.filter(incoming=reply, state__in=(
            "download_pending", "downloading", "queued", "processing",
        )).update(state="failed", failure_code="session_cancelled")
        incoming_cancelled += 1

    ai_session_gate.revoke_external_ai_session_gate(
        session.pk, actor=authorized_actor, reason="Entrevista encerrada pelo ciclo do agendamento.",
    )

    return {"status": result_state, "progress": progress,
            "invite_state": invite.state if invite else None,
            "outbounds_cancelled": outbounds_cancelled,
            "incoming_preserved_as_stale": incoming_cancelled}


@transaction.atomic
def cancel_consultation_interviews(consultation_id, *, actor, reason):
    """End every interview transport attached to an appointment, preserving receipts."""
    session_ids = list(InterviewSession.objects.filter(
        consultation_id=consultation_id,
    ).order_by("pk").values_list("pk", flat=True))
    results = []
    for session_id in session_ids:
        session = InterviewSession.objects.filter(pk=session_id).first()
        if session is None:
            continue
        results.append(cancel_interview_session(
            session_id, actor=actor, expected_revision=session.revision, reason=reason,
        ))
    return results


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
    prompt = interview.adaptive_question_prompt(session) or PROMPTS[index]
    if index == 9:
        return interview._patient_recap_text(session)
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
    # A delivered webhook retry may arrive after P0 has already been consumed.
    # Deduplicate by the authenticated provider event before matching the
    # command against the now-advanced interview state.
    stable = {"provider_message_id": provider_id, "text": text, "media": parsed.get("media"),
              "occurred_at": occurred.isoformat()}
    event_version = fingerprint(stable)
    known_event = PilotWhatsAppIncoming.objects.filter(correlation_digest=correlation).first()
    if known_event:
        if known_event.event_version == event_version:
            logger.info("pilot_wa stage=inbox outcome=duplicate correlation=%s", correlation[:16])
            return "duplicate"
        logger.warning("pilot_wa stage=inbox outcome=rejected reason=event_conflict correlation=%s",
                       correlation[:16])
        return "conflict"
    if parsed["identity_conflict"]:
        return _quarantine_unresolved(parsed, config)
    bindings = []
    if recipient is None:
        for identity in parsed["identities"]:
            bindings.extend(PilotWhatsAppIdentityBinding.objects.select_related("patient", "clinic").filter(
                instance=config.instance,
                identity_digest=identity_digest(config.instance, identity),
            ).filter(Q(provenance="provider_pair") | Q(provider_number_digest__gt="")))
        bindings = list({item.pk: item for item in bindings}.values())
        patients = {item.patient_id for item in bindings}
        if len(patients) == 1 and bindings:
            patient = bindings[0].patient
            try:
                recipient = normalize_phone(patient.phone)
            except PhoneNumberError:
                recipient = None
            if recipient and not all(_binding_matches_phone(item, config.instance, recipient)
                                     for item in bindings):
                recipient = None
        if recipient is None:
            return _quarantine_unresolved(parsed, config)
    else:
        for identity in parsed["identities"]:
            bindings.extend(PilotWhatsAppIdentityBinding.objects.select_related("patient", "clinic").filter(
                instance=config.instance,
                identity_digest=identity_digest(config.instance, identity),
            ).filter(Q(provenance="provider_pair") | Q(provider_number_digest__gt="")))
        # A provider ID already bound to another patient is a conflict even if a
        # second JID field happens to look like a canonical phone.
        for item in bindings:
            try:
                mapped_phone = normalize_phone(item.patient.phone)
            except PhoneNumberError:
                return _quarantine_unresolved(parsed, config)
            if mapped_phone != recipient:
                return _quarantine_unresolved(parsed, config)
            if not _binding_matches_phone(item, config.instance, recipient):
                return _quarantine_unresolved(parsed, config)
    if text is None and parsed.get("media") is None:
        return "ignored"
    plain_decision = _plain_consent_decision(text)
    if plain_decision:
        # CONFIRMO/RECUSO can identify P0; CONFIRMO can also identify P9.
        # Session stage and a unique, provider-linked invite disambiguate them.
        invites = _untagged_consent_invites(config.instance, recipient, plain_decision, occurred)
    else:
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
    if len(invites) > 1:
        logger.warning("pilot_wa stage=invite_match outcome=quarantined reason=ambiguous_active_invites")
        return _quarantine_unresolved(parsed, config, provenance="ambiguous_active_recipient")
    if bindings:
        if len(invites) > 1:
            logger.warning("pilot_wa stage=invite_match outcome=quarantined reason=ambiguous_active_invites")
            return _quarantine_unresolved(parsed, config)
        binding_scopes = {(item.patient_id, item.clinic_id) for item in bindings}
        invites = [item for item in invites
                   if (item.session.consultation.patient_id,
                       item.session.consultation.clinic_id) in binding_scopes]
    candidates = [item for item in invites if _recipient_matches(item, recipient)]
    logger.info("pilot_wa stage=invite_match candidates=%s identity_bindings=%s recipient_matches=%s",
                len(invites), len(bindings), len(candidates))
    invite = candidates[0] if len(candidates) == 1 else None
    if invite and invite.active and not ai_session_gate.recipient_route_is_unique(invite):
        logger.warning("pilot_wa stage=invite_match outcome=quarantined reason=ambiguous_active_recipient")
        return _quarantine_unresolved(parsed, config, provenance="ambiguous_active_recipient")
    if invite is None:
        logger.warning("pilot_wa stage=invite_match outcome=rejected plain_consent=%s",
                       bool(plain_decision))
    else:
        logger.info("pilot_wa stage=invite_match outcome=matched")
    first_started = (invite.delivery_attempts.order_by("started_at").values_list("started_at", flat=True).first()
                     if invite else None)
    first_started = first_started or (invite.started_at if invite else None)
    if invite is None:
        if parsed["recipient"] is None or bindings:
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
               and _has_trusted_identity_evidence(item)
               and _binding_matches_phone(item, config.instance, recipient)
               for item in bindings)
    )
    for identity in parsed["identities"]:
        if identity.kind != "lid":
            continue
        provider_pair = any(item.kind == "pn" and item.phone == recipient
                            for item in parsed["identities"])
        if not provider_pair:
            continue
        binding = PilotWhatsAppIdentityBinding.objects.select_for_update().filter(
            instance=config.instance, clinic_id=clinic_id,
            identity_digest=identity_digest(config.instance, identity),
            provenance="provider_pair",
        ).first()
        if binding and (binding.patient_id != patient_id or binding.identity_kind != "lid"):
            return _quarantine_unresolved(parsed, config)
    media = parsed.get("media")
    if media is None:
        content = {"kind": "text", "text": text}
    elif media["kind"] == "audio":
        content = {"kind": "audio", "media": {"reference": event_version,
                                                    **{key: value for key, value in media.items() if key != "kind"}}}
    else:
        content = {"kind": media["kind"],
                   "media": {"reference": event_version, **{key: media[key]
                              for key in ("mime_type", "filename", "size_bytes")},
                             "width": media.get("width"), "height": media.get("height"),
                             "page_count": media.get("pageCount")},
                   "caption": media["caption"]}
    event = validate({
        "contract_version": "channel.v1", "operation": "message_received",
        "request_id": f"wa-{event_version}", "session_id": invite.session_id, "expected_revision": None,
        "data": {
            "origin": "whatsapp_evolution", "instance_id": invite.instance,
            "participant_ref": f"pilot-{invite.pk}", "provider_message_id": provider_id,
            "event_version": event_version, "occurred_at": occurred.isoformat(),
            "received_at": timezone.now().isoformat(), "direction": "inbound",
            "content": content,
        },
    })
    identity = event_identity(event)
    known, created = PilotWhatsAppIncoming.objects.get_or_create(
        identity=identity, defaults={"invite": invite, "event_version": event_version,
                                    "correlation_digest": correlation,
                                    "normalized": event, "occurred_at": occurred,
                                    "external_ai_identity_verified": identity_verified,
                                    "state": "media_pending" if parsed.get("media") is not None else "pending"},
    )
    if not created and known.event_version != event_version:
        logger.warning("pilot_wa stage=inbox outcome=rejected reason=event_conflict correlation=%s",
                       correlation[:16])
        return "conflict"
    if not created and not known.correlation_digest:
        known.correlation_digest = correlation
        known.save(update_fields=["correlation_digest"])
    if created:
        if parsed.get("media") is not None:
            if (parsed["media"].get("kind") in {"image", "pdf"}
                    and invite.session.state == "awaiting_confirmation"
                    and invite.session.current_question == "P9"):
                interview.reopen_for_document_intake(
                    invite.session_id, actor=invite.operator, channel_incoming=known,
                )
            from .conversation_media import queue_incoming_media_download
            queue_incoming_media_download(known.pk, provider_message=parsed.get("provider_message"))
            # Acknowledge receipt independently from download/OCR completion.
            # The idempotency key coalesces consecutive media in the same
            # revision into one short status message instead of four replies.
            current_session = InterviewSession.objects.get(pk=invite.session_id)
            if current_session.state in {"in_progress", "awaiting_confirmation"} and current_session.current_question:
                _queue_outbound(
                    invite, interview.progress(current_session.pk, actor=invite.operator), kind="status",
                    text=("Recebi seu anexo. O processamento ocorre em segundo plano; "
                          "você pode continuar a entrevista."),
                )
        PilotWhatsAppOperationalEvent.objects.create(
            consultation_id=invite.session.consultation_id, kind="inbound_received",
        )
        logger.info("pilot_wa stage=inbox outcome=recorded correlation=%s", correlation[:16])
        return "recorded"
    logger.info("pilot_wa stage=inbox outcome=duplicate correlation=%s", correlation[:16])
    return "duplicate"


@transaction.atomic
def _quarantine_unresolved(parsed, config, *, provenance="whatsapp_evolution_messages_upsert"):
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
        "media": parsed.get("media"),
    }
    now = timezone.now()
    event, created = PilotWhatsAppQuarantinedEvent.objects.get_or_create(
        event_digest=event_digest(config.instance, parsed["provider_id"]),
        defaults={"instance": config.instance, "provenance": provenance,
                  "encrypted_payload": encrypt_payload(payload),
                  "received_at": now, "expires_at": now + timedelta(hours=24)},
    )
    if created:
        logger.warning("pilot_wa stage=identity_quarantine outcome=stored reason=sender_unresolved correlation=%s",
                       event.event_digest[:16])
    else:
        logger.info("pilot_wa stage=identity_quarantine outcome=duplicate state=%s correlation=%s",
                    event.state, event.event_digest[:16])
    return "quarantined" if created else "duplicate"


def expire_quarantined_events():
    """Erase expired sensitive payloads while retaining protected audit metadata."""
    now = timezone.now()
    expired = PilotWhatsAppQuarantinedEvent.objects.filter(
        expires_at__lte=now,
    ).exclude(encrypted_payload="")
    count = expired.count()
    expired.update(encrypted_payload="")
    PilotWhatsAppQuarantinedEvent.objects.filter(
        expires_at__lte=now, state="pending",
    ).update(state="expired")
    return count


def reprocess_routable_quarantined_events(config, *, limit=50):
    """Retry authenticated quarantined events when a formerly ambiguous route clears."""
    if not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError("invalid quarantine batch size")
    event_ids = list(PilotWhatsAppQuarantinedEvent.objects.filter(
        instance=config.instance, state="pending", expires_at__gt=timezone.now(),
        provenance="ambiguous_active_recipient",
    ).order_by("pk").values_list("pk", flat=True)[:limit])
    reprocessed = 0
    for event_id in event_ids:
        event = PilotWhatsAppQuarantinedEvent.objects.filter(
            pk=event_id, state="pending", expires_at__gt=timezone.now(),
            provenance="ambiguous_active_recipient",
        ).first()
        if event is None or not event.encrypted_payload:
            continue
        try:
            saved = decrypt_payload(event.encrypted_payload)
            key = saved["key"]
            provider_id = saved["provider_id"]
            occurred = datetime.fromisoformat(saved["occurred_at"])
            text = saved.get("text")
            rebuilt_key = dict(key)
            rebuilt_key.update({"id": provider_id, "fromMe": False})
            raw = json.dumps({
                "event": "messages.upsert", "instance": config.instance,
                "data": {"key": rebuilt_key,
                         "message": ({"conversation": text} if text is not None else
                                     {"audioMessage": {"mimetype": saved["media"]["mime_type"],
                                                        "seconds": saved["media"].get("duration_seconds"),
                                                        "fileLength": saved["media"].get("size_bytes"),
                                                        "ptt": saved["media"].get("voice_note", False)}}
                                     if saved.get("media") else {}),
                         "messageTimestamp": int(occurred.timestamp())},
            }, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        except (KeyError, TypeError, ValueError, AttributeError):
            logger.warning("pilot_wa stage=identity_quarantine outcome=deferred reason=invalid_preserved_event")
            continue
        try:
            receive_webhook(raw, config)
        except (ChannelError, PilotContractError):
            logger.warning("pilot_wa stage=identity_quarantine outcome=deferred reason=invalid_preserved_event")
            continue
        if not PilotWhatsAppIncoming.objects.filter(correlation_digest=event.event_digest).exists():
            continue
        updated = PilotWhatsAppQuarantinedEvent.objects.filter(
            pk=event_id, state="pending", expires_at__gt=timezone.now(),
            provenance="ambiguous_active_recipient",
        ).update(state="reprocessed", processed_at=timezone.now())
        if updated:
            reprocessed += 1
            logger.info("pilot_wa stage=identity_quarantine outcome=route_reconciled correlation=%s",
                        event.event_digest[:16])
    return reprocessed


@transaction.atomic
def _claim(invite_id, config):
    invite = PilotWhatsAppInvite.objects.select_for_update().select_related(
        "operator", "session__consultation__patient", "session__consultation__doctor",
        "session__consultation__clinic",
    ).filter(
        pk=invite_id, instance=config.instance, state="pending", active=True, available_at__lte=timezone.now(),
        session__consultation__appointment_status=Consultation.APPOINTMENT_SCHEDULED,
    ).exclude(session__consultation__status=Consultation.STATUS_CANCELLED).first()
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
    if not ai_session_gate.recipient_route_is_unique(invite):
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
              status_code=None, error_category="", stage="send", provider_identity_result="",
              provider_identities=()):
    invite = PilotWhatsAppInvite.objects.select_for_update().select_related("operator").get(pk=invite_id)
    if invite.state != "sending":
        return
    if state == "accepted" and provider_identities:
        if not _bind_invitation_provider_identities(invite, provider_identities):
            # The provider accepted the outbound, so retain that receipt. Only
            # the identity mapping is withheld and subsequent inbound events
            # remain quarantined until their identity is unambiguous.
            provider_identity_result = "provider_identity_conflict"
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


def _bind_invitation_provider_identities(invite, identities):
    """Persist only Evolution-supplied PN/LID pairs anchored to the exact invite phone."""
    consultation = invite.session.consultation
    try:
        recipient = normalize_phone(invite.recipient)
        patient_phone = normalize_phone(consultation.patient.phone)
    except PhoneNumberError:
        return False
    if recipient != patient_phone:
        return False
    exact_pns = [item for item in identities
                 if item.kind == "pn" and item.phone == recipient]
    if len({identity_digest(invite.instance, item) for item in exact_pns}) != 1:
        return False
    # LIDs are trustworthy only when returned alongside the exact canonical PN
    # for this outbound, never by digit repair, invite code, or text similarity.
    pair = {identity_digest(invite.instance, item): item for item in exact_pns}
    if exact_pns:
        pair.update({identity_digest(invite.instance, item): item
                     for item in identities if item.kind == "lid"})
    if not pair:
        return False
    for digest, identity in pair.items():
        binding = PilotWhatsAppIdentityBinding.objects.select_for_update().filter(
            instance=invite.instance, clinic_id=consultation.clinic_id,
            identity_digest=digest,
        ).first()
        if binding and (binding.patient_id != consultation.patient_id
                        or binding.identity_kind != identity.kind):
            return False
    for digest, identity in pair.items():
        try:
            with transaction.atomic():
                PilotWhatsAppIdentityBinding.objects.get_or_create(
                    instance=invite.instance, clinic_id=consultation.clinic_id,
                    identity_digest=digest,
                    defaults={"patient_id": consultation.patient_id, "identity_kind": identity.kind,
                              "provenance": "provider_pair"},
                )
        except IntegrityError:
            existing = PilotWhatsAppIdentityBinding.objects.filter(
                instance=invite.instance, clinic_id=consultation.clinic_id,
                identity_digest=digest, provenance="provider_pair",
            ).first()
            if not existing or existing.patient_id != consultation.patient_id:
                return False
    return True


@transaction.atomic
def _bind_provider_number_lookup(invite_id, identity, config):
    """Store an exact Evolution number lookup as an instance/clinic scoped HMAC."""
    invite = PilotWhatsAppInvite.objects.select_for_update().select_related(
        "session__consultation__patient",
    ).filter(pk=invite_id, instance=config.instance).first()
    if invite is None:
        return None
    consultation = invite.session.consultation
    try:
        recipient = normalize_phone(invite.recipient)
        patient_phone = normalize_phone(consultation.patient.phone)
    except PhoneNumberError:
        return None
    if (recipient != patient_phone or identity.kind not in {"pn", "lid"}
            or (identity.phone is not None and identity.phone != recipient)):
        return None
    digest = identity_digest(invite.instance, identity)
    number_digest = provider_number_digest(invite.instance, recipient)
    binding = PilotWhatsAppIdentityBinding.objects.select_for_update().filter(
        instance=invite.instance, clinic_id=consultation.clinic_id, identity_digest=digest,
    ).first()
    if binding:
        if (binding.patient_id != consultation.patient_id or binding.identity_kind != identity.kind
                or (binding.provider_number_digest and binding.provider_number_digest != number_digest)):
            return None
        if binding.provider_number_digest != number_digest or binding.provider_number_verified_at is None:
            binding.provider_number_digest = number_digest
            binding.provider_number_verified_at = timezone.now()
            binding.save(update_fields=["provider_number_digest", "provider_number_verified_at"])
        return binding
    try:
        with transaction.atomic():
            return PilotWhatsAppIdentityBinding.objects.create(
                instance=invite.instance, clinic_id=consultation.clinic_id,
                patient_id=consultation.patient_id, identity_kind=identity.kind,
                identity_digest=digest, provenance="provider_number_lookup",
                provider_number_digest=number_digest, provider_number_verified_at=timezone.now(),
            )
    except IntegrityError:
        binding = PilotWhatsAppIdentityBinding.objects.filter(
            instance=invite.instance, clinic_id=consultation.clinic_id, identity_digest=digest,
        ).first()
        if (binding and binding.patient_id == consultation.patient_id
                and binding.identity_kind == identity.kind
                and binding.provider_number_digest == number_digest
                and binding.provider_number_verified_at is not None):
            return binding
        return None


@transaction.atomic
def _reprocess_provider_resolved_quarantine(binding, config):
    """Replay only preserved CONFIRMO events whose exact JID now has provider proof."""
    if binding.instance != config.instance or not _has_trusted_identity_evidence(binding):
        return 0
    now = timezone.now()
    events = PilotWhatsAppQuarantinedEvent.objects.select_for_update().filter(
        instance=config.instance, state="pending", expires_at__gt=now,
    ).order_by("pk")
    processed = 0
    for quarantined in events:
        try:
            saved = decrypt_payload(quarantined.encrypted_payload)
            key = saved.get("key")
            identities = identities_from_key(key)
            provider_id = saved.get("provider_id")
            occurred = datetime.fromisoformat(saved.get("occurred_at", ""))
            text = saved.get("text")
        except (AttributeError, TypeError, ValueError):
            continue
        if (_plain_consent_decision(text) != "CONFIRMO"
                or not valid_message_id(provider_id)
                or not any(identity_digest(config.instance, item) == binding.identity_digest
                           for item in identities)):
            continue
        rebuilt_key = dict(key)
        rebuilt_key.update({"id": provider_id, "fromMe": False})
        raw = json.dumps({
            "event": "messages.upsert", "instance": config.instance,
            "data": {"key": rebuilt_key, "message": {"conversation": text},
                     "messageTimestamp": int(occurred.timestamp())},
        }, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        result = receive_webhook(raw, config)
        if result not in {"recorded", "duplicate"}:
            continue
        quarantined.state = "reprocessed"
        quarantined.verified_binding = binding
        quarantined.processed_at = timezone.now()
        quarantined.save(update_fields=["state", "verified_binding", "processed_at"])
        processed += 1
        logger.info("pilot_wa stage=identity_quarantine outcome=provider_verified_reprocess correlation=%s",
                    quarantined.event_digest[:16])
    return processed


def resolve_existing_invite_identity(invite_id, client):
    """Verify an existing invite with Evolution and replay matching consent only."""
    invite = PilotWhatsAppInvite.objects.select_related("session__consultation__patient").filter(
        pk=invite_id, instance=client.config.instance,
    ).first()
    if invite is None:
        raise ChannelError("invite_not_found")
    identity = client.resolve_whatsapp_number(invite.recipient)
    binding = _bind_provider_number_lookup(invite.pk, identity, client.config)
    if binding is None:
        raise ChannelError("provider_identity_conflict")
    replayed = _reprocess_provider_resolved_quarantine(binding, client.config)
    return {"binding": binding, "reprocessed": replayed}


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
        resolved_identity = client.resolve_whatsapp_number(invite.recipient)
    except TransportError as error:
        result = "failed" if error.status in (401, 403, 404) else "retry"
        _finalize(invite.pk, result, failure=error.code, attempt_id=attempt.pk,
                  status_code=error.status, error_category=error.category, stage=error.stage)
        return
    binding = _bind_provider_number_lookup(invite.pk, resolved_identity, client.config)
    if binding is None:
        _finalize(invite.pk, "failed", failure="identity_binding_conflict", attempt_id=attempt.pk,
                  error_category="identity_binding_conflict", stage="identity_lookup")
        return
    try:
        receipt = client.send_invite(invite.recipient, _invitation_message(invite))
    except TransportError as error:
        # POST errors are uncertain unless authentication/routing proves the
        # provider rejected the request before delivery. HTTP 400 stays uncertain.
        result = "failed" if error.status in (401, 403, 404) else "uncertain"
        _finalize(invite.pk, result, failure=error.code, attempt_id=attempt.pk,
                  status_code=error.status, error_category=error.category, stage=error.stage)
        _reprocess_provider_resolved_quarantine(binding, client.config)
    else:
        receipt_verified = (not isinstance(receipt, SendReceipt) or receipt.recipient_verified
                            or _receipt_matches_provider_binding(invite, receipt))
        if not receipt_verified:
            _finalize(invite.pk, "uncertain", message_id=receipt.message_id,
                      failure="provider_recipient_unverified", attempt_id=attempt.pk,
                      error_category="provider_recipient_unverified", stage="send",
                      provider_identity_result=receipt.recipient_identity)
            _reprocess_provider_resolved_quarantine(binding, client.config)
            return
        message_id = receipt.message_id if isinstance(receipt, SendReceipt) else receipt
        identity_result = (receipt.recipient_identity if receipt.recipient_verified
                           else "provider_lookup_match") if isinstance(receipt, SendReceipt) else ""
        _finalize(invite.pk, "accepted", message_id=message_id, attempt_id=attempt.pk,
                  error_category="accepted", stage="send",
                  provider_identity_result=identity_result,
                  provider_identities=(receipt.provider_identities
                                       if isinstance(receipt, SendReceipt) and receipt.recipient_verified else ()))
        _reprocess_provider_resolved_quarantine(binding, client.config)


def _semantic_reply_candidate(reply_id):
    """Run inference outside the transaction; its context is rechecked under lock."""
    try:
        reply = PilotWhatsAppIncoming.objects.select_related("invite").filter(pk=reply_id, state="pending").first()
        if reply is None:
            return None
        invite = reply.invite
        session = InterviewSession.objects.filter(pk=invite.session_id).first()
        if (session is None or invite.state != "accepted"
                or (session.state != "in_progress" and not (
                    session.state == "awaiting_confirmation" and session.current_question == "P9"))
                or session.current_question not in {f"P{i}" for i in range(1, 10)}
                or session.question_state not in {"not_presented", "awaiting_answer", "awaiting_clarification"}):
            return None
        prompt = invite.outbound_messages.filter(question_id=session.current_question).exclude(kind="status").order_by(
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
        if (_plain_consent_decision(text) or command in interview.STOP_PHRASES
                or command in UNKNOWN_ANSWERS or command in DECLINE_ANSWERS
                or command.startswith("corrigir ")):
            return None
        if session.current_question == "P9":
            # The model may route a natural correction to one existing stage;
            # the domain will reopen that stage and validate its evidence.
            correction = conversational_ai.interpret_recap_correction(
                text, recap=prompt.text, field_catalog=interview.semantic_catalog(session),
                previous_answers={key: dict(value.get("fields", {}))
                                  for key, value in session.answers.items() if key in {f"P{i}" for i in range(1, 9)}},
            )
            if correction is None:
                return None
            return {
                "session_id": session.pk, "revision": session.revision, "question_id": "P9",
                "answer_digest": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                "recap_version": session.recap_version, "correction_question_id": correction.question_id,
                "correction_classification": correction.classification, "fields": correction.fields,
                "evidence": correction.evidence, "provider": correction.provider, "model": correction.model,
                "latency_ms": correction.latency_ms, "gate_event_id": gate_event_id,
                "presentation_outbound_id": prompt.pk if recover_presentation else None,
            }
        question = session.script["questions"][int(session.current_question[1:])]
        previous = interview._partial_evidence(session)
        history = interview.semantic_history(session, since=gate_event.created_at if gate_event_id else None,
                                             verified_channel_only=gate_event_id is not None)[-8:]
        prompts = session.events.filter(
            kind="response_evaluated", question_id=session.current_question,
        )
        if gate_event_id is not None:
            # Partial fields can carry values accumulated before the grant.
            previous = None
            prompts = prompts.filter(recorded_at__gte=gate_event.created_at,
                                     channel_incoming__external_ai_identity_verified=True)
        previous_fields = previous.data.get("fields", {}) if previous else {}
        previous_answers = [{"question_id": item["question_id"], "text": item["text"],
                             **({"origin": item["origin"]} if item.get("origin") else {})}
                            for item in history]
        prompt_history = list(prompts.order_by("-pk").values_list("data", flat=True)[:2])
        prompt_history = [item.get("prompt", "") for item in reversed(prompt_history) if item.get("prompt")]
        catalog = interview.semantic_catalog(session)
        memory = interview.semantic_memory(session, since=gate_event.created_at if gate_event_id else None,
                                           verified_channel_only=gate_event_id is not None)
        # Provider context contains no database identifiers.
        memory = {key: {name: item[name] for name in ("status", "value") if name in item}
                  | ({"alternative": item["alternative"]["value"]} if "alternative" in item else {})
                  for key, item in memory.items()}
        from . import conversation_media
        native_sources = []
        if ai_session_gate.external_provider_selected():
            media_rows = conversation_media.PilotConversationMedia.objects.filter(
                incoming__invite__session=session, incoming__occurred_at__lte=reply.occurred_at,
                state="succeeded", kind__in=("image", "pdf"),
            ).select_related("incoming").order_by("-incoming_id")[:6]
            native_sources = [conversation_media.ai_v1_media_source(media)
                              for media in reversed(list(media_rows))]
        interpretation = conversational_ai.interpret_answer(
            question, text, previous_fields=previous_fields, previous_prompts=prompt_history,
            previous_answers=previous_answers,
            field_catalog=catalog | {key: question["question_id"] for key in question["allowed_fields"]},
            memory=memory, sources=native_sources,
            document_activity=interview._document_activity(session) if session.current_question == "P7" else None,
            consultation_id=session.consultation_id,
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
            "clarification": interpretation.clarification,
            "clarification_field": interpretation.clarification_field, "provider": interpretation.provider,
            "model": interpretation.model, "latency_ms": interpretation.latency_ms,
            "gate_event_id": gate_event_id,
            "presentation_outbound_id": prompt.pk if recover_presentation else None,
        }
    except conversational_ai.InterpretationError as error:
        # A model/provider failure is not evidence that the patient was unclear.
        # Keep the authenticated inbox event pending so the same turn can be
        # retried in order; never route it through E5 as a fake misunderstanding.
        retry_after = _semantic_provider_retry_seconds(reply.semantic_attempts, error.retry_after)
        logger.warning("pilot_wa stage=semantic_interpretation outcome=deferred reason=%s retry_after_s=%s",
                       str(error), retry_after)
        return {"_provider_retry_seconds": retry_after, "_provider_error_code": error.code,
                "_retry_after": error.retry_after}
    except (KeyError, TypeError, ValueError):
        logger.warning("pilot_wa stage=semantic_interpretation outcome=fallback reason=invalid_context")
    except Exception:  # Never log exception bodies; preserve the original turn for retry.
        retry_after = _semantic_provider_retry_seconds(reply.semantic_attempts, None)
        logger.warning("pilot_wa stage=semantic_interpretation outcome=deferred reason=provider_failure "
                       "retry_after_s=%s", retry_after)
        return {"_provider_retry_seconds": retry_after}
    return None


def _carry_unchanged_recap_fields(session, question_id, fields, evidence, *, since=None):
    """Keep accepted facts from a stage when a recap correction changes one field."""
    history = interview.semantic_history(session, since=since, verified_channel_only=since is not None)
    turn_for_event = {item["event_id"]: f"prior_{index + 1}" for index, item in enumerate(history)}
    memory = interview.semantic_memory(session, since=since, verified_channel_only=since is not None)
    catalog = interview.semantic_catalog(session)
    result_fields, result_evidence = dict(fields), dict(evidence)
    for key, stage in catalog.items():
        if stage != question_id or key in result_fields:
            continue
        item = memory.get(key, {})
        if item.get("status") not in {"known", "negated"} or item.get("source_event_id") not in turn_for_event:
            continue
        source = next((entry for entry in history if entry["event_id"] == item["source_event_id"]), None)
        if source is None:
            continue
        value = item.get("value", "")
        event = InterviewEvent.objects.filter(pk=source["event_id"], session=session).first()
        if event is None:
            continue
        anchors = [anchor["quote"] for anchor in event.data.get("interpreter", {}).get("anchors", [])
                   if anchor.get("field") == key and anchor.get("source") == "this_response"]
        quote = next((candidate for candidate in anchors if candidate in source["text"]), None)
        if quote is None and value and value in source["text"]:
            quote = value
        if quote is None and source["text"] and len(source["text"]) <= 300:
            quote = source["text"]
        if not quote:
            continue
        result_fields[key] = value
        result_evidence[key] = [{"turn": turn_for_event[source["event_id"]], "quote": quote}]
    return result_fields, result_evidence


def _semantic_provider_retry_seconds(attempts, retry_after):
    """Small bounded backoff for provider failures; unrelated to model/vendor quota policy."""
    backoff = min(30 * (2 ** min(max(int(attempts or 0), 0), 3)), 240)
    if type(retry_after) in {int, float} and 0 <= retry_after <= 60:
        backoff = max(backoff, int(retry_after))
    return backoff


def apply_reply(reply_id):
    reply_order = PilotWhatsAppIncoming.objects.filter(pk=reply_id).values(
        "invite_id", "occurred_at", "pk",
    ).first()
    if reply_order is None:
        return None
    # Images and PDFs are durable evidence jobs, not answers in the conversational
    # sequence. They must not hold a later text turn behind OCR or document
    # interpretation. Keep the barrier for text and audio, whose semantic order
    # still controls E3.
    earlier_pending = PilotWhatsAppIncoming.objects.filter(
        invite_id=reply_order["invite_id"],
    ).filter(
        Q(occurred_at__lt=reply_order["occurred_at"])
        | Q(occurred_at=reply_order["occurred_at"], pk__lt=reply_order["pk"])
    ).filter(
        Q(state="pending")
        | (Q(state="media_pending") & (Q(private_media__isnull=True) | Q(private_media__kind="audio")))
        | Q(state="media_processed", private_media__isnull=True)
        | (Q(state="media_processed", private_media__kind="audio") & (
            Q(semantic_work__state__in=("queued", "processing", "retrying", "needs_attention"))
            | Q(private_media__state="succeeded", semantic_work__isnull=True)
        ))
    ).exists()
    if earlier_pending:
        logger.info("pilot_wa stage=inbox_worker outcome=deferred reason=earlier_reply_pending")
        return None
    from . import conversational_pipeline

    reply = PilotWhatsAppIncoming.objects.select_related("invite__session").filter(
        pk=reply_id, state="pending",
    ).first()
    if reply is None:
        return None
    session = reply.invite.session
    use_semantic = bool(
        session.current_question in {f"P{i}" for i in range(1, 10)}
        and not _plain_consent_decision(reply.normalized.get("data", {}).get("content", {}).get("text", ""))
    )
    semantic_work = semantic_attempt = None
    candidate = None
    if use_semantic:
        semantic_work = conversational_pipeline.ensure_work(reply.pk)
        if reply.semantic_retry_at and reply.semantic_retry_at <= timezone.now():
            PilotSemanticWork.objects.filter(pk=semantic_work.pk, state="retrying").update(
                available_at=timezone.now(),
            )
        claim = conversational_pipeline.claim(semantic_work.pk)
        if claim is not None:
            semantic_work, semantic_attempt = claim
            candidate = _semantic_reply_candidate(reply_id)
            if isinstance(candidate, dict) and "_provider_retry_seconds" in candidate:
                code = candidate.get("_provider_error_code", "provider_unavailable")
                retryable = code in conversational_pipeline.RETRYABLE
                work = conversational_pipeline.finish_attempt(
                    semantic_attempt.pk, state="retrying" if retryable else "failed", failure_code=code,
                    retry_after=candidate.get("_retry_after"), terminal=not retryable,
                )
                latest = PilotWhatsAppIncoming.objects.filter(pk=reply_id, state="pending").first()
                if latest and retryable:
                    PilotWhatsAppIncoming.objects.filter(pk=reply_id).update(
                        semantic_attempts=min(latest.semantic_attempts + 1, 32767),
                        semantic_retry_at=work.available_at,
                    )
                elif latest:
                    PilotWhatsAppIncoming.objects.filter(pk=reply_id).update(semantic_retry_at=None)
                return None
        else:
            semantic_work.refresh_from_db()
            if semantic_work.state in {"processing", "retrying", "needs_attention"}:
                return None
            # A completed no-fields or blocked semantic outcome is not retried
            # forever; E5 still gets its ordinary deterministic opportunity.
            if semantic_work.state == "applied":
                return None
    try:
        with transaction.atomic():
            result = _apply_reply_locked(reply_id, candidate)
            if semantic_work is not None and semantic_attempt is not None:
                current = PilotWhatsAppIncoming.objects.select_for_update().filter(pk=reply_id).first()
                if current and current.state == "applied":
                    if candidate is None or not candidate.get("fields"):
                        conversational_pipeline.finish_attempt(
                            semantic_attempt.pk, state="no_fields", failure_code="no_semantic_fields",
                            result=candidate,
                            provider_id=candidate.get("provider", "") if candidate else "",
                            model_id=candidate.get("model", "") if candidate else "",
                            latency_ms=candidate.get("latency_ms") if candidate else None,
                        )
                        PilotSemanticWork.objects.filter(pk=semantic_work.pk).update(
                            state="applied", failure_code="", lease_until=None, completed_at=timezone.now(),
                        )
                    else:
                        conversational_pipeline.finish_attempt(
                            semantic_attempt.pk, state="applied", result=candidate,
                            provider_id=candidate.get("provider", ""), model_id=candidate.get("model", ""),
                            latency_ms=candidate.get("latency_ms"),
                        )
                elif current and current.state in {"stale", "rejected", "ignored"}:
                    conversational_pipeline.finish_attempt(
                        semantic_attempt.pk, state="obsolete", failure_code="source_no_longer_applicable",
                    )
                else:
                    conversational_pipeline.finish_attempt(
                        semantic_attempt.pk, state="no_fields", failure_code="deterministic_fallback_or_no_fields",
                    )
    except Exception:
        # Leave the leased work recoverable. Do not convert infrastructure or
        # transaction failures into a patient-facing comprehension failure.
        raise
    return result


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
    plain_decision = _plain_consent_decision(text)
    session = InterviewSession.objects.select_for_update().select_related("consultation").get(pk=invite.session_id)
    if (session.consultation.appointment_status != Consultation.APPOINTMENT_SCHEDULED
            or session.consultation.status == Consultation.STATUS_CANCELLED
            or session.state == "cancelled"):
        reply.state = "stale"
        reply.save(update_fields=["state"])
        return
    if invite.active and not ai_session_gate.recipient_route_is_unique(invite):
        logger.warning("pilot_wa stage=inbox_worker outcome=deferred reason=ambiguous_active_recipient")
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
            invite.instance, normalize_recipient(invite.recipient), plain_decision, reply.occurred_at,
        ) == [invite]
    )
    can_reconcile_late_reply = (plain_p0 and invite.state in {"uncertain", "pending"}
                                and session.state == "created")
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
    if plain_decision and session.current_question == "P0":
        decision = "ACEITO" if plain_decision == "CONFIRMO" else "RECUSO"
        if (session.state != "awaiting_acceptance" or not plain_p0):
            reply.state = "recorded"
            reply.save(update_fields=["state"])
            PilotWhatsAppOperationalEvent.objects.create(
                consultation_id=session.consultation_id, kind="inbound_attention",
            )
            logger.warning("pilot_wa stage=consent outcome=blocked reason=not_unique_p0_invite")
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
    latest_prompt = invite.outbound_messages.filter(state="accepted").exclude(kind="status").order_by(
        "-revision", "-pk",
    ).first()
    sent_at = latest_prompt.started_at.replace(microsecond=0) if latest_prompt and latest_prompt.started_at else None
    if ((last and (reply.occurred_at, reply.pk) < (last.occurred_at, last.pk))
            or (sent_at and reply.occurred_at < sent_at)):
        reply.state = "stale"
        reply.save(update_fields=["state"])
        return
    latest_prompt = invite.outbound_messages.filter(question_id=session.current_question).exclude(
        kind="status",
    ).order_by(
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
        answered_question_id = session.current_question
        if session.current_question == "P9":
            natural_correction = bool(
                semantic_candidate
                and semantic_candidate.get("question_id") == "P9"
                and semantic_candidate.get("correction_classification") == "correction"
                and semantic_candidate.get("session_id") == session.pk
                and semantic_candidate.get("revision") == initial_revision
                and semantic_candidate.get("recap_version") == session.recap_version
                and semantic_candidate.get("answer_digest") == hashlib.sha256(text.encode("utf-8")).hexdigest()
                and (semantic_candidate.get("presentation_outbound_id") is None
                     or semantic_candidate.get("presentation_outbound_id") == observed_presentation_id)
            )
            if natural_correction:
                correction_fields, correction_evidence = _carry_unchanged_recap_fields(
                    session, semantic_candidate["correction_question_id"],
                    semantic_candidate["fields"], semantic_candidate["evidence"],
                    since=gate_event.created_at if gate_event else None,
                )
                progress = interview.request_correction(
                    session.pk, actor=invite.operator, expected_revision=session.revision,
                    question_id=semantic_candidate["correction_question_id"], source_text=text,
                    channel_incoming=reply,
                )
                correction_result = {
                    "session_id": session.pk, "revision": progress.revision,
                    "question_id": semantic_candidate["correction_question_id"],
                    "answer_digest": semantic_candidate["answer_digest"],
                    "classification": "sufficient", "fields": correction_fields,
                    "evidence": correction_evidence, "clarification": None, "clarification_field": None,
                    "provider": semantic_candidate["provider"], "model": semantic_candidate["model"],
                    "latency_ms": semantic_candidate["latency_ms"],
                }
                evaluated = interview.evaluate_response(
                    session.pk, actor=invite.operator, expected_revision=progress.revision,
                    question_id=semantic_candidate["correction_question_id"], source_text=text,
                    channel_incoming=reply, semantic_result=correction_result,
                    semantic_history_since=gate_event.created_at if gate_event else None,
                    allow_semantic_correction=True,
                )
                progress = evaluated.progress
                kind = "clarification" if evaluated.prompt_kind == "clarification" else "decision" if evaluated.prompt_kind == "decision" else "question"
                override = evaluated.prompt
            else:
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
                    "clarification_field",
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
            # One acknowledgement accompanies the next real question when the
            # patient closes a batch of uploads. It reports receipt separately
            # from processing and does not wait for OCR or semantic work.
            current = InterviewSession.objects.get(pk=progress.session_id)
            p7_answer = current.events.filter(kind="response", question_id="P7").order_by("-pk").first()
            p7_decision = (p7_answer.data.get("fields", {}).get("documents_decision")
                           if p7_answer else None)
            if (answered_question_id == "P7" and progress.question_id == "P8" and p7_decision == "finished"):
                receipt = interview.document_receipt_summary(session.pk)
                if receipt:
                    override = f"{receipt}\n\n{_prompt_text(current)}"
            # P8 has already been answered. Keep its answer and wait for the
            # durable media ledger to settle instead of asking it a second time.
            if (current.current_question == "P8" and "P8" in current.answers
                    and interview.documents_processing_pending(current)):
                kind = "status"
                override = ("Recebi seus anexos. O processamento continua em segundo plano; "
                            "assim que terminar, enviarei a recapitulação para você conferir.")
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
        pk=message_id, invite__instance=config.instance, invite__active=True,
        invite__state="accepted", invite__session__consultation__appointment_status=Consultation.APPOINTMENT_SCHEDULED,
        state="pending", available_at__lte=timezone.now(),
    ).first()
    if item is None:
        return None
    session = InterviewSession.objects.filter(pk=item.invite.session_id).first()
    stale = bool(session is None or session.revision != item.revision
                 or session.current_question != item.question_id)
    if (not item.invite.active or item.invite.state != "accepted" or session is None
            or stale and item.kind != "status"):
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
    receipt_verified = (not isinstance(receipt, SendReceipt) or receipt.recipient_verified
                        or _receipt_matches_provider_binding(item.invite, receipt))
    if not receipt_verified:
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
    identity_result = (receipt.recipient_identity if receipt.recipient_verified
                       else "provider_lookup_match") if isinstance(receipt, SendReceipt) else ""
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
            attempt.provider_identity_result = identity_result
            attempt.save(update_fields=["state", "stage", "error_category", "provider_identity_result", "completed_at"])
        session = InterviewSession.objects.get(pk=item.invite.session_id)
        if ((session.revision != current.revision or session.current_question != current.question_id)
                and current.kind != "status"):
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
    from .conversational_pipeline import recover_expired_leases

    recover_expired_leases()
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
    reprocess_routable_quarantined_events(client.config)
    pending = PilotWhatsAppIncoming.objects.filter(
        invite__instance=instance, invite__state__in=("accepted", "uncertain", "pending"), state="pending",
    ).filter(Q(semantic_retry_at__isnull=True) | Q(semantic_retry_at__lte=timezone.now())).order_by(
        "occurred_at", "pk",
    ).values_list("pk", flat=True)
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
