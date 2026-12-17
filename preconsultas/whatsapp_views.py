"""One bounded JSON endpoint on the isolated pilot network."""
import json
import logging
from datetime import timedelta
from secrets import compare_digest

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .pilot_contracts import PilotContractError
from .whatsapp import ChannelError, MAX_WEBHOOK_BYTES, receive_webhook
from .whatsapp_evolution import EvolutionClient, EvolutionConfig
from .models import (Consultation, InterviewSession, PilotWhatsAppInvite,
                     PilotWhatsAppOperationalEvent, PilotWhatsAppIdentityProof,
                     PilotWhatsAppQuarantinedEvent, PilotWhatsAppOutbound,
                     PilotWhatsAppIncoming)
from .state_engine import authorized_roles
from . import aurora_services as service
from . import whatsapp

logger = logging.getLogger(__name__)


@csrf_exempt
@require_POST
def pilot_whatsapp_webhook(request):
    config = EvolutionConfig.load()
    if config is None:
        return JsonResponse({"status": "disabled"}, status=404)
    supplied = request.headers.get(EvolutionClient.webhook_header, "")
    if not compare_digest(supplied.encode("utf-8"), config.webhook_secret.encode("ascii")):
        logger.warning("pilot_wa stage=webhook_auth outcome=rejected reason=secret_mismatch")
        return JsonResponse({"status": "unauthorized"}, status=403)
    logger.info("pilot_wa stage=webhook_auth outcome=authenticated")
    if request.content_type != "application/json":
        logger.warning("pilot_wa stage=webhook outcome=rejected reason=unsupported_type")
        return JsonResponse({"status": "unsupported_type"}, status=415)
    raw = request.read(MAX_WEBHOOK_BYTES + 1)
    if len(raw) > MAX_WEBHOOK_BYTES:
        logger.warning("pilot_wa stage=webhook outcome=rejected reason=body_too_large")
        return JsonResponse({"status": "too_large"}, status=413)
    try:
        result = receive_webhook(raw, config)
    except (ChannelError, PilotContractError):
        logger.warning("pilot_wa stage=webhook_parser outcome=rejected reason=invalid_event")
        return JsonResponse({"status": "invalid_event"}, status=400)
    # Acknowledge the persisted result. Reprocessing a conflicting ID cannot change it.
    return JsonResponse({"status": result}, status=202 if result in {"recorded", "quarantined"} else 200)


@login_required
@require_POST
def start_whatsapp_for_consultation(request, consultation_id):
    """Explicit operational action against an existing, authorized appointment."""
    config = EvolutionConfig.load()
    if config is None:
        return JsonResponse({"status": "disabled"}, status=404)
    try:
        if request.content_type != "application/json" or len(request.body) > 4096:
            return JsonResponse({"status": "invalid_request"}, status=400)
        payload = json.loads(request.body)
        if (not isinstance(payload, dict) or set(payload) != {"recipient", "confirm_send"}
                or payload.get("confirm_send") is not True):
            return JsonResponse({"status": "explicit_confirmation_required"}, status=400)
        whatsapp.start_from_consultation(
            consultation_id, actor=request.user, recipient=payload.get("recipient"), config=config,
            send_authorized=True,
        )
    except PermissionDenied:
        return JsonResponse({"status": "forbidden"}, status=403)
    except (ValueError, TypeError, ValidationError):
        return JsonResponse({"status": "invalid_request"}, status=400)
    return JsonResponse({"status": "queued"}, status=202)


@login_required
@require_POST
def recover_whatsapp_invite(request, consultation_id):
    """Human-authorized, single recovery of an uncertain invitation."""
    config = EvolutionConfig.load()
    if config is None:
        return JsonResponse({"status": "disabled"}, status=404)
    try:
        if request.content_type != "application/json" or len(request.body) > 2048:
            return JsonResponse({"status": "invalid_request"}, status=400)
        payload = json.loads(request.body)
        if payload != {"confirm_send": True}:
            return JsonResponse({"status": "explicit_confirmation_required"}, status=400)
        whatsapp.recover_uncertain_invite(
            consultation_id, actor=request.user, config=config, send_authorized=True,
        )
    except PermissionDenied:
        return JsonResponse({"status": "forbidden"}, status=403)
    except (ValueError, TypeError, ValidationError):
        return JsonResponse({"status": "recovery_not_available"}, status=409)
    return JsonResponse({"status": "recovery_queued"}, status=202)


@login_required
@require_GET
def whatsapp_operational_status(request, consultation_id):
    """Sanitized, clinic-scoped status for reception/agenda clients."""
    consultation = Consultation.objects.filter(pk=consultation_id).first()
    if consultation is None or not authorized_roles(request.user, consultation):
        return JsonResponse({"status": "not_found"}, status=404)
    session = InterviewSession.objects.filter(consultation=consultation).order_by("-pk").first()
    invite = PilotWhatsAppInvite.objects.filter(session=session).first() if session else None
    events = PilotWhatsAppOperationalEvent.objects.filter(consultation=consultation).order_by("-occurred_at", "-pk")[:20]
    allowed_states = {
        "created": "pendente", "awaiting_acceptance": "aguardando_aceite",
        "in_progress": "em_andamento", "awaiting_confirmation": "aguardando_confirmacao",
        "paused": "pausada", "completed": "concluida", "declined": "recusada", "cancelled": "cancelada",
    }
    status = allowed_states.get(session.state, "sem_pre_consulta") if session else "sem_pre_consulta"
    if session and session.state == "created" and invite:
        status = {
            "pending": "convite_na_fila", "sending": "enviando_convite", "retry": "convite_aguardando_retentativa",
            "failed": "falha_no_convite", "uncertain": "confirmar_resultado_do_convite",
            "accepted": "aguardando_aceite",
        }.get(invite.state, "pendente")
    return JsonResponse({
        "consultation": consultation.pk,
        "status": status,
        "updated_at": events[0].occurred_at.isoformat() if events else (session.created_at.isoformat() if session else None),
        "events": [{"type": event.kind, "occurred_at": event.occurred_at.isoformat()} for event in events],
    })


@login_required
@require_POST
def start_whatsapp_identity_proof(request):
    """Start a clinic-scoped voice challenge; normal CSRF middleware applies."""
    try:
        if request.content_type != "application/json" or len(request.body) > 1024:
            return JsonResponse({"status": "invalid_request"}, status=400)
        payload = json.loads(request.body)
        if not isinstance(payload, dict) or set(payload) != {"event", "patient", "clinic"}:
            return JsonResponse({"status": "invalid_request"}, status=400)
        proof_id, challenge = whatsapp.start_voice_identity_verification(
            int(payload["event"]), actor=request.user,
            patient_id=int(payload["patient"]), clinic_id=int(payload["clinic"]),
        )
        proof = PilotWhatsAppIdentityProof.objects.get(pk=proof_id)
    except PermissionDenied:
        return JsonResponse({"status": "forbidden"}, status=403)
    except (ChannelError, TypeError, ValueError, ValidationError, KeyError):
        return JsonResponse({"status": "verification_not_available"}, status=409)
    return JsonResponse({"proof": proof_id, "challenge": challenge,
                         "expires_at": proof.expires_at.isoformat(),
                         "method": "voice_call"}, status=201)


@login_required
@require_POST
def complete_whatsapp_identity_proof(request, proof_id):
    """Record the call proof; a different receptionist must review it to replay."""
    try:
        if request.content_type != "application/json" or len(request.body) > 2048:
            return JsonResponse({"status": "invalid_request"}, status=400)
        payload = json.loads(request.body)
        if not isinstance(payload, dict) or set(payload) != {
                "challenge", "call_reference", "evidence_sha256"}:
            return JsonResponse({"status": "invalid_request"}, status=400)
        result = whatsapp.complete_voice_identity_verification(
            proof_id, actor=request.user, challenge=payload["challenge"],
            call_reference=payload["call_reference"],
            evidence_sha256=payload["evidence_sha256"],
        )
    except PermissionDenied:
        return JsonResponse({"status": "forbidden"}, status=403)
    except (ChannelError, TypeError, ValueError, ValidationError, KeyError):
        return JsonResponse({"status": "verification_not_completed"}, status=409)
    return JsonResponse({"status": result,
                         "replay": "awaiting_review",
                         "single_operator_review": whatsapp.single_operator_identity_proof_enabled()},
                        status=202)


@login_required
@require_POST
def review_whatsapp_identity_proof(request, proof_id):
    """Independent evidence review before creating a scoped binding or replay."""
    try:
        if request.content_type != "application/json" or len(request.body) > 1024:
            return JsonResponse({"status": "invalid_request"}, status=400)
        payload = json.loads(request.body)
        if not isinstance(payload, dict) or set(payload) != {"evidence_sha256"}:
            return JsonResponse({"status": "invalid_request"}, status=400)
        result = whatsapp.review_voice_identity_verification(
            proof_id, actor=request.user, evidence_sha256=payload["evidence_sha256"],
        )
    except PermissionDenied:
        return JsonResponse({"status": "forbidden"}, status=403)
    except (ChannelError, TypeError, ValueError, ValidationError, KeyError):
        return JsonResponse({"status": "verification_not_completed"}, status=409)
    return JsonResponse({"status": result, "replay": "queued_for_worker"}, status=202)


@login_required
@require_GET
def whatsapp_identity_proof_review_details(request, proof_id):
    """Read-only, clinic-scoped call evidence view for the second operator."""
    try:
        details = whatsapp.identity_proof_review_details(proof_id, actor=request.user)
    except PermissionDenied:
        return JsonResponse({"status": "forbidden"}, status=403)
    except ChannelError:
        return JsonResponse({"status": "not_found"}, status=404)
    return JsonResponse(details)


@login_required
@require_GET
def whatsapp_identity_operations(request):
    """List only the unresolved, non-clinical identity tasks visible to reception."""
    config = EvolutionConfig.load()
    if config is None:
        return JsonResponse({"status": "disabled", "events": []})
    now = timezone.now()
    single_operator = whatsapp.single_operator_identity_proof_enabled()
    # Keep the event visible after review/replay so reception can verify the
    # persisted outcome without exposing the preserved message or identity.
    events = PilotWhatsAppQuarantinedEvent.objects.filter(
        instance=config.instance, expires_at__gt=now,
    ).filter(
        Q(state="pending")
        | Q(state="reprocessed", processed_at__gte=now - timedelta(hours=24))
    ).order_by("received_at", "pk")[:100]
    items = []
    for event in events:
        try:
            payload = whatsapp.decrypt_payload(event.encrypted_payload)
            match = whatsapp.REPLY.fullmatch(payload.get("text") or "")
            if not match or match.group(1).upper() != "ACEITO":
                continue
            invite = PilotWhatsAppInvite.objects.select_related(
                "session__consultation__patient", "session__consultation__clinic",
            ).filter(
                instance=event.instance, reply_code=match.group(2).upper(),
                state__in=("sending", "accepted", "uncertain"),
            ).first()
            if invite is None:
                continue
            consultation = invite.session.consultation
            roles = authorized_roles(request.user, consultation)
            if "reception" not in roles:
                continue
        except (ValueError, TypeError, ChannelError, PermissionDenied):
            continue

        proof = event.identity_proofs.order_by("-pk").first()
        if proof and proof.state not in {"pending", "awaiting_review", "verified", "reprocessed"}:
            proof = None
        if proof and proof.state in {"pending", "awaiting_review"} and proof.expires_at <= now:
            proof = None
        can_review = bool(
            proof and proof.state == "awaiting_review"
            and (request.user.pk not in {proof.requested_by_id, proof.verified_by_id}
                 or (single_operator and request.user.pk == proof.requested_by_id == proof.verified_by_id))
        )
        session = invite.session
        first_question = PilotWhatsAppOutbound.objects.filter(
            invite=invite, question_id="P1", kind="question",
        ).order_by("-pk").first() if event.state == "reprocessed" else None
        items.append({
            "event": event.pk,
            "received_at": event.received_at.isoformat(),
            "expires_at": event.expires_at.isoformat(),
            "patient": consultation.patient_id,
            "patient_name": consultation.patient.name,
            "masked_phone": consultation.patient.masked_phone,
            "clinic": consultation.clinic_id,
            "clinic_name": consultation.clinic.name,
            "consultation": consultation.pk,
            "proof": proof.pk if proof else None,
            "proof_state": proof.state if proof else None,
            "call_reference": proof.call_reference if proof and proof.state == "awaiting_review" else None,
            "can_start": proof is None and event.state == "pending",
            "can_review": can_review,
            "single_operator": single_operator,
            "result": ("reprocessed" if event.state == "reprocessed" else None),
            "interview_state": session.state if event.state == "reprocessed" else None,
            "current_stage": session.current_question if event.state == "reprocessed" else None,
            "first_question_delivery": first_question.state if first_question else None,
        })
    return JsonResponse({"events": items})


def _test_identity_admin(user):
    return bool(user.is_authenticated and user.is_active and user.is_staff and user.is_superuser)


@login_required
@require_GET
def whatsapp_test_identity_operations(request):
    """Expose a sanitized test-only queue to Django administrators."""
    if not _test_identity_admin(request.user) or not whatsapp.test_identity_link_enabled():
        return JsonResponse({"status": "not_found"}, status=404)
    config = EvolutionConfig.load()
    if config is None:
        return JsonResponse({"status": "disabled"}, status=404)
    now = timezone.now()
    events = PilotWhatsAppQuarantinedEvent.objects.filter(
        instance=config.instance, state="pending", expires_at__gt=now,
    ).order_by("received_at", "pk")[:50]
    recent = PilotWhatsAppQuarantinedEvent.objects.filter(
        instance=config.instance, state="reprocessed", processed_at__gte=now - timedelta(hours=24),
    ).order_by("-processed_at", "pk")[:20]
    items = []
    for event in list(events) + list(recent):
        try:
            payload = whatsapp.decrypt_payload(event.encrypted_payload)
            match = whatsapp.REPLY.fullmatch(payload.get("text") or "")
            if not match or match.group(1).upper() != "ACEITO":
                continue
            pns = {whatsapp.identity_digest(event.instance, identity): identity
                   for identity in whatsapp.identities_from_key(payload.get("key", {}))
                   if identity.kind == "pn"}
            if len(pns) != 1:
                continue
            invites = list(PilotWhatsAppInvite.objects.select_related(
                "session__consultation__patient", "session__consultation__clinic",
            ).filter(
                instance=event.instance, reply_code=match.group(2).upper(),
                state__in=("sending", "accepted", "uncertain"),
            )[:2])
            if len(invites) != 1:
                continue
            consultation = invites[0].session.consultation
            incoming = PilotWhatsAppIncoming.objects.filter(
                correlation_digest=event.event_digest,
            ).select_related("invite__session").first() if event.state == "reprocessed" else None
            outbound = PilotWhatsAppOutbound.objects.filter(
                invite=invites[0], question_id="P1", kind="question",
            ).order_by("-pk").first() if event.state == "reprocessed" else None
            items.append({
                "event": event.pk,
                "correlation": event.event_digest[:16],
                "received_at": event.received_at.isoformat(),
                "expires_at": event.expires_at.isoformat(),
                "pn_digits": len(next(iter(pns.values())).value.split("@", 1)[0].split(":", 1)[0]),
                "patient": consultation.patient_id,
                "patient_name": consultation.patient.name,
                "masked_phone": consultation.patient.masked_phone,
                "clinic": consultation.clinic_id,
                "clinic_name": consultation.clinic.name,
                "consultation": consultation.pk,
                "result": "reprocessed" if event.state == "reprocessed" else None,
                "inbox_state": incoming.state if incoming else None,
                "interview_state": invites[0].session.state if incoming else None,
                "current_stage": invites[0].session.current_question if incoming else None,
                "first_question_delivery": outbound.state if outbound else None,
            })
        except (ValueError, TypeError, ChannelError):
            continue
    return JsonResponse({"events": items})


@login_required
@require_POST
def link_test_whatsapp_identity(request):
    """Manually link an unresolved PN only in explicit pilot homologation mode."""
    if not _test_identity_admin(request.user) or not whatsapp.test_identity_link_enabled():
        return JsonResponse({"status": "not_found"}, status=404)
    config = EvolutionConfig.load()
    if config is None:
        return JsonResponse({"status": "disabled"}, status=404)
    try:
        if request.content_type != "application/json" or len(request.body) > 2048:
            return JsonResponse({"status": "invalid_request"}, status=400)
        payload = json.loads(request.body)
        if not isinstance(payload, dict) or set(payload) != {
                "event", "patient", "clinic", "confirm_fictitious_record", "justification"}:
            return JsonResponse({"status": "invalid_request"}, status=400)
        result = whatsapp.link_test_identity_and_reprocess(
            int(payload["event"]), actor=request.user, patient_id=int(payload["patient"]),
            clinic_id=int(payload["clinic"]),
            confirm_fictitious_record=payload["confirm_fictitious_record"],
            justification=payload["justification"], config=config,
        )
    except PermissionDenied:
        return JsonResponse({"status": "forbidden"}, status=403)
    except (ChannelError, TypeError, ValueError, ValidationError, KeyError):
        return JsonResponse({"status": "test_link_not_available"}, status=409)
    return JsonResponse({"status": result, "event": int(payload["event"])}, status=202)

def _test_identity_reception_operator(user):
    if not (user.is_authenticated and user.is_active and whatsapp.test_identity_link_enabled()
            and whatsapp.test_automation_enabled()):
        return False
    try:
        return service.allowed_clinics(user).exists()
    except PermissionDenied:
        return False


@login_required
@require_GET
def whatsapp_homologation_acceptance_operations(request):
    """Expose sanitized, allowlisted consent events to scoped reception operators."""
    if not _test_identity_reception_operator(request.user):
        return JsonResponse({"status": "not_found"}, status=404)
    config = EvolutionConfig.load()
    if config is None:
        return JsonResponse({"status": "disabled"}, status=404)
    return JsonResponse({"events": whatsapp.list_homologation_acceptance_events(actor=request.user, config=config)})


@login_required
@require_POST
def continue_homologation_acceptance(request):
    """Explicit one-click recovery of a preserved consent in test homologation."""
    if not _test_identity_reception_operator(request.user):
        return JsonResponse({"status": "not_found"}, status=404)
    config = EvolutionConfig.load()
    if config is None:
        return JsonResponse({"status": "disabled"}, status=404)
    try:
        if request.content_type != "application/json" or len(request.body) > 1024:
            return JsonResponse({"status": "invalid_request"}, status=400)
        payload = json.loads(request.body)
        if not isinstance(payload, dict) or set(payload) != {"event", "confirm"} or payload["confirm"] is not True:
            return JsonResponse({"status": "confirmation_required"}, status=400)
        event_id = int(payload["event"])
        result = whatsapp.continue_homologation_acceptance(event_id, actor=request.user, config=config)
    except PermissionDenied:
        return JsonResponse({"status": "forbidden"}, status=403)
    except (ChannelError, TypeError, ValueError, ValidationError, KeyError):
        return JsonResponse({"status": "recovery_not_available"}, status=409)
    return JsonResponse({"status": result, "event": event_id}, status=202)
