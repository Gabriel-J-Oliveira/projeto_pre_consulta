from collections import OrderedDict
from datetime import datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Prefetch
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from .demo_media import DEMO_MEDIA_FILES
from .permissions import doctor_for, doctor_consultations, reception_clinics
from .clinical_access import require_clinical, clinical_guard
from .publication import PublicationError, publication_candidate, publish_consultation, review_action
from . import pilot_publication as pilot_publication_service
from . import medical_workspace as medical_workspace_service
from . import pilot_documents as pilot_documents_service
from .interview_progress import project_interview_progress
from .forms import (
    CorrectionForm,
    DoctorNoteForm,
    FeedbackForm,
    ReceptionPreconsultationForm,
)
from .models import (
    Clinic,
    Consultation,
    Correction,
    Doctor,
    Feedback,
    OperationalEvent,
    SourceItem,
    SummaryItem,
    InterviewSession,
    PilotSemanticWork,
)
from .models import PilotPublication, PilotPublicationEvent


DEMO_SLUG = "demo-pronta"

STATUS_PRESENTATION = {
    Consultation.STATUS_AWAITING_CONSENT: {
        "css": "not-started", "help": "Aguardando consentimento; sem envio real.",
    },
    Consultation.STATUS_AWAITING_PATIENT: {
        "css": "progress", "help": "Aguardando confirmação do paciente.",
    },
    Consultation.STATUS_COMPLETED: {
        "css": "progress", "help": "Coleta concluída; sem liberação clínica automática.",
    },
    Consultation.STATUS_CANCELLED: {
        "css": "declined", "help": "Fluxo operacional cancelado.",
    },
    Consultation.STATUS_READY: {
        "css": "ready",
        "help": "Síntese disponível para revisão.",
    },
    Consultation.STATUS_IN_PROGRESS: {
        "css": "progress",
        "help": "Paciente ainda está respondendo.",
    },
    Consultation.STATUS_NOT_STARTED: {
        "css": "not-started",
        "help": "Pré-consulta ainda não iniciada.",
    },
    Consultation.STATUS_INCOMPLETE: {
        "css": "incomplete",
        "help": "Acesso médico pendente de definição.",
    },
    Consultation.STATUS_CONSENT_DECLINED: {
        "css": "declined",
        "help": "Conteúdo indisponível; consentimento não concedido.",
    },
}


def _effective_scheduled_for(consultation, today=None):
    local_value = timezone.localtime(consultation.scheduled_for)
    if consultation.demo_day_offset is None:
        return local_value
    today = today or timezone.localdate()
    effective_date = today + timedelta(days=consultation.demo_day_offset)
    naive_value = datetime.combine(effective_date, local_value.time().replace(tzinfo=None))
    return timezone.make_aware(naive_value, timezone.get_current_timezone())


def _decorate_appointment(consultation, today=None, actor=None):
    consultation.display_scheduled_for = _effective_scheduled_for(consultation, today)
    presentation = STATUS_PRESENTATION[consultation.status]
    consultation.status_css = presentation["css"]
    consultation.status_help = presentation["help"]
    consultation.can_open = (
        consultation.status == Consultation.STATUS_READY
    )
    consultation.publish_execution_id = None
    consultation.medical_workspace_url = None
    if actor is not None:
        if consultation.can_open:
            try:
                require_clinical(consultation, actor=actor, lock=True)
            except PermissionDenied:
                consultation.can_open = False
                consultation.status_help = "Material bloqueado; exige nova validação explícita."
            else:
                # Ready consultations enter the Astra workspace even when an
                # interview session has not been created yet. The workspace
                # shows an operational empty state until clinical consent exists.
                consultation.medical_workspace_url = reverse(
                    "preconsultas:medical_workspace", args=[consultation.slug],
                )
        elif consultation.status == Consultation.STATUS_COMPLETED:
            consultation.publish_execution_id = publication_candidate(consultation.pk, actor=actor)
    consultation.detail_url = (
        reverse("preconsultas:demo") if consultation.slug == DEMO_SLUG
        else reverse("preconsultas:detail", args=[consultation.slug])
    )
    consultation.pilot_publication_url = None
    consultation.interview_state_label = ""
    consultation.interview_progress = 0
    consultation.interview_current_stage = None
    consultation.interview_completed_stages = 0
    consultation.interview_pending_stages = 8
    if actor is not None:
        sessions = getattr(consultation, "medical_interviews", None)
        if sessions is None:
            sessions = list(consultation.interviews.order_by("-pk"))
        active_session = sessions[0] if sessions else None
        if active_session:
            progress = project_interview_progress(active_session)
            consultation.medical_workspace_url = reverse(
                "preconsultas:medical_workspace", args=[consultation.slug],
            )
            consultation.can_open = True
            consultation.interview_state_label = medical_workspace_service.SESSION_LABELS.get(
                active_session.state, "Estado indisponível",
            )
            consultation.interview_progress = progress["percent"]
            consultation.interview_current_stage = progress["current_stage"]
            consultation.interview_completed_stages = progress["completed_count"]
            consultation.interview_pending_stages = progress["pending_count"]
        completed_session = next((item for item in sessions if item.state == "completed"), None)
        if completed_session is not None:
            consultation.pilot_publication_url = reverse(
                "preconsultas:pilot_publication", args=[completed_session.pk],
            )
    return consultation


def _decorate_operational_events(consultation):
    stored_appointment = timezone.localtime(consultation.scheduled_for)
    delta = consultation.display_scheduled_for - stored_appointment
    events = list(consultation.operational_events.all())
    for event in events:
        event.display_occurred_at = timezone.localtime(event.occurred_at)
        if (event.kind not in {OperationalEvent.KIND_STATE_CHANGED, OperationalEvent.KIND_CONSENT_RECORDED}
                and not (event.kind == OperationalEvent.KIND_READY and event.origin == "local_simulation")):
            event.display_occurred_at += delta
    consultation.display_events = events
    return consultation


def _consultation(request, slug=DEMO_SLUG):
    consultation = get_object_or_404(
        doctor_consultations(request.user).select_for_update().select_related("patient", "doctor", "clinic"),
        slug=slug,
    )
    if consultation.status != Consultation.STATUS_READY:
        raise PermissionDenied
    require_clinical(consultation, actor=request.user, lock=True)
    consultation.scheduled_for = _effective_scheduled_for(consultation)
    return consultation


@login_required
@require_GET
@clinical_guard
def dashboard(request):
    doctor = doctor_for(request.user)
    today = timezone.localdate()
    selected_date = parse_date(request.GET.get("data", "")) or today
    query = request.GET.get("q", "").strip()[:100]
    clinic_value = request.GET.get("clinica", "").strip()

    appointments = list(
        doctor_consultations(request.user).select_related("patient", "doctor", "clinic")
        .prefetch_related(Prefetch("interviews", queryset=InterviewSession.objects.order_by("-pk"),
                                   to_attr="medical_interviews"))
    )
    for appointment in appointments:
        _decorate_appointment(appointment, today, actor=request.user)
    appointments.sort(key=lambda item: item.display_scheduled_for)

    clinics = sorted(
        {appointment.clinic for appointment in appointments},
        key=lambda clinic: clinic.name,
    )
    allowed_clinic_ids = {str(clinic.id) for clinic in clinics}
    if clinic_value not in allowed_clinic_ids:
        clinic_value = ""

    day_appointments = [
        item
        for item in appointments
        if item.display_scheduled_for.date() == selected_date
        and (not clinic_value or str(item.clinic_id) == clinic_value)
    ]
    visible_appointments = [
        item
        for item in day_appointments
        if not query or query.casefold() in item.patient.name.casefold()
    ]

    now = timezone.localtime()
    upcoming = [
        item
        for item in day_appointments
        if item.display_scheduled_for >= now
    ] if selected_date == today else (day_appointments if selected_date > today else [])
    next_appointment = upcoming[0] if upcoming else None
    for item in visible_appointments:
        item.is_next = bool(next_appointment and item.pk == next_appointment.pk)

    if query and not visible_appointments:
        empty_state = "search"
    elif not day_appointments:
        empty_state = "date"
    else:
        empty_state = ""

    hour = now.hour
    greeting = "Bom dia" if hour < 12 else "Boa tarde" if hour < 18 else "Boa noite"

    return render(
        request,
        "preconsultas/aurora_medical_agenda.html",
        {
            "doctor": doctor,
            "greeting": greeting,
            "today": today,
            "selected_date": selected_date,
            "previous_date": selected_date - timedelta(days=1),
            "next_date": selected_date + timedelta(days=1),
            "is_today": selected_date == today,
            "query": query,
            "clinics": clinics,
            "selected_clinic": clinic_value,
            "appointments": visible_appointments,
            "next_appointment": next_appointment,
            "empty_state": empty_state,
            "indicators": {
                "total": len(day_appointments),
                "ready": sum(item.can_open for item in day_appointments),
                "progress": sum(item.status == Consultation.STATUS_IN_PROGRESS for item in day_appointments),
            },
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def reception_preconsultations(request):
    allowed_clinics = reception_clinics(request.user)
    today = timezone.localdate()
    form = ReceptionPreconsultationForm(
        request.POST if request.method == "POST" else None,
        allowed_clinics=allowed_clinics,
        initial={
            "scheduled_date": today,
            "scheduled_time": "09:00",
            "contact_lead_hours": 48,
        },
    )
    open_form = request.method == "POST"
    if request.method == "POST" and form.is_valid():
        try:
            consultation = form.save()
        except ValidationError as error:
            form.add_error("patient_choice", error)
        else:
            messages.success(
                request,
                "Pré-consulta fictícia cadastrada. Nenhum convite foi enviado.",
            )
            consultation_date = timezone.localtime(consultation.scheduled_for).date()
            return redirect(
                f"{reverse('recepcao:preconsultations')}?data={consultation_date.isoformat()}"
                f"&selecionar={consultation.id}&criado=1"
            )

    selected_date = parse_date(request.GET.get("data", "")) or today
    query = request.GET.get("q", "").strip()[:100]
    doctor_value = request.GET.get("medico", "").strip()
    clinic_value = request.GET.get("clinica", "").strip()
    status_value = request.GET.get("estado", "").strip()

    doctors = list(Doctor.objects.filter(clinics__in=allowed_clinics).distinct().prefetch_related("clinics").order_by("name"))
    clinics = list(allowed_clinics.order_by("name"))
    allowed_doctors = {str(doctor.id) for doctor in doctors}
    allowed_clinic_ids = {str(clinic.id) for clinic in clinics}
    allowed_statuses = {value for value, _ in Consultation.STATUS_CHOICES}
    if doctor_value not in allowed_doctors:
        doctor_value = ""
    if clinic_value not in allowed_clinic_ids:
        clinic_value = ""
    if status_value not in allowed_statuses:
        status_value = ""

    appointments = list(
        Consultation.objects.filter(clinic__in=allowed_clinics)
        .select_related("patient", "doctor", "clinic")
        .prefetch_related("operational_events")
    )
    for appointment in appointments:
        _decorate_appointment(appointment, today)
        _decorate_operational_events(appointment)

    appointments = [
        item
        for item in appointments
        if item.display_scheduled_for.date() == selected_date
        and (not query or query.casefold() in item.patient.name.casefold())
        and (not doctor_value or str(item.doctor_id) == doctor_value)
        and (not clinic_value or str(item.clinic_id) == clinic_value)
        and (not status_value or item.status == status_value)
    ]
    appointments.sort(key=lambda item: item.display_scheduled_for)

    records_json = []
    for item in appointments:
        records_json.append(
            {
                "id": item.id,
                "patient": item.patient.name,
                "phone": item.patient.masked_phone,
                "doctor": item.doctor.name,
                "doctor_registration": item.doctor.display_registration,
                "clinic": item.clinic.name,
                "scheduled_date": item.display_scheduled_for.strftime("%d/%m/%Y"),
                "scheduled_time": item.display_scheduled_for.strftime("%H:%M"),
                "appointment_type": item.appointment_type,
                "contact_lead": f"{item.contact_lead_hours} horas — demonstrativo",
                "status": item.get_status_display(),
                "status_css": item.status_css,
                "status_help": item.status_help,
                "events": [
                    {
                        "label": event.get_kind_display(),
                        "date": event.display_occurred_at.strftime("%d/%m/%Y"),
                        "time": event.display_occurred_at.strftime("%H:%M"),
                        "detail": event.detail,
                        "simulated": event.is_simulated,
                    }
                    for event in item.display_events
                ],
            }
        )

    doctor_clinic_map = {
        str(doctor.id): [clinic.id for clinic in doctor.clinics.all() if str(clinic.id) in allowed_clinic_ids]
        for doctor in doctors
    }
    has_filters = bool(query or doctor_value or clinic_value or status_value)

    return render(
        request,
        "preconsultas/reception.html",
        {
            "form": form,
            "open_form": open_form,
            "appointments": appointments,
            "records_json": records_json,
            "doctor_clinic_map": doctor_clinic_map,
            "doctors": doctors,
            "clinics": clinics,
            "status_choices": Consultation.STATUS_CHOICES,
            "selected_date": selected_date,
            "query": query,
            "selected_doctor": doctor_value,
            "selected_clinic": clinic_value,
            "selected_status": status_value,
            "has_filters": has_filters,
            "selected_record_id": request.GET.get("selecionar", ""),
            "created": request.GET.get("criado") == "1",
        },
    )


def _file_for(source):
    filename = DEMO_MEDIA_FILES.get(source.source_key)
    if not filename:
        return None
    root = Path(settings.DEMO_MEDIA_ROOT).resolve()
    candidate = (root / filename).resolve()
    if not candidate.is_relative_to(root):
        return None
    return candidate


def _media_state(source):
    path = _file_for(source)
    available = bool(path and path.is_file())
    return {
        "available": available,
        "url": reverse("preconsultas:attachment_content", args=[source.source_key])
        if available
        else "",
        "message": (
            "Arquivo local pronto para visualização."
            if available
            else "Arquivo demonstrativo ainda não fornecido. A referência foi preservada, mas nenhum conteúdo foi processado."
        ),
    }


@login_required
@require_GET
@clinical_guard
def demo(request, slug=DEMO_SLUG):
    consultation = _consultation(request, slug)
    items = list(
        consultation.summary_items.prefetch_related("sources", "corrections").all()
    )
    sections = OrderedDict()
    for item in items:
        corrections = list(item.corrections.all())
        updates = [c for c in corrections if c.action == Correction.ACTION_UPDATE]
        latest = corrections[-1] if corrections else None
        item.presented_value = updates[-1].new_value if updates else item.original_value
        item.was_adjusted = bool(updates)
        item.is_hidden = bool(latest and latest.action == Correction.ACTION_HIDE)
        if not item.is_hidden:
            sections.setdefault(item.section, []).append(item)

    timeline = list(consultation.sources.all())
    for source in timeline:
        source.media_state = _media_state(source)
    attachments = [source for source in timeline if source.kind == SourceItem.KIND_PDF]
    audio = next((source for source in timeline if source.kind == SourceItem.KIND_AUDIO), None)

    return render(
        request,
        "preconsultas/demo.html",
        {
            "consultation": consultation,
            "note_url": reverse("preconsultas:add_note") if slug == DEMO_SLUG else reverse("preconsultas:detail_note", args=[slug]),
            "correction_url": reverse("preconsultas:correct_item") if slug == DEMO_SLUG else reverse("preconsultas:detail_correction", args=[slug]),
            "feedback_url": reverse("preconsultas:add_feedback") if slug == DEMO_SLUG else reverse("preconsultas:detail_feedback", args=[slug]),
            "sections": sections.items(),
            "timeline": timeline,
            "attachments": attachments,
            "audio": audio,
            "note_form": DoctorNoteForm(),
            "recent_notes": consultation.doctor_notes.order_by("-created_at")[:3],
            "recent_corrections": Correction.objects.filter(
                summary_item__consultation=consultation
            ).select_related("summary_item").order_by("-created_at", "-id")[:5],
        },
    )


def _form_error(form):
    return JsonResponse(
        {"ok": False, "errors": form.errors.get_json_data()}, status=400
    )


@login_required
@require_POST
@clinical_guard
def add_note(request, slug=DEMO_SLUG):
    consultation = _consultation(request, slug)
    form = DoctorNoteForm(request.POST)
    if not form.is_valid():
        return _form_error(form)
    review_action(consultation.pk, actor=request.user, action="note", data=request.POST)
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse({"ok": True, "message": "Apontamento salvo na demonstração."})
    messages.success(request, "Apontamento salvo na demonstração.")
    return redirect("preconsultas:demo") if slug == DEMO_SLUG else redirect("preconsultas:detail", slug=slug)


@login_required
@require_POST
@clinical_guard
def correct_item(request, slug=DEMO_SLUG):
    consultation = _consultation(request, slug)
    form = CorrectionForm(request.POST)
    if not form.is_valid():
        return _form_error(form)
    item = get_object_or_404(
        SummaryItem,
        id=form.cleaned_data["summary_item_id"],
        consultation=consultation,
    )
    correction = review_action(consultation.pk, actor=request.user, action="correction", data=request.POST)
    message = (
        "Informação removida apenas da visualização; a fonte original foi preservada."
        if correction.action == Correction.ACTION_HIDE
        else "Correção demonstrativa salva; a fonte original foi preservada."
    )
    return JsonResponse(
        {
            "ok": True,
            "message": message,
            "item_id": item.id,
            "action": correction.action,
            "new_value": correction.new_value,
        }
    )


@login_required
@require_POST
@clinical_guard
def add_feedback(request, slug=DEMO_SLUG):
    consultation = _consultation(request, slug)
    form = FeedbackForm(request.POST)
    if not form.is_valid():
        return _form_error(form)
    item = None
    if form.cleaned_data.get("summary_item_id"):
        item = get_object_or_404(
            SummaryItem,
            id=form.cleaned_data["summary_item_id"],
            consultation=consultation,
        )
    kind = form.cleaned_data["kind"]
    review_action(consultation.pk, actor=request.user, action="feedback", data=request.POST)
    return JsonResponse(
        {
            "ok": True,
            "message": f"Feedback “{dict(Feedback.KIND_CHOICES)[kind]}” registrado.",
        }
    )


@login_required
@require_GET
@clinical_guard
def attachment_status(request, source_key):
    source = get_object_or_404(
        SourceItem,
        consultation__in=doctor_consultations(request.user).filter(status=Consultation.STATUS_READY),
        source_key=source_key,
        kind__in=[SourceItem.KIND_PDF, SourceItem.KIND_AUDIO],
    )
    require_clinical(source.consultation, actor=request.user, lock=True)
    state = _media_state(source)
    return JsonResponse(
        {
            "ok": True,
            "available": state["available"],
            "url": state["url"],
            "message": state["message"],
            "filename": source.filename or DEMO_MEDIA_FILES.get(source.source_key, ""),
            "description": source.description,
        }
    )


@login_required
@require_GET
@clinical_guard
def attachment_content(request, source_key):
    source = get_object_or_404(
        SourceItem,
        consultation__in=doctor_consultations(request.user).filter(status=Consultation.STATUS_READY),
        source_key=source_key,
        kind__in=[SourceItem.KIND_PDF, SourceItem.KIND_AUDIO],
    )
    require_clinical(source.consultation, actor=request.user, lock=True)
    path = _file_for(source)
    if not path or not path.is_file():
        raise Http404("Arquivo demonstrativo ainda não fornecido.")
    content_type = "application/pdf" if source.kind == SourceItem.KIND_PDF else "audio/mpeg"
    return FileResponse(
        path.open("rb"),
        content_type=content_type,
        as_attachment=False,
        filename=path.name,
    )


@login_required
@require_POST
def publish(request, slug):
    consultation = get_object_or_404(doctor_consultations(request.user), slug=slug)
    try:
        value = request.POST.get("execution_id", "")
        if not 1 <= len(value) <= 19 or not value.isascii() or not value.isdigit():
            raise PublicationError()
        publish_consultation(consultation.pk, int(value), actor=request.user)
    except PublicationError:
        return JsonResponse({"ok": False, "message": "Publicação indisponível; exige nova validação explícita."}, status=409)
    return redirect("preconsultas:detail", slug=slug)


def _publication_display(content):
    """Human-readable E8 projection; internal IDs and fingerprints stay in the audit record."""
    question_labels = {
        "P0": "Participação", "P1": "Motivo da consulta", "P2": "Início e evolução",
        "P3": "Impacto na rotina", "P4": "Histórico informado", "P5": "Medicamentos",
        "P6": "Alergias", "P7": "Documentos", "P8": "Informações adicionais",
        "P9": "Confirmação do encerramento",
    }
    outcome_labels = {
        "answered": "Resposta registrada", "partial": "Informação parcial",
        "unknown": "Paciente não soube informar", "declined": "Paciente preferiu não responder",
        "not_applicable": "Não se aplica",
    }
    field_labels = {
        "acceptance": "Participação", "reason": "Motivo relatado", "onset": "Quando começou",
        "evolution": "Como evoluiu", "impact": "Impacto relatado", "history": "Histórico informado",
        "medication_use": "Uso de medicamentos", "medication_name": "Medicamento informado",
        "dose": "Dose informada", "frequency": "Frequência informada", "allergies": "Alergias informadas",
        "documents_decision": "Decisão sobre documentos", "additional_information": "Informação adicional",
        "confirmation": "Confirmação",
    }
    state_labels = {
        "received": "Recebido", "queued": "Na fila", "processing": "Em processamento",
        "succeeded": "Processado", "failed": "Falha no processamento", "rejected": "Não aceito",
    }
    answers = []
    for answer in content.get("answers", []):
        fields = []
        for key, value in answer.get("structured_fields", {}).items():
            if key == "documents_decision":
                value = {"none": "Não pretende enviar documentos", "intends": "Pretende enviar documentos",
                         "finished": "Encerrou o envio"}.get(value, value)
            fields.append({"label": field_labels.get(key, "Informação registrada"), "value": value})
        answers.append({
            "label": question_labels.get(answer.get("question_id"), "Resposta do paciente"),
            "outcome_label": outcome_labels.get(answer.get("outcome"), "Registrado"),
            "text": answer.get("text"),
            "fields": fields,
            "source_count": len(answer.get("references", [])),
        })
    documents = [{"number": index, "state_label": state_labels.get(document.get("state"), "Estado registrado"),
                  "pages": document.get("pages", []), "limitations": document.get("limitations", [])}
                 for index, document in enumerate(content.get("documents", []), start=1)]
    comparisons = [{"label": question_labels.get(item.get("question_id"), "Relato do paciente")}
                   for item in content.get("comparisons", [])]
    return {"answers": answers, "documents": documents, "comparisons": comparisons}


@login_required
@require_GET
def pilot_publication(request, session_id):
    """E8 server-rendered medical panel; the service enforces doctor/clinic scope."""
    workspace = pilot_publication_service.publication_workspace(session_id, actor=request.user)
    content = (workspace["candidate"].content if workspace["candidate"] else
               workspace["publication"].content_snapshot if workspace["publication"] else {})
    question_labels = {"P0": "Participação", "P1": "Motivo da consulta", "P2": "Início e evolução",
                       "P3": "Impacto na rotina", "P4": "Histórico informado", "P5": "Medicamentos",
                       "P6": "Alergias", "P7": "Documentos", "P8": "Informações adicionais",
                       "P9": "Confirmação do encerramento"}
    field_labels = {"reason": "motivo relatado", "onset": "início", "evolution": "evolução",
                    "impact": "impacto na rotina", "history": "histórico informado",
                    "medication_use": "uso de medicamentos", "medication_name": "medicamento informado",
                    "dose": "dose informada", "frequency": "frequência informada", "allergies": "alergias",
                    "documents_decision": "decisão sobre documentos",
                    "additional_information": "informação adicional"}
    correction_items = []
    for answer in content.get("answers", []):
        question_id = answer.get("question_id")
        correction_items.append({"key": f"answer:{question_id}",
                                 "label": question_labels.get(question_id, "Resposta do paciente")})
        for field in answer.get("structured_fields", {}):
            correction_items.append({"key": f"answer_field:{question_id}:{field}",
                                     "label": f"{question_labels.get(question_id, 'Resposta')} · {field_labels.get(field, 'informação registrada')}"})
    for document_number, doc in enumerate(content.get("documents", []), start=1):
        for page in doc.get("pages", []):
            correction_items.append({"key": f"document:{doc['document_id']}:{page['number']}",
                                     "label": f"Documento {document_number} · página {page['number']}"})
    correction_labels = {item["key"]: item["label"] for item in correction_items}
    for correction in workspace.get("corrections", []):
        correction.display_item = correction_labels.get(correction.item_key, "Informação revisada")
    return render(request, "preconsultas/pilot_publication.html", {
        **workspace,
        "correction_items": correction_items,
        "show_candidate": bool(workspace["candidate"] and (
            not workspace["publication"]
            or workspace["candidate"].pk != workspace["publication"].candidate_id
        )),
        "candidate_display": _publication_display(workspace["candidate"].content)
        if workspace["candidate"] else None,
        "published_display": _publication_display(workspace["publication"].content_snapshot)
        if workspace["publication"] else None,
        "workspace_url": reverse("preconsultas:pilot_publication", args=[session_id]),
    })


@login_required
@require_GET
def medical_workspace(request, slug):
    """Aurora medical view over E3/E7 evidence and the existing E8 domain."""
    workspace = medical_workspace_service.consultation_workspace(slug, actor=request.user)
    workspace["status_version"] = medical_workspace_service.consultation_status(
        slug, actor=request.user,
    )["version"]
    session = workspace["session"]
    consultation = workspace["consultation"]
    rail_date = timezone.localdate(consultation.scheduled_for)
    rail_appointments = list(
        doctor_consultations(request.user)
        .select_related("patient", "doctor", "clinic")
        .filter(scheduled_for__date=rail_date)
        .order_by("scheduled_for", "pk")[:40]
    )
    for appointment in rail_appointments:
        appointment.workspace_url = reverse(
            "preconsultas:medical_workspace", args=[appointment.slug],
        )
    publication_workspace = None
    correction_items = []
    review_history = []
    correction_history = []
    if session and session.state == "completed":
        publication_workspace = pilot_publication_service.publication_workspace(
            session.pk, actor=request.user,
        )
        for publication in session.pilot_publications.select_related("medical_review").order_by("revision"):
            for correction in publication.medical_review.corrections.select_related("actor").order_by("created_at", "pk"):
                correction_history.append({
                    "revision": publication.revision,
                    "previous": correction.previous_value,
                    "replacement": correction.replacement,
                    "reason": correction.reason,
                    "actor": correction.actor.get_full_name() or correction.actor.get_username(),
                    "created_at": correction.created_at,
                })
        content = (publication_workspace["candidate"].content
                   if publication_workspace["candidate"] else
                   publication_workspace["publication"].content_snapshot
                   if publication_workspace["publication"] else {})
        for answer in content.get("answers", []):
            question_id = answer.get("question_id")
            correction_items.append({"key": f"answer:{question_id}", "label": f"{medical_workspace_service.QUESTION_TITLES.get(question_id, 'Resposta')}"})
            for field in answer.get("structured_fields", {}):
                correction_items.append({
                    "key": f"answer_field:{question_id}:{field}",
                    "label": f"{medical_workspace_service.QUESTION_TITLES.get(question_id, question_id)} · {medical_workspace_service.FIELD_TITLES.get(field, field)}",
                })
        for document in content.get("documents", []):
            for page in document.get("pages", []):
                correction_items.append({"key": f"document:{document['document_id']}:{page['number']}",
                                         "label": f"Documento · página {page['number']}"})
        action_labels = {
            "evidence_changed": "Documento processado ou atualizado",
            "context_changed": "Evidências alteradas — publicação requer nova validação",
            "candidate_built": "Consolidação preparada para decisão médica",
            "published": "Versão publicada pelo médico",
            "withdrawn": "Publicação retirada pelo médico",
            "review_start": "Revisão médica iniciada",
            "review_correct": "Correção registrada pelo médico",
            "review_complete": "Revisão médica concluída",
        }
        for event in session.publication_events.select_related("actor", "review", "publication").order_by("occurred_at", "pk"):
            label = action_labels.get(event.action)
            if label:
                review_history.append({
                    "label": label,
                    "revision": event.publication.revision if event.publication_id else None,
                    "review_revision": event.review.revision if event.review_id else None,
                    "actor": (event.actor.get_full_name() or event.actor.get_username()) if event.actor_id else "Sistema",
                    "occurred_at": event.occurred_at,
                })
    return render(request, "preconsultas/aurora_medical_workspace.html", {
        **workspace,
        "rail_appointments": rail_appointments,
        "rail_date": rail_date,
        "rail_week": [rail_date + timedelta(days=n) for n in range(-2, 3)],
        "publication_workspace": publication_workspace,
        "correction_items": correction_items,
        "review_history": review_history,
        "correction_history": correction_history,
    })


@login_required
@require_GET
def medical_workspace_status(request, slug):
    payload = medical_workspace_service.consultation_status(slug, actor=request.user)
    response = JsonResponse(payload)
    response["Cache-Control"] = "no-store, private"
    return response


@login_required
@require_POST
def semantic_work_recover(request, work_id):
    """Retry a failed semantic stage without retranscribing or exposing content."""
    from . import conversational_pipeline

    scoped = doctor_consultations(request.user).filter(
        interviews__wa_invite__replies__semantic_work__pk=work_id,
    ).exists()
    if not scoped:
        raise Http404
    work = PilotSemanticWork.objects.select_related("incoming__invite__session__consultation").get(pk=work_id)
    if not conversational_pipeline.request_recovery(work_id, actor=request.user):
        messages.error(request, "A interpretação não pode ser retomada neste estado.")
    else:
        messages.success(request, "A interpretação foi colocada na fila para recuperação.")
    return redirect("preconsultas:medical_workspace", slug=work.incoming.invite.session.consultation.slug)


@login_required
@require_GET
def medical_document(request, session_id, document_id):
    """Private attachment download; E7 rechecks doctor and clinic on every request."""
    try:
        document = pilot_documents_service.read_document(
            session_id, document_id, actor=request.user,
        )
        path = pilot_documents_service._blob_path(document["reference"])
    except (PermissionDenied, pilot_documents_service.DocumentError):
        raise Http404
    if not path.is_file():
        raise Http404
    return FileResponse(path.open("rb"), content_type=document["mime_type"],
                        as_attachment=True, filename=Path(document["filename"]).name)


@login_required
@require_GET
def medical_conversation_media(request, session_id, media_id):
    """Serve original WhatsApp media after E3 checks the assigned doctor's scope."""
    from io import BytesIO
    from . import conversation_media as conversation_media_service
    try:
        original = conversation_media_service.read_media_original(
            session_id, media_id, actor=request.user,
        )
    except (PermissionDenied, conversation_media_service.MediaInputError):
        raise Http404
    response = FileResponse(BytesIO(original["content"]), content_type=original["mime_type"],
                            as_attachment=True, filename=Path(original["filename"]).name)
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
@require_POST
def pilot_publication_action(request, session_id, action):
    """CSRF-protected E8 command endpoint. Inputs are validated by the domain service."""
    try:
        current = pilot_publication_service.publication_workspace(session_id, actor=request.user)
        session = current["session"]
        expected_revision = int(request.POST.get("expected_revision", "-1"))
        acknowledged = []
        for token in request.POST.getlist("ack_document"):
            document_id, version, state = token.split("|", 2)
            acknowledged.append({"document_id": int(document_id), "version": version, "status": state})
        if action == "build":
            pilot_publication_service.build_candidate(
                session_id, actor=request.user, expected_revision=expected_revision,
            )
            messages.success(request, "Candidato versionado atualizado a partir das evidências atuais.")
        elif action == "publish":
            candidate_id = int(request.POST.get("candidate_id", "0"))
            pilot_publication_service.publish_candidate(
                session_id, candidate_id, actor=request.user, expected_revision=expected_revision,
                acknowledged_documents=acknowledged,
            )
            messages.success(request, "Publicação registrada. A revisão médica permanece explícita.")
        elif action == "withdraw":
            pilot_publication_service.withdraw_publication(
                session_id, int(request.POST.get("publication_id", "0")), actor=request.user,
                expected_revision=expected_revision,
                expected_publication_revision=int(request.POST.get("publication_revision", "0")),
                reason=request.POST.get("reason", ""),
            )
            messages.success(request, "Publicação retirada; o histórico foi preservado.")
        elif action in {"review-start", "review-correct", "review-complete"}:
            mapped = {"review-start": "start", "review-correct": "correct", "review-complete": "complete"}[action]
            pilot_publication_service.review_action(
                session_id, int(request.POST.get("publication_id", "0")), actor=request.user,
                expected_revision=expected_revision,
                publication_revision=int(request.POST.get("publication_revision", "0")),
                expected_review_revision=int(request.POST.get("review_revision", "-1")),
                action=mapped,
                item_key=request.POST.get("item_key") if mapped == "correct" else None,
                replacement=request.POST.get("replacement") if mapped == "correct" else None,
                reason=request.POST.get("reason") if mapped == "correct" else None,
                acknowledged_documents=acknowledged if mapped == "complete" else [],
            )
            messages.success(request, {
                "start": "Revisão médica iniciada para esta versão.",
                "correct": "Correção registrada sem alterar o conteúdo original publicado.",
                "complete": "Revisão concluída para esta versão específica.",
            }[mapped])
        else:
            return JsonResponse({"ok": False, "code": "invalid_contract"}, status=400)
    except PermissionDenied:
        raise
    except (ValueError, TypeError, pilot_publication_service.PilotPublicationError,
            pilot_publication_service.PilotContractError) as error:
        code = getattr(error, "code", "invalid_contract")
        message = error.messages[0] if isinstance(error, ValidationError) else "Dados inválidos para a operação."
        return JsonResponse({"ok": False, "code": code, "message": message}, status=409)
    return redirect("preconsultas:pilot_publication", session_id=session_id)
