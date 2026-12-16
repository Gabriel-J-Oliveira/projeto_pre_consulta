from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_GET

from . import medical_workspace
from .models import Consultation
from .permissions import doctor_consultations


PROTOTYPE_PAGES = {
    "recepcao": {"label": "Central da Recepção", "file": "recepcao.html"},
    "agendamentos": {"label": "Novo Agendamento", "file": "agendamentos.html"},
    "pacientes": {"label": "Gestão de Pacientes", "file": "pacientes.html"},
    "acompanhamento": {"label": "Acompanhamento Operacional", "file": "acompanhamento.html"},
    "agenda-medica": {"label": "Dashboard Médico", "file": "index.html"},
    "workspace-medico": {"label": "Workspace Médico", "file": "aurora.html"},
}
PROTOTYPE_ROOT = Path(__file__).resolve().parent / "aurora_original" / "site"


def _authorized_live_interview(actor):
    """Return only the configured demo consultation after rechecking doctor scope."""
    raw_id = str(getattr(settings, "AURORA_DEMO_CONSULTATION_ID", "") or "").strip()
    if not raw_id.isdecimal():
        return None

    try:
        consultation = doctor_consultations(actor).filter(pk=int(raw_id)).first()
    except PermissionDenied:
        return None
    if consultation is None:
        return None

    # The service performs the server-side doctor/clinic authorization again.
    workspace = medical_workspace.consultation_workspace(consultation.slug, actor=actor)
    progress = workspace["progress"]
    return {
        "label": workspace["session_label"],
        "stage": progress["current_stage"],
        "completed_count": progress["completed_count"],
        "pending_count": progress["pending_count"],
        "total_stages": progress["total_stages"],
        "percent": progress["percent"],
        "revision": workspace["session"].revision if workspace["session"] else 0,
        "workspace_url": reverse("preconsultas:medical_workspace", args=[consultation.slug]),
    }


@login_required
@require_GET
def demo_home(request):
    return render(request, "preconsultas/aurora_demo.html", {
        "prototype_pages": [
            {"key": key, **value}
            for key, value in PROTOTYPE_PAGES.items()
        ],
        "live_interview": _authorized_live_interview(request.user),
    })


@login_required
@require_GET
@xframe_options_sameorigin
def demo_prototype(request, page):
    entry = PROTOTYPE_PAGES.get(page)
    if entry is None:
        raise Http404
    prototype_path = (PROTOTYPE_ROOT / entry["file"]).resolve()
    if prototype_path.parent != PROTOTYPE_ROOT or not prototype_path.is_file():
        raise Http404
    response = FileResponse(prototype_path.open("rb"), content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response
