"""One bounded JSON endpoint on the isolated pilot network."""
from secrets import compare_digest

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .pilot_contracts import PilotContractError
from .whatsapp import ChannelError, MAX_WEBHOOK_BYTES, receive_webhook
from .whatsapp_evolution import EvolutionClient, EvolutionConfig


@csrf_exempt
@require_POST
def pilot_whatsapp_webhook(request):
    config = EvolutionConfig.load()
    if config is None:
        return JsonResponse({"status": "disabled"}, status=404)
    supplied = request.headers.get(EvolutionClient.webhook_header, "")
    if not compare_digest(supplied.encode("utf-8"), config.webhook_secret.encode("ascii")):
        return JsonResponse({"status": "unauthorized"}, status=403)
    if request.content_type != "application/json":
        return JsonResponse({"status": "unsupported_type"}, status=415)
    raw = request.read(MAX_WEBHOOK_BYTES + 1)
    if len(raw) > MAX_WEBHOOK_BYTES:
        return JsonResponse({"status": "too_large"}, status=413)
    try:
        result = receive_webhook(raw, config)
    except (ChannelError, PilotContractError):
        return JsonResponse({"status": "invalid_event"}, status=400)
    # Acknowledge the persisted result. Reprocessing a conflicting ID cannot change it.
    return JsonResponse({"status": result}, status=202 if result == "recorded" else 200)
