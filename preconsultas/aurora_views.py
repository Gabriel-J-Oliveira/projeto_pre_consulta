"""JSON endpoints and SPA entry point for the approved Aurora reception UI."""
import json
from datetime import date, timedelta, datetime, time

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from . import aurora_services as service
from .models import (Clinic, Doctor, Patient, PatientClinic,
                     PilotConversationalAIDemoContactPolicyEvent,
                     PilotWhatsAppInvite, PilotWhatsAppTestContactAuthorization)


MAX_JSON_BYTES = 16_384


def _payload(request):
    if request.content_type != "application/json" or len(request.body) > MAX_JSON_BYTES:
        raise service.ReceptionInputError("Requisição inválida.")
    try:
        value = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        raise service.ReceptionInputError("Requisição inválida.") from None
    if not isinstance(value, dict):
        raise service.ReceptionInputError("Requisição inválida.")
    return value


def _safe_response(view):
    """Convert domain errors to small, non-sensitive JSON responses."""
    def wrapper(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except PermissionDenied:
            return JsonResponse({"error": "forbidden"}, status=403)
        except service.ReceptionInputError as error:
            return JsonResponse({"error": str(error)}, status=400)
    wrapper.__name__ = view.__name__
    return wrapper


@login_required
@require_GET
@_safe_response
def aurora_reception(request):
    # In the explicitly enabled homologation-only test mode, a Django
    # superuser may open the shell for the isolated identity task card. The
    # reception data APIs remain clinic-scoped and do not grant clinical access.
    from .whatsapp import test_automation_enabled, test_identity_link_enabled
    test_admin = (request.user.is_active and request.user.is_staff
                  and request.user.is_superuser and test_identity_link_enabled())
    if not test_admin:
        try:
            service.allowed_clinics(request.user)
        except PermissionDenied:
            if _demo_policy_ui_enabled(request.user):
                return redirect("aurora-ai-demo-contact-policy")
            raise
    if request.path.startswith("/recepcao/"):
        return redirect("aurora-home")
    return render(request, "preconsultas/aurora_reception_astra.html", {
        "test_automation_enabled": test_automation_enabled(),
        "test_identity_link_enabled": test_identity_link_enabled(),
        "ai_demo_policy_ui_enabled": _demo_policy_ui_enabled(request.user),
    })


@login_required
@_safe_response
def legacy_reception_compat(request):
    """Keep the legacy endpoint authenticated while moving its page to Aurora.

    Existing POST integrations keep their established Django service and
    validation path. A browser GET is redirected to the official interface.
    """
    if request.method == "GET":
        return aurora_reception(request)
    if request.method == "POST":
        from .views import reception_preconsultations
        return reception_preconsultations(request)
    return JsonResponse({"error": "method_not_allowed"}, status=405)


def _demo_policy_ui_enabled(actor):
    from .ai_session_gate import demo_contact_policy_ui_enabled
    return demo_contact_policy_ui_enabled(actor)


def _has_reception_scope(actor):
    try:
        return service.allowed_clinics(actor).exists()
    except PermissionDenied:
        return False


@login_required
@require_GET
def aurora_ai_demo_contact_policy(request):
    if not _demo_policy_ui_enabled(request.user):
        raise PermissionDenied
    return render(request, "preconsultas/aurora_ai_contact_policy.html", {
        "operator": request.user.get_full_name() or request.user.get_username(),
        "can_open_reception": _has_reception_scope(request.user),
    })


@login_required
@require_GET
@_safe_response
def api_ai_demo_contact_policy(request):
    if not _demo_policy_ui_enabled(request.user):
        return JsonResponse({"error": "not_found"}, status=404)
    from .whatsapp_evolution import EvolutionConfig
    config = EvolutionConfig.load()
    if config is None:
        return JsonResponse({"error": "canal_indisponivel"}, status=503)
    clinics = list(Clinic.objects.order_by("name", "pk"))
    current = {}
    events = PilotConversationalAIDemoContactPolicyEvent.objects.select_related(
        "patient", "clinic", "operator",
    ).order_by("-pk")
    for event in events:
        key = (event.patient_id, event.clinic_id, event.instance)
        current.setdefault(key, event)
    policy_rows = []
    for event in current.values():
        if event.instance != config.instance:
            continue
        policy_rows.append({
            "patient_id": event.patient_id,
            "patient": event.patient.name,
            "clinic_id": event.clinic_id,
            "clinic": event.clinic.name,
            "phone": event.patient.masked_phone,
            "enabled": event.enabled,
            "operator": event.operator.get_full_name() or event.operator.get_username(),
            "reason": event.reason,
            "created_at": event.created_at.isoformat(),
        })
    eligible = []
    seen = set()
    authorizations = PilotWhatsAppTestContactAuthorization.objects.filter(
        instance=config.instance, participant_authorized=True,
    ).select_related("patient", "clinic").order_by("patient__name", "clinic__name", "pk")
    for authorization in authorizations:
        patient, clinic = authorization.patient, authorization.clinic
        key = (patient.pk, clinic.pk)
        if key in seen:
            continue
        seen.add(key)
        matches = False
        for recipient in PilotWhatsAppInvite.objects.filter(
                instance=config.instance, session__consultation__patient=patient,
                session__consultation__clinic=clinic).values_list("recipient", flat=True):
            try:
                if service.normalize_phone(recipient) == service.normalize_phone(patient.phone):
                    matches = True
                    break
            except service.ReceptionInputError:
                continue
        if matches:
            eligible.append({"id": patient.pk, "name": patient.name,
                             "phone": patient.masked_phone, "clinic_id": clinic.pk,
                             "clinic": clinic.name})
    return JsonResponse({"contacts": policy_rows, "eligible": eligible,
                         "instance_label": "Instância de homologação configurada"})


@login_required
@require_POST
@_safe_response
def api_ai_demo_contact_policy_save(request):
    if not _demo_policy_ui_enabled(request.user):
        return JsonResponse({"error": "not_found"}, status=404)
    from .ai_session_gate import set_demo_contact_policy
    from .whatsapp_evolution import EvolutionConfig
    config = EvolutionConfig.load()
    if config is None:
        return JsonResponse({"error": "canal_indisponivel"}, status=503)
    try:
        payload = _payload(request)
        if set(payload) != {"patient_id", "clinic_id", "enabled", "reason", "fictitious_data_confirmed"}:
            return JsonResponse({"error": "requisicao_invalida"}, status=400)
        event = set_demo_contact_policy(
            actor=request.user, patient_id=int(payload["patient_id"]),
            clinic_id=int(payload["clinic_id"]), instance=config.instance,
            enabled=payload["enabled"], reason=payload["reason"],
            fictitious_data_confirmed=payload["fictitious_data_confirmed"],
        )
    except PermissionDenied:
        return JsonResponse({"error": "forbidden"}, status=403)
    except (ValueError, TypeError, ValidationError) as error:
        return JsonResponse({"error": str(error)}, status=400)
    return JsonResponse({"status": "authorized" if event.enabled else "revoked",
                         "event": event.pk, "created_at": event.created_at.isoformat()})


@login_required
@require_GET
@_safe_response
def api_reference(request):
    clinics = list(service.allowed_clinics(request.user).order_by("name"))
    clinic_ids = [item.pk for item in clinics]
    doctors = (Doctor.objects.filter(clinics__in=clinic_ids).distinct().order_by("name"))
    return JsonResponse({
        "clinics": [{"id": item.pk, "name": item.name} for item in clinics],
        "doctors": [{"id": item.pk, "name": item.name,
                     "clinic_ids": list(item.clinics.filter(pk__in=clinic_ids).values_list("pk", flat=True))}
                    for item in doctors],
    })


@login_required
@require_GET
@_safe_response
def api_appointments(request):
    clinics = service.allowed_clinics(request.user)
    today = timezone.localdate()
    try:
        start = date.fromisoformat(request.GET.get("start", (today - timedelta(days=2)).isoformat()))
        end = date.fromisoformat(request.GET.get("end", (today + timedelta(days=35)).isoformat()))
    except ValueError:
        raise service.ReceptionInputError("Período inválido.") from None
    if end < start or (end - start).days > 62:
        raise service.ReceptionInputError("Selecione um período de até 63 dias.")
    start_at = timezone.make_aware(datetime.combine(start, time.min), timezone.get_current_timezone())
    end_at = timezone.make_aware(datetime.combine(end + timedelta(days=1), time.min),
                                 timezone.get_current_timezone())
    queryset = service.appointment_queryset(clinics).filter(scheduled_for__gte=start_at,
                                                             scheduled_for__lt=end_at)
    clinic_id = request.GET.get("clinic", "")
    doctor_id = request.GET.get("doctor", "")
    query = request.GET.get("q", "").strip()[:100]
    if clinic_id:
        queryset = queryset.filter(clinic_id=clinic_id)
    if doctor_id:
        queryset = queryset.filter(doctor_id=doctor_id)
    if query:
        phone_ids = service.patient_search_ids(query, clinics)
        queryset = queryset.filter(Q(patient__name__icontains=query) | Q(patient_id__in=phone_ids))
    items = list(queryset[:501])
    if len(items) > 500:
        raise service.ReceptionInputError("Refine a busca para exibir menos atendimentos.")
    result = []
    for consultation in items:
        item = service.serialize_appointment(consultation)
        item["timeline"] = service.operational_timeline(consultation, clinics=clinics)
        item["whatsapp_start_url"] = reverse("recepcao:whatsapp_start", args=[consultation.pk])
        item["whatsapp_recovery_url"] = reverse("recepcao:whatsapp_recover", args=[consultation.pk])
        item["whatsapp_status_url"] = reverse("recepcao:whatsapp_status", args=[consultation.pk])
        result.append(item)
    return JsonResponse({"appointments": result, "start": start.isoformat(), "end": end.isoformat()})


@login_required
@require_GET
@_safe_response
def api_patients(request):
    clinics = service.allowed_clinics(request.user)
    scope = Q_consultation_clinics(clinics) | Q(clinic_links__clinic__in=clinics)
    clinic_id = request.GET.get("clinic", "")
    if clinic_id:
        if not str(clinic_id).isdigit() or not clinics.filter(pk=clinic_id).exists():
            raise PermissionDenied
        scope = Q(consultation__clinic_id=clinic_id) | Q(clinic_links__clinic_id=clinic_id)
    queryset = service.patient_scope(clinics).annotate(
        appointments_count=Count("consultation", filter=Q_consultation_clinics(clinics), distinct=True),
    ).filter(scope).order_by("name", "pk")
    query = request.GET.get("q", "").strip()[:100]
    if query:
        phone_ids = service.patient_search_ids(query, clinics)
        queryset = queryset.filter(Q(name__icontains=query) | Q(pk__in=phone_ids))
    filter_value = request.GET.get("filter", "all")
    if filter_value == "without_appointments":
        queryset = queryset.filter(appointments_count=0)
    elif filter_value == "duplicates":
        # Compare only identities in the authorized directory, before pagination.
        seen, duplicates = {}, set()
        for pk, name, phone in queryset.values_list("pk", "name", "phone").iterator():
            key = service.normalize_name(name), service.phone_identity(phone)
            if all(key):
                if key in seen:
                    duplicates.update((pk, seen[key]))
                seen[key] = pk
        queryset = queryset.filter(pk__in=duplicates)
    patients = list(queryset[:101])
    if len(patients) > 100:
        patients = patients[:100]
    rows = []
    for patient in patients:
        clinic_ids = set(PatientClinic.objects.filter(patient=patient, clinic__in=clinics)
                         .values_list("clinic_id", flat=True))
        clinic_ids.update(patient.consultation_set.filter(clinic__in=clinics)
                          .values_list("clinic_id", flat=True))
        rows.append({"id": patient.pk, "name": patient.name, "phone": patient.phone,
                     "consultation_count": patient.appointments_count,
                     "clinic_ids": sorted(clinic_ids)})
    return JsonResponse({"patients": rows, "total": len(rows)})


def Q_consultation_clinics(clinics):
    return Q(consultation__clinic__in=clinics)


@login_required
@require_GET
@_safe_response
def api_patient_detail(request, patient_id):
    clinics = service.allowed_clinics(request.user)
    patient = service.patient_scope(clinics).filter(pk=patient_id).first()
    if patient is None:
        return JsonResponse({"error": "not_found"}, status=404)
    payload = service.patient_payload(patient, clinics=clinics)
    clinic_ids = set(PatientClinic.objects.filter(patient=patient, clinic__in=clinics)
                     .values_list("clinic_id", flat=True))
    clinic_ids.update(patient.consultation_set.filter(clinic__in=clinics)
                      .values_list("clinic_id", flat=True))
    payload["clinics"] = list(Clinic.objects.filter(pk__in=clinic_ids).order_by("name")
                               .values("id", "name"))
    return JsonResponse(payload)


@login_required
@require_GET
@_safe_response
def api_duplicates(request):
    clinics = service.allowed_clinics(request.user)
    candidates = service.find_patient_candidates(
        name=request.GET.get("name", ""), phone=request.GET.get("phone", ""), clinics=clinics,
    )
    return JsonResponse({"candidates": [
        {"id": item.pk, "name": item.name, "phone": item.phone}
        for item in candidates[:8]
    ]})


@login_required
@require_POST
@_safe_response
def api_patient_save(request):
    payload = _payload(request)
    clinics = service.allowed_clinics(request.user)
    patient, action = service.save_patient(
        actor=request.user, clinics=clinics, patient_id=payload.get("id"),
        name=payload.get("name"), phone=payload.get("phone"), clinic_id=payload.get("clinic_id"),
        duplicate_choice=str(payload.get("duplicate_choice") or ""),
    )
    return JsonResponse({"patient": service.patient_payload(patient, clinics=clinics), "action": action},
                        status=201 if action == "created" else 200)


@login_required
@require_POST
@_safe_response
def api_appointment_save(request):
    payload = _payload(request)
    appointment, patient_action = service.save_appointment(
        actor=request.user, clinics=service.allowed_clinics(request.user), payload=payload,
    )
    item = service.serialize_appointment(appointment)
    item["timeline"] = service.operational_timeline(appointment, clinics=service.allowed_clinics(request.user))
    item["whatsapp_start_url"] = reverse("recepcao:whatsapp_start", args=[appointment.pk])
    item["whatsapp_recovery_url"] = reverse("recepcao:whatsapp_recover", args=[appointment.pk])
    item["whatsapp_status_url"] = reverse("recepcao:whatsapp_status", args=[appointment.pk])
    return JsonResponse({"appointment": item, "patient_action": patient_action,
                         "whatsapp_invitation_requested": payload.get("test_contact_authorized") is True},
                        status=201)


@login_required
@require_POST
@_safe_response
def api_appointment_cancel(request, appointment_id):
    appointment = service.cancel_appointment(
        actor=request.user, clinics=service.allowed_clinics(request.user), appointment_id=appointment_id,
    )
    return JsonResponse({"appointment": service.serialize_appointment(appointment)})


@login_required
@require_POST
@_safe_response
def api_appointment_priority(request, appointment_id):
    payload = _payload(request)
    appointment = service.set_appointment_priority(
        actor=request.user, clinics=service.allowed_clinics(request.user),
        appointment_id=appointment_id, enabled=payload.get("enabled"),
    )
    return JsonResponse({"appointment": service.serialize_appointment(appointment)})


@login_required
@require_POST
@_safe_response
def api_appointment_reminder(request, appointment_id):
    _payload(request)
    appointment = service.prepare_appointment_reminder(
        actor=request.user, clinics=service.allowed_clinics(request.user),
        appointment_id=appointment_id,
    )
    return JsonResponse({"appointment": service.serialize_appointment(appointment),
                         "status": "prepared_no_message_sent"})


@login_required
@require_POST
@_safe_response
def api_contact_record(request, patient_id):
    payload = _payload(request)
    patient = service.record_contact(
        actor=request.user, clinics=service.allowed_clinics(request.user), patient_id=patient_id,
        clinic_id=payload.get("clinic_id"), result=payload.get("result"),
        consultation_id=payload.get("consultation_id"),
    )
    return JsonResponse({"patient": {"id": patient.pk, "name": patient.name}})
