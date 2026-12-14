"""Read-only, doctor-scoped projection for the Aurora medical workspace."""
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from .models import (
    Consultation, InterviewEvent, InterviewSession, PilotDocument,
    PilotDocumentAttempt, PilotWhatsAppInvite,
)
from .permissions import doctor_consultations


QUESTION_TITLES = {
    "P0": "Consentimento para a demonstração",
    "P1": "Motivo da consulta",
    "P2": "Início e evolução",
    "P3": "Impacto na rotina",
    "P4": "Histórico de saúde",
    "P5": "Medicamentos em uso",
    "P6": "Alergias",
    "P7": "Documentos enviados",
    "P8": "Outras informações",
    "P9": "Confirmação final",
}

FIELD_TITLES = {
    "acceptance": "Participação",
    "reason": "Motivo relatado",
    "onset": "Quando começou",
    "evolution": "Como evoluiu",
    "impact": "Impacto na rotina",
    "history": "Histórico informado",
    "medication_use": "Uso de medicamentos",
    "medication_name": "Medicamento",
    "dose": "Dose informada",
    "frequency": "Frequência informada",
    "allergies": "Alergias informadas",
    "documents_decision": "Decisão sobre documentos",
    "additional_information": "Complemento informado",
    "confirmation": "Confirmação",
}

OUTCOME_LABELS = {
    "answered": "Respondida",
    "partial": "Parcial — falta complementar",
    "unknown": "Paciente não soube informar",
    "declined": "Paciente preferiu não responder",
    "not_applicable": "Não se aplica ao atendimento",
}

SESSION_LABELS = {
    "created": "Preparação pendente",
    "awaiting_acceptance": "Aguardando aceite",
    "in_progress": "Entrevista em andamento",
    "awaiting_confirmation": "Aguardando confirmação final",
    "paused": "Entrevista pausada",
    "completed": "Entrevista concluída",
    "declined": "Participação recusada",
    "cancelled": "Entrevista cancelada",
}


def _event_source_label(event):
    if event.origin == "whatsapp_evolution":
        return "Resposta pelo WhatsApp"
    if event.data.get("interpreter"):
        return "Resposta estruturada com apoio semântico"
    return "Resposta registrada na entrevista"


def _question_rows(session, include_content):
    if not session or not include_content:
        return []
    answers = session.answers or {}
    reference_ids = {
        reference.get("source_id")
        for answer in answers.values()
        for reference in answer.get("references", [])
        if type(reference.get("source_id")) is int
    }
    events = {event.pk: event for event in InterviewEvent.objects.filter(
        session=session, pk__in=reference_ids,
    )}
    rows = []
    for definition in (session.script or {}).get("questions", []):
        question_id = definition.get("question_id")
        if question_id not in QUESTION_TITLES:
            continue
        answer = answers.get(question_id)
        source_event = None
        if answer:
            for reference in answer.get("references", []):
                source_event = events.get(reference.get("source_id"))
                if source_event and source_event.kind == "response":
                    break
            if source_event is None:
                source_event = next((events.get(item.get("source_id"))
                                     for item in answer.get("references", [])
                                     if events.get(item.get("source_id"))), None)
        fields = source_event.data.get("fields", {}) if source_event else {}
        required = definition.get("required_fields", [])
        missing = ([FIELD_TITLES.get(key, key) for key in required if key not in fields]
                   if answer and answer.get("outcome") == "partial" else [])
        classification = source_event.data.get("classification", "") if source_event else ""
        rows.append({
            "question_id": question_id,
            "title": QUESTION_TITLES[question_id],
            "prompt": definition.get("prompt", ""),
            "outcome": answer.get("outcome") if answer else "pending",
            "outcome_label": OUTCOME_LABELS.get(answer.get("outcome"), "Ainda não respondida") if answer else "Ainda não respondida",
            "text": answer.get("text") if answer and answer.get("outcome") in {"answered", "partial"} else "",
            "fields": [{"label": FIELD_TITLES.get(key, key), "value": value}
                       for key, value in fields.items() if isinstance(value, str) and value.strip()],
            "missing": missing,
            "classification": classification,
            "is_contradictory": classification == "contradictory" or (answer and answer.get("outcome") == "contradictory"),
            "source_label": _event_source_label(source_event) if source_event else "",
            "source_at": source_event.recorded_at if source_event else None,
            "evidence_available": bool(source_event),
        })
    return rows


def _timeline(session, include_content):
    if not session or not include_content:
        return []
    items = []
    answer_ids = set()
    for answer in (session.answers or {}).values():
        answer_ids.update(reference.get("source_id") for reference in answer.get("references", [])
                          if type(reference.get("source_id")) is int)
    response_events = InterviewEvent.objects.filter(
        session=session, pk__in=answer_ids, kind__in=("response", "accepted", "declined", "confirmed"),
    ).order_by("recorded_at", "pk")
    for event in response_events:
        text = event.data.get("source_text")
        if not isinstance(text, str) or not text.strip():
            continue
        items.append({
            "at": event.recorded_at,
            "direction": "patient",
            "label": QUESTION_TITLES.get(event.question_id, "Resposta do paciente"),
            "text": text,
            "source": _event_source_label(event),
        })
    invite = PilotWhatsAppInvite.objects.filter(session=session).first()
    if invite:
        for outbound in invite.outbound_messages.order_by("created_at", "pk"):
            if outbound.kind not in {"question", "clarification", "decision", "recap"}:
                continue
            items.append({
                "at": outbound.started_at or outbound.created_at,
                "direction": "assistant",
                "label": QUESTION_TITLES.get(outbound.question_id, "Mensagem da entrevista"),
                "text": outbound.text,
                "source": {"accepted": "Enviada pelo WhatsApp", "uncertain": "Envio sem confirmação",
                           "pending": "Preparada para envio", "failed": "Falha no envio",
                           "sending": "Envio em andamento"}.get(outbound.state, "Estado do envio indisponível"),
            })
    return sorted(items, key=lambda item: item["at"])


def _documents(session, include_content):
    if not session or not include_content:
        return []
    documents = []
    queryset = PilotDocument.objects.filter(session=session).select_related("current_version").order_by("pk")
    for document in queryset:
        version = document.current_version
        if version is None:
            continue
        attempt = PilotDocumentAttempt.objects.filter(
            document_version=version, state="applied",
        ).order_by("-number").first()
        pages = []
        limitations = []
        if attempt and attempt.result:
            result_data = attempt.result.get("data", {})
            pages = result_data.get("pages", []) if version.state == "succeeded" else []
            limitations = result_data.get("limitations", [])
        documents.append({
            "document_id": document.pk,
            "filename": version.filename,
            "mime_type": version.mime_type,
            "state": version.state,
            "state_label": {"queued": "Na fila", "processing": "Em processamento", "succeeded": "Processado",
                            "failed": "Falha no processamento", "rejected": "Não aceito", "received": "Recebido"}.get(version.state, "Estado indisponível"),
            "created_at": version.created_at,
            "pages": pages,
            "limitations": limitations,
            "download_url": reverse("preconsultas:medical_document", args=[session.pk, document.pk]),
        })
    return documents


def consultation_workspace(slug, *, actor):
    """Build the clinical projection only after a fresh doctor/clinic scoped query."""
    consultation = (doctor_consultations(actor).filter(slug=slug)
                    .select_related("patient", "doctor", "clinic").first())
    if consultation is None:
        raise PermissionDenied
    session = consultation.interviews.order_by("-pk").first()
    accepted = bool(session and (session.answers or {}).get("P0", {}).get("outcome") == "answered")
    can_read = bool(accepted and session.state not in {"declined", "cancelled"})
    questions = _question_rows(session, can_read)
    fields = [field for question in questions for field in question["fields"]]
    unique_fields = []
    seen = set()
    for item in fields:
        key = (item["label"], item["value"])
        if key not in seen:
            unique_fields.append(item)
            seen.add(key)
    missing = [f"{row['title']}: {', '.join(row['missing'])}" for row in questions if row["missing"]]
    contradictions = [row for row in questions if row["is_contradictory"]]
    documents = _documents(session, can_read)
    return {
        "consultation": consultation,
        "session": session,
        "session_label": SESSION_LABELS.get(session.state, "Estado indisponível") if session else "Pré-consulta ainda não iniciada",
        "progress_percent": min(100, round(sum(1 for row in questions if row["outcome"] in {"answered", "partial", "unknown", "declined", "not_applicable"} and row["question_id"] not in {"P0", "P9"}) / 8 * 100)) if can_read else 0,
        "can_read_clinical": can_read,
        "is_preliminary": bool(session and session.state != "completed"),
        "questions": questions,
        "timeline": _timeline(session, can_read),
        "documents": documents,
        "structured_facts": unique_fields,
        "missing_items": missing,
        "contradictions": contradictions,
        "status_url": reverse("preconsultas:medical_workspace_status", args=[consultation.slug]),
    }


def consultation_status(slug, *, actor):
    """Small no-store polling projection; clinical text is never included."""
    consultation = doctor_consultations(actor).filter(slug=slug).first()
    if consultation is None:
        raise PermissionDenied
    session = consultation.interviews.order_by("-pk").first()
    latest_event = InterviewEvent.objects.filter(session=session).order_by("-recorded_at", "-pk").first() if session else None
    latest_document = (PilotDocument.objects.filter(session=session, current_version__isnull=False)
                       .order_by("-current_version__created_at", "-pk").first() if session else None)
    latest_publication_event = (session.publication_events.order_by("-occurred_at", "-pk").first()
                                if session else None)
    updated = [value.isoformat() if value else "" for value in (
        latest_event.recorded_at if latest_event else None,
        latest_document.current_version.created_at if latest_document else None,
        latest_publication_event.occurred_at if latest_publication_event else None,
    )]
    return {
        "revision": session.revision if session else 0,
        "state": session.state if session else "not_started",
        "progress": min(100, round(sum(
            1 for key, answer in (session.answers or {}).items()
            if key not in {"P0", "P9"} and answer.get("outcome") in {
                "answered", "partial", "unknown", "declined", "not_applicable",
            }
        ) / 8 * 100)) if session and session.answers.get("P0", {}).get("outcome") == "answered" else 0,
        "version": ":".join([str(session.revision if session else 0), *updated]),
    }
