"""One bounded JSON endpoint on the isolated pilot network."""
import json
import logging
from secrets import compare_digest

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .pilot_contracts import PilotContractError
from .whatsapp import ChannelError, MAX_WEBHOOK_BYTES, receive_webhook
from .whatsapp_evolution import EvolutionClient, EvolutionConfig
from .models import (Consultation, InterviewSession, PilotWhatsAppInvite,
                     PilotWhatsAppOperationalEvent, PilotWhatsAppIdentityProof)
from .state_engine import authorized_roles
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
    return JsonResponse({"status": result, "replay": "awaiting_independent_review"}, status=202)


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
