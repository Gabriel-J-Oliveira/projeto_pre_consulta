"""Reception-facing Aurora operations over the existing Django domain."""
from datetime import datetime, timedelta
import hashlib
import hmac
import json
import re
import unicodedata
from uuid import UUID, uuid4

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from .models import (
    AuroraAppointmentSubmission, Clinic, Consultation, ConsentEvidence, Doctor, InterviewSession, OperationalEvent, Patient,
    PatientClinic, PilotDocumentVersion, PilotWhatsAppInvite, PilotWhatsAppOperationalEvent,
    PilotWhatsAppTestContactAuthorization,
    ReceptionActivity,
)
from .permissions import reception_clinics
from .phone_numbers import PhoneNumberError, normalize_phone as canonical_phone, phone_identity
from .interview_progress import project_interview_progress


class ReceptionInputError(ValueError):
    pass


def allowed_clinics(actor):
    return reception_clinics(actor)


def normalize_name(value):
    return " ".join(unicodedata.normalize("NFKC", str(value or "")).split()).casefold()


def normalize_phone(value):
    try:
        return canonical_phone(value)
    except PhoneNumberError:
        raise ReceptionInputError("Informe um WhatsApp válido, com DDD e número completo.") from None


def _appointment_submission_digest(payload):
    fields = ("patient_id", "patient_name", "phone", "duplicate_choice", "clinic_id", "doctor_id",
              "date", "time", "duration_minutes", "contact_lead_hours", "appointment_type",
              "test_contact_authorized")
    canonical = json.dumps({key: str(payload.get(key) or "") for key in fields},
                           sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), canonical, hashlib.sha256).hexdigest()


def _enqueue_whatsapp_invite(invite_id):
    # This callback runs after the booking transaction commits. The periodic
    # worker poll remains a recovery path if the broker is briefly unavailable.
    from infra.e2.worker import dispatch_whatsapp_invite

    dispatch_whatsapp_invite.delay(invite_id)


def patient_scope(clinics):
    """Current direct links plus legacy consultation links, always clinic filtered."""
    return Patient.objects.filter(
        Q(clinic_links__clinic__in=clinics) | Q(consultation__clinic__in=clinics)
    ).distinct()


def find_patient_candidates(*, name, phone, clinics, exclude_id=None):
    normalized = normalize_name(name)
    digits = normalize_phone(phone)
    if not normalized:
        return []
    base = patient_scope(clinics).only("id", "name", "phone").order_by("pk")
    if exclude_id:
        base = base.exclude(pk=exclude_id)
    # Use the final four digits as a portable index-friendly prefilter (these
    # remain contiguous in supported phone formats), then compare the full
    # normalized values so the suffix alone never causes a duplicate match.
    base = base.filter(phone__icontains=digits[-4:])
    return [patient for patient in base.iterator()
            if normalize_name(patient.name) == normalized
            and phone_identity(patient.phone) == digits]


def patient_search_ids(query, clinics):
    """Match a partial phone query against normalized, clinic-scoped legacy values."""
    digits = re.sub(r"\D", "", str(query or ""))
    if len(digits) < 4:
        return []
    return [patient.pk for patient in patient_scope(clinics).only("id", "phone").iterator()
            if digits in re.sub(r"\D", "", patient.phone)
            or (phone_identity(patient.phone) and digits in phone_identity(patient.phone))]


def _patient_in_clinic(patient, clinic, clinics):
    if clinic.pk not in {item.pk for item in clinics}:
        return False
    return (PatientClinic.objects.filter(patient=patient, clinic=clinic).exists()
            or patient.consultation_set.filter(clinic=clinic).exists())


def _json_time(value):
    return timezone.localtime(value).isoformat() if value else None


def _session_projection(consultation):
    session = (InterviewSession.objects.filter(consultation=consultation)
               .order_by("-pk").first())
    invite = None
    if session:
        invite = PilotWhatsAppInvite.objects.filter(session=session).first()
    state_map = {
        "created": "Preparação pendente",
        "awaiting_acceptance": "Aguardando aceite",
        "in_progress": "Em coleta",
        "awaiting_confirmation": "Aguardando confirmação",
        "paused": "Pausada pelo paciente",
        "completed": "Pré-consulta concluída",
        "declined": "Participação recusada",
        "cancelled": "Pré-consulta cancelada",
    }
    if not session:
        operational = {
            Consultation.STATUS_READY: "Em acompanhamento",
            Consultation.STATUS_IN_PROGRESS: "Em coleta",
            Consultation.STATUS_NOT_STARTED: "Agendada",
            Consultation.STATUS_INCOMPLETE: "Pré-consulta incompleta",
            Consultation.STATUS_CONSENT_DECLINED: "Participação recusada",
            Consultation.STATUS_AWAITING_CONSENT: "Aguardando consentimento",
            Consultation.STATUS_AWAITING_PATIENT: "Aguardando confirmação",
            Consultation.STATUS_COMPLETED: "Pré-consulta concluída",
            Consultation.STATUS_CANCELLED: "Pré-consulta cancelada",
        }.get(consultation.status, "Em acompanhamento")
        return session, invite, operational
    operational = state_map.get(session.state, "Em acompanhamento")
    if session.state == "created" and invite:
        operational = {
            "pending": "Convite na fila", "sending": "Enviando convite",
            "retry": "Aguardando nova tentativa", "failed": "Falha no envio",
            "uncertain": "Conferir resultado do envio", "accepted": "Aguardando aceite",
        }.get(invite.state, operational)
    return session, invite, operational


def _document_state(session):
    if not session:
        return "Sem solicitação"
    versions = PilotDocumentVersion.objects.filter(document__session=session)
    if not versions.exists():
        return "Sem solicitação"
    states = set(versions.values_list("state", flat=True))
    if states & {"failed", "invalid", "rejected"}:
        return "Conferir documento"
    if states & {"queued", "processing"}:
        return "Em processamento"
    if states and states <= {"completed", "succeeded", "accepted"}:
        return "Recebido"
    return "Pendente"


def _progress(session):
    return project_interview_progress(session)


def serialize_appointment(consultation, *, include_phone=True):
    session, invite, operational = _session_projection(consultation)
    progress = project_interview_progress(session)
    patient = consultation.patient
    phone = patient.phone if include_phone else patient.masked_phone
    consent = (ConsentEvidence.objects.filter(consultation=consultation)
               .order_by("-occurred_at", "-pk").first())
    return {
        "id": consultation.pk,
        "patient_id": patient.pk,
        "patient": patient.name,
        "phone": phone,
        "doctor_id": consultation.doctor_id,
        "doctor": consultation.doctor.name,
        "clinic_id": consultation.clinic_id,
        "clinic": consultation.clinic.name,
        "date": timezone.localtime(consultation.scheduled_for).date().isoformat(),
        "time": timezone.localtime(consultation.scheduled_for).strftime("%H:%M"),
        "scheduled_for": _json_time(consultation.scheduled_for),
        "duration": consultation.duration_minutes,
        "type": consultation.appointment_type,
        "appointment_cancelled": consultation.appointment_status == Consultation.APPOINTMENT_CANCELLED,
        "priority": consultation.reception_priority,
        "status": operational,
        "progress": progress["percent"],
        "current_stage": progress["current_stage"],
        "completed_stages": progress["completed_count"],
        "pending_stages": progress["pending_count"],
        "total_stages": progress["total_stages"],
        "document_status": _document_state(session),
        "invite_status": {
            "pending": "Convite na fila", "sending": "Enviando convite",
            "retry": "Aguardando nova tentativa", "failed": "Falha no envio",
            "uncertain": "Conferir resultado do envio", "accepted": "Aguardando aceite",
        }.get(invite.state, "Não enviado") if invite else "Não enviado",
        "consent_status": ({ConsentEvidence.ACCEPTED: "Aceite registrado",
                            ConsentEvidence.DECLINED: "Recusa registrada"}.get(
                                consent.manifestation, "Aguardando") if consent else "Aguardando"),
        "has_interview": bool(session),
        "invite_recovery_available": bool(invite and invite.state == "uncertain" and not invite.recovery_used
                                           and session.state == "created"),
        "contact_lead_hours": consultation.contact_lead_hours,
    }


def appointment_queryset(clinics):
    # The doctor's relationship must match the consultation's own clinic, not
    # merely any other clinic the reception user happens to be allowed to view.
    return (Consultation.objects.filter(clinic__in=clinics, doctor__clinics=F("clinic_id"))
            .select_related("patient", "doctor", "clinic")
            .order_by("scheduled_for", "pk"))


def _activity(*, patient, consultation, clinic, actor, kind, data=None):
    return ReceptionActivity.objects.create(
        patient=patient, consultation=consultation, clinic=clinic, actor=actor,
        kind=kind, data=data or {},
    )


def patient_payload(patient, *, clinics):
    scoped_consultations = appointment_queryset(clinics).filter(patient=patient)
    appointments = [serialize_appointment(item) for item in scoped_consultations]
    histories = []
    for activity in patient.reception_activities.filter(clinic__in=clinics).select_related("clinic", "actor")[:30]:
        summary = dict(ReceptionActivity.KIND_CHOICES).get(activity.kind, "Atualização")
        if activity.kind == ReceptionActivity.CONTACT_RECORDED:
            summary = {
                "completed": "Contato realizado", "no_answer": "Sem resposta",
                "callback": "Retorno combinado", "wrong_number": "Número incorreto",
            }.get(activity.data.get("result"), "Contato registrado")
        histories.append({"kind": activity.kind, "label": summary,
                          "occurred_at": _json_time(activity.occurred_at),
                          "clinic": activity.clinic.name,
                          "actor": activity.actor.get_full_name() or activity.actor.get_username()})
    return {
        "id": patient.pk, "name": patient.name, "phone": patient.phone,
        "consultation_count": len(appointments), "appointments": appointments,
        "activities": histories,
    }


def _parse_datetime(date_text, time_text):
    try:
        date_value = datetime.strptime(date_text, "%Y-%m-%d").date()
        time_value = datetime.strptime(time_text, "%H:%M").time()
    except (TypeError, ValueError):
        raise ReceptionInputError("Informe uma data e um horário válidos.") from None
    value = datetime.combine(date_value, time_value)
    return timezone.make_aware(value, timezone.get_current_timezone())


def _validate_schedule_scope(*, clinic_id, doctor_id, clinics):
    clinic = Clinic.objects.filter(pk=clinic_id, pk__in=clinics).first()
    if clinic is None:
        raise PermissionDenied
    doctor = Doctor.objects.filter(pk=doctor_id, clinics=clinic).first()
    if doctor is None:
        raise ReceptionInputError("O profissional não está vinculado à unidade selecionada.")
    return clinic, doctor


def _validate_selection(*, clinic_id, doctor_id, patient_id, clinics):
    clinic, doctor = _validate_schedule_scope(clinic_id=clinic_id, doctor_id=doctor_id, clinics=clinics)
    patient = patient_scope(clinics).filter(pk=patient_id).first()
    if patient is None:
        raise PermissionDenied
    return patient, clinic, doctor


@transaction.atomic
def save_patient(*, actor, clinics, patient_id=None, name, phone, clinic_id,
                 duplicate_choice=None):
    name = " ".join(unicodedata.normalize("NFKC", str(name or "")).split())
    if not name or len(name) > 160:
        raise ReceptionInputError("Informe o nome completo do paciente.")
    phone = normalize_phone(phone)
    clinic = Clinic.objects.filter(pk=clinic_id, pk__in=clinics).first()
    if clinic is None:
        raise PermissionDenied
    # Serialize duplicate checks in the reception's authorized clinic scope.
    list(Clinic.objects.select_for_update().filter(pk__in=clinics).order_by("pk").values_list("pk", flat=True))
    patient = None
    if patient_id:
        if not patient_scope(clinics).filter(pk=patient_id).exists():
            raise PermissionDenied
        patient = Patient.objects.select_for_update().filter(pk=patient_id).first()
        if patient is None or not _patient_in_clinic(patient, clinic, clinics):
            raise PermissionDenied
    candidates = find_patient_candidates(name=name, phone=phone, clinics=clinics,
                                         exclude_id=patient.pk if patient else None)
    if candidates:
        if duplicate_choice == "new":
            pass
        elif patient_id:
            raise ReceptionInputError("A edição não mescla cadastros; confirme que deseja manter os registros separados.")
        elif duplicate_choice and duplicate_choice.isdigit():
            chosen = next((item for item in candidates if str(item.pk) == duplicate_choice), None)
            if chosen is None:
                raise ReceptionInputError("A opção de cadastro duplicado não está mais disponível.")
            patient = chosen
        else:
            raise ReceptionInputError("Escolha reutilizar um cadastro ou criar outro explicitamente.")
    if patient is None:
        patient = Patient.objects.create(name=name, phone=phone)
        patient.clinics.add(clinic, through_defaults={"created_by": actor})
        _activity(patient=patient, consultation=None, clinic=clinic, actor=actor,
                  kind=ReceptionActivity.PATIENT_CREATED)
        return patient, "created"
    patient.name = name
    patient.phone = phone
    patient.save(update_fields=["name", "phone"])
    if not PatientClinic.objects.filter(patient=patient, clinic=clinic).exists():
        patient.clinics.add(clinic, through_defaults={"created_by": actor})
    _activity(patient=patient, consultation=None, clinic=clinic, actor=actor,
              kind=ReceptionActivity.PATIENT_UPDATED)
    return patient, "updated"


@transaction.atomic
def save_appointment(*, actor, clinics, payload):
    appointment_id = payload.get("id")
    submission = None
    if not appointment_id:
        try:
            request_key = UUID(str(payload.get("idempotency_key") or ""))
        except (TypeError, ValueError, AttributeError):
            raise ReceptionInputError("Atualize o formulário e tente salvar novamente.") from None
        digest = _appointment_submission_digest(payload)
        submission, created_submission = AuroraAppointmentSubmission.objects.get_or_create(
            request_key=request_key,
            defaults={"actor": actor, "payload_digest": digest},
        )
        if not created_submission:
            # The optional consultation FK makes select_related() an outer
            # join. PostgreSQL cannot apply FOR UPDATE to its nullable side;
            # lock only the idempotency row, then load the scoped consultation
            # below after checking the submission.
            submission = AuroraAppointmentSubmission.objects.select_for_update().get(pk=submission.pk)
            if submission.actor_id != actor.pk or not hmac.compare_digest(submission.payload_digest, digest):
                raise ReceptionInputError("Este envio já foi utilizado para outro agendamento.")
            if submission.consultation_id is None:
                raise ReceptionInputError("O agendamento ainda está sendo processado. Tente atualizar.")
            consultation = appointment_queryset(clinics).select_related("patient").filter(
                pk=submission.consultation_id,
            ).first()
            if consultation is None:
                raise PermissionDenied
            if payload.get("test_contact_authorized") is True:
                invite = submission.invite
                if invite is None or invite.session.consultation_id != consultation.pk:
                    raise ReceptionInputError("A intenção de convite deste envio não está disponível.")
                if invite.state == "pending":
                    transaction.on_commit(
                        lambda invite_id=invite.pk: _enqueue_whatsapp_invite(invite_id), robust=True,
                    )
            return consultation, "reused"
    if appointment_id:
        consultation = appointment_queryset(clinics).select_for_update().filter(pk=appointment_id).first()
        if consultation is None:
            raise PermissionDenied
        if consultation.appointment_status == Consultation.APPOINTMENT_CANCELLED:
            raise ReceptionInputError("Reative a consulta somente por um novo agendamento explícito.")
    else:
        consultation = None
    patient_id = payload.get("patient_id")
    patient_name = payload.get("patient_name")
    phone = payload.get("phone")
    clinic_id = payload.get("clinic_id")
    doctor_id = payload.get("doctor_id")
    if patient_id:
        patient, clinic, doctor = _validate_selection(
            clinic_id=clinic_id, doctor_id=doctor_id, patient_id=patient_id, clinics=clinics,
        )
        if not _patient_in_clinic(patient, clinic, clinics):
            raise PermissionDenied
    elif consultation is None:
        patient = None
        clinic, doctor = _validate_schedule_scope(clinic_id=clinic_id, doctor_id=doctor_id, clinics=clinics)
    else:
        patient = consultation.patient
        scoped_patient, clinic, doctor = _validate_selection(
            clinic_id=clinic_id, doctor_id=doctor_id, patient_id=patient.pk, clinics=clinics,
        )
        patient = scoped_patient

    appointment_type = str(payload.get("appointment_type") or "Consulta clínica").strip()
    if not appointment_type or len(appointment_type) > 100:
        raise ReceptionInputError("Informe o tipo do atendimento.")
    try:
        duration = int(payload.get("duration_minutes", 30))
        lead = int(payload.get("contact_lead_hours", 48))
    except (TypeError, ValueError):
        raise ReceptionInputError("Duração ou antecedência inválida.") from None
    if duration not in {15, 20, 30, 40, 45, 60, 90} or lead not in {24, 48, 72}:
        raise ReceptionInputError("Duração ou antecedência inválida.")
    scheduled_for = _parse_datetime(payload.get("date"), payload.get("time"))
    test_contact_authorized = payload.get("test_contact_authorized") is True
    if test_contact_authorized:
        from .whatsapp import test_automation_enabled
        if not test_automation_enabled():
            raise ReceptionInputError("Convites automáticos de teste estão desativados neste ambiente.")
        if consultation is not None:
            raise ReceptionInputError("O convite automático está disponível somente ao criar um novo agendamento.")
    if patient is None:
        if not patient_name:
            raise ReceptionInputError("Selecione um paciente ou informe um novo cadastro.")
        # Patient creation and appointment creation share this transaction.
        patient, result = save_patient(
            actor=actor, clinics=clinics, name=patient_name, phone=phone,
            clinic_id=clinic.pk, duplicate_choice=payload.get("duplicate_choice"),
        )
    else:
        result = "reused"
    # Serialize bookings for the selected patient and doctor before checking
    # availability so concurrent requests cannot reserve the same slot.
    patient = Patient.objects.select_for_update().get(pk=patient.pk)
    doctor = Doctor.objects.select_for_update().get(pk=doctor.pk)
    # The UI can preview availability, but the authoritative collision check is
    # repeated here inside the write transaction for both create and reschedule.
    window_start = scheduled_for - timedelta(minutes=90)
    window_end = scheduled_for + timedelta(minutes=duration)
    nearby = Consultation.objects.filter(
        appointment_status=Consultation.APPOINTMENT_SCHEDULED,
    ).filter(
        Q(doctor=doctor) | Q(patient=patient),
    ).filter(
        scheduled_for__gte=window_start,
        scheduled_for__lt=window_end,
    ).exclude(pk=consultation.pk if consultation else None).select_related("patient")
    for other in nearby:
        other_end = other.scheduled_for + timedelta(minutes=other.duration_minutes)
        if scheduled_for < other_end and other.scheduled_for < window_end and (
            other.doctor_id == doctor.pk or other.patient_id == patient.pk
        ):
            raise ReceptionInputError("Este horário conflita com outra consulta do profissional ou paciente.")
    if consultation:
        previous = consultation.scheduled_for
        changed = any([
            previous != scheduled_for, consultation.doctor_id != doctor.pk,
            consultation.clinic_id != clinic.pk, consultation.patient_id != patient.pk,
            consultation.duration_minutes != duration,
            consultation.appointment_type != appointment_type,
        ])
        if changed and consultation.interviews.exists():
            if (consultation.doctor_id != doctor.pk or consultation.clinic_id != clinic.pk
                    or consultation.patient_id != patient.pk):
                raise ReceptionInputError(
                    "Não é possível transferir uma consulta com histórico de pré-consulta. "
                    "Cancele e crie um novo agendamento."
                )
            from . import whatsapp
            try:
                whatsapp.cancel_consultation_interviews(
                    consultation.pk, actor=actor,
                    reason="Pré-consulta encerrada porque o horário foi reagendado.",
                )
            except whatsapp.ChannelError as error:
                if str(error) == "dispatch_in_progress":
                    raise ReceptionInputError(
                        "Há uma mensagem em processamento. Atualize o acompanhamento e tente reagendar novamente."
                    ) from None
                raise ReceptionInputError("Não foi possível encerrar a pré-consulta para reagendar.") from None
        consultation.patient, consultation.doctor, consultation.clinic = patient, doctor, clinic
        consultation.scheduled_for = scheduled_for
        consultation.duration_minutes = duration
        consultation.appointment_type = appointment_type
        consultation.contact_lead_hours = lead
        consultation.save(update_fields=["patient", "doctor", "clinic", "scheduled_for", "duration_minutes",
                                         "appointment_type", "contact_lead_hours"])
        if not PatientClinic.objects.filter(patient=patient, clinic=clinic).exists():
            patient.clinics.add(clinic, through_defaults={"created_by": actor})
        if changed:
            _activity(patient=patient, consultation=consultation, clinic=clinic, actor=actor,
                      kind=ReceptionActivity.APPOINTMENT_RESCHEDULED,
                      data={"date": scheduled_for.date().isoformat(), "time": scheduled_for.strftime("%H:%M")})
        if test_contact_authorized:
            _authorize_and_queue_test_invitation(
                consultation=consultation, actor=actor, patient=patient, clinic=clinic,
            )
        return consultation, result
    consultation = Consultation.objects.create(
        slug=f"aurora-{uuid4().hex[:20]}", patient=patient, doctor=doctor, clinic=clinic,
        scheduled_for=scheduled_for, duration_minutes=duration, appointment_type=appointment_type,
        contact_lead_hours=lead, status=Consultation.STATUS_NOT_STARTED,
        appointment_status=Consultation.APPOINTMENT_SCHEDULED,
    )
    if not PatientClinic.objects.filter(patient=patient, clinic=clinic).exists():
        patient.clinics.add(clinic, through_defaults={"created_by": actor})
    now = timezone.now()
    OperationalEvent.objects.create(
        consultation=consultation, event_key=f"{consultation.slug}-created", kind=OperationalEvent.KIND_CREATED,
        occurred_at=now, detail="Agendamento registrado pela recepção.", actor=actor, origin="reception",
    )
    _activity(patient=patient, consultation=consultation, clinic=clinic, actor=actor,
              kind=ReceptionActivity.APPOINTMENT_CREATED,
              data={"date": scheduled_for.date().isoformat(), "time": scheduled_for.strftime("%H:%M")})
    if submission is not None:
        submission.consultation = consultation
        submission.save(update_fields=["consultation"])
    if test_contact_authorized:
        invite_id = _authorize_and_queue_test_invitation(
            consultation=consultation, actor=actor, patient=patient, clinic=clinic,
        )
        if submission is not None:
            submission.invite_id = invite_id
            submission.save(update_fields=["invite"])
    return consultation, result


def _authorize_and_queue_test_invitation(*, consultation, actor, patient, clinic):
    """Persist the operator's per-appointment test opt-in, then queue one invite."""
    from . import whatsapp
    from .whatsapp_evolution import EvolutionConfig, TransportError

    if not whatsapp.test_automation_enabled():
        raise ReceptionInputError("Convites automáticos de teste estão desativados neste ambiente.")
    try:
        config = EvolutionConfig.load()
    except TransportError:
        config = None
    if config is None:
        raise ReceptionInputError("O canal de teste WhatsApp não está configurado.")
    authorization, created = PilotWhatsAppTestContactAuthorization.objects.get_or_create(
        consultation=consultation,
        defaults={"patient": patient, "clinic": clinic, "instance": config.instance,
                  "authorized_by": actor, "participant_authorized": True},
    )
    if (not created and (authorization.patient_id != patient.pk or authorization.clinic_id != clinic.pk
                         or authorization.instance != config.instance
                         or not authorization.participant_authorized)):
        raise ReceptionInputError("A autorização de contato de teste não corresponde a esta consulta.")
    try:
        session_id, invite_id = whatsapp.start_from_consultation(
            consultation.pk, actor=actor, recipient=patient.phone, config=config, send_authorized=True,
        )
    except (PermissionDenied, whatsapp.ChannelError):
        raise ReceptionInputError("Não foi possível preparar a pré-consulta automática para esta consulta.") from None
    # The dispatch task claims the invite under a database lock. Repeated
    # submissions and worker redelivery therefore cannot produce two sends.
    transaction.on_commit(lambda invite_id=invite_id: _enqueue_whatsapp_invite(invite_id), robust=True)
    return invite_id


@transaction.atomic
def cancel_appointment(*, actor, clinics, appointment_id):
    consultation = appointment_queryset(clinics).select_for_update().filter(pk=appointment_id).first()
    if consultation is None:
        raise PermissionDenied
    from . import whatsapp
    try:
        whatsapp.cancel_consultation_interviews(
            consultation.pk, actor=actor, reason="Pré-consulta encerrada pelo cancelamento do agendamento.",
        )
    except whatsapp.ChannelError as error:
        if str(error) == "dispatch_in_progress":
            raise ReceptionInputError(
                "Há uma mensagem em processamento. Atualize o acompanhamento e tente cancelar novamente."
            ) from None
        raise ReceptionInputError("Não foi possível encerrar a pré-consulta deste agendamento.") from None
    if consultation.appointment_status != Consultation.APPOINTMENT_CANCELLED:
        consultation.appointment_status = Consultation.APPOINTMENT_CANCELLED
        consultation.save(update_fields=["appointment_status"])
        OperationalEvent.objects.create(
            consultation=consultation, event_key=f"appt-cancel-{uuid4().hex}",
            kind=OperationalEvent.KIND_CREATED, occurred_at=timezone.now(),
            detail="Agendamento cancelado pela recepção.", actor=actor, origin="reception",
        )
        _activity(patient=consultation.patient, consultation=consultation, clinic=consultation.clinic,
                  actor=actor, kind=ReceptionActivity.APPOINTMENT_CANCELLED,
                  data={"date": timezone.localtime(consultation.scheduled_for).date().isoformat(),
                        "time": timezone.localtime(consultation.scheduled_for).strftime("%H:%M")})
    return consultation


@transaction.atomic
def set_appointment_priority(*, actor, clinics, appointment_id, enabled):
    if not isinstance(enabled, bool):
        raise ReceptionInputError("Informe uma prioridade válida.")
    consultation = appointment_queryset(clinics).select_for_update().filter(pk=appointment_id).first()
    if consultation is None:
        raise PermissionDenied
    if consultation.appointment_status == Consultation.APPOINTMENT_CANCELLED:
        raise ReceptionInputError("Uma consulta cancelada não pode receber prioridade.")
    if consultation.reception_priority == enabled:
        return consultation
    consultation.reception_priority = enabled
    consultation.save(update_fields=["reception_priority"])
    _activity(patient=consultation.patient, consultation=consultation, clinic=consultation.clinic,
              actor=actor, kind=ReceptionActivity.PRIORITY_CHANGED,
              data={"enabled": enabled})
    return consultation


@transaction.atomic
def prepare_appointment_reminder(*, actor, clinics, appointment_id):
    consultation = appointment_queryset(clinics).select_for_update().filter(pk=appointment_id).first()
    if consultation is None:
        raise PermissionDenied
    if consultation.appointment_status == Consultation.APPOINTMENT_CANCELLED:
        raise ReceptionInputError("Não é possível preparar lembrete para consulta cancelada.")
    _activity(patient=consultation.patient, consultation=consultation, clinic=consultation.clinic,
              actor=actor, kind=ReceptionActivity.REMINDER_PREPARED)
    return consultation


@transaction.atomic
def record_contact(*, actor, clinics, patient_id, clinic_id, result, consultation_id=None):
    allowed_results = {"completed", "no_answer", "callback", "wrong_number"}
    if result not in allowed_results:
        raise ReceptionInputError("Escolha um resultado de contato disponível.")
    if not patient_scope(clinics).filter(pk=patient_id).exists():
        raise PermissionDenied
    patient = Patient.objects.select_for_update().filter(pk=patient_id).first()
    clinic = Clinic.objects.filter(pk=clinic_id, pk__in=clinics).first()
    if patient is None or clinic is None or not _patient_in_clinic(patient, clinic, clinics):
        raise PermissionDenied
    consultation = None
    if consultation_id:
        consultation = appointment_queryset(clinics).filter(pk=consultation_id, patient=patient).first()
        if consultation is None:
            raise PermissionDenied
    _activity(patient=patient, consultation=consultation, clinic=clinic, actor=actor,
              kind=ReceptionActivity.CONTACT_RECORDED, data={"result": result})
    return patient


def operational_timeline(consultation, *, clinics):
    """Timeline maps stored events to safe reception labels; never returns event.detail."""
    result = []
    for event in consultation.operational_events.filter(origin="reception").select_related("actor"):
        label = {
            "appointment_rescheduled": "Consulta reagendada",
            "appointment_cancelled": "Consulta cancelada",
            "contact_recorded": "Contato registrado",
        }.get(event.kind)
        if label:
            result.append({"label": label, "occurred_at": _json_time(event.occurred_at)})
    for activity in consultation.reception_activities.select_related("actor"):
        label = dict(ReceptionActivity.KIND_CHOICES).get(activity.kind, "Atualização")
        if activity.kind == ReceptionActivity.PRIORITY_CHANGED:
            label = "Prioridade marcada" if activity.data.get("enabled") else "Prioridade removida"
        if activity.kind == ReceptionActivity.CONTACT_RECORDED:
            label = {
                "completed": "Contato realizado", "no_answer": "Sem resposta",
                "callback": "Retorno combinado", "wrong_number": "Número incorreto",
            }.get(activity.data.get("result"), "Contato registrado")
        result.append({"label": label, "occurred_at": _json_time(activity.occurred_at)})
    events = consultation.pilot_wa_events.all()
    interaction_outbounds = set(events.filter(kind="outbound_response_observed", outbound__isnull=False)
                                 .values_list("outbound_id", flat=True))
    for event in events:
        # A later authenticated answer proves interaction with this exact prompt.
        # Keep the original uncertain receipt in its audit records, while removing
        # the now-resolved attention badge from the reception timeline.
        if event.kind == "delivery_attention" and event.outbound_id in interaction_outbounds:
            continue
        label = dict(PilotWhatsAppOperationalEvent.KIND_CHOICES).get(event.kind, "Atualização da pré-consulta")
        label = {
            "semantic_processing": "Interpretação em andamento",
            "semantic_waiting_provider": "Aguardando disponibilidade da interpretação",
            "semantic_attention": "Interpretação requer atenção",
            "semantic_recovered": "Interpretação recuperada",
        }.get(event.kind, label)
        if (event.kind == "delivery_attention" and event.outbound_id is None
                and events.filter(kind__in=("inbound_processed", "interview_started"),
                                  occurred_at__gt=event.occurred_at).exists()):
            # A later authenticated response resolves the active follow-up, but
            # does not change or upgrade the original provider receipt.
            label = "Envio incerto; resposta posterior recebida"
        result.append({"label": label, "occurred_at": _json_time(event.occurred_at)})
    result.sort(key=lambda item: item["occurred_at"] or "", reverse=True)
    return result[:30]
