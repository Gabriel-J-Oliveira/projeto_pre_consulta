"""Read-only, doctor-scoped projection for the Aurora medical workspace."""
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from .models import (
    Consultation, InterviewEvent, InterviewSession, PilotDocument,
    PilotConversationMedia, PilotDocumentAttempt, PilotWhatsAppDeliveryAttempt,
    PilotWhatsAppIncoming, PilotWhatsAppInvite, PilotWhatsAppOperationalEvent, PilotSemanticWork,
)
from .permissions import doctor_consultations
from .interview_progress import project_interview_progress
from .conversational_pipeline import session_queue_status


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
        source_events = []
        if answer:
            for reference in answer.get("references", []):
                referenced = events.get(reference.get("source_id"))
                if referenced:
                    source_events.append(referenced)
                    if referenced.kind == "response" and referenced.question_id == question_id:
                        source_event = referenced
            if source_event is None:
                source_event = next((event for event in source_events
                                     if event.kind in {"accepted", "declined", "confirmed"}), None)
        # Only committed response events contribute consolidated facts. A
        # response_evaluated event is a proposal and remains visible solely in
        # the timeline with its unvalidated status.
        fields = {}
        origins = {}
        for event in reversed(source_events):
            if event.kind == "response" and event.question_id == question_id:
                field_origins = event.data.get("field_origins") or event.data.get("interpreter", {}).get("field_origins", {})
                for key, value in event.data.get("fields", {}).items():
                    fields[key] = value
                    origins[key] = events.get(field_origins.get(key), event)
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
            "fields": [{"label": FIELD_TITLES.get(key, key), "value": value,
                        "question_id": question_id, "source_label": _event_source_label(origins[key]),
                        "source_at": origins[key].recorded_at,
                        "source_text": origins[key].data.get("source_text", "")}
                       for key, value in fields.items() if isinstance(value, str) and value.strip()],
            "missing": missing,
            "classification": classification,
            "is_contradictory": classification == "contradictory" or (answer and answer.get("outcome") == "contradictory"),
            "source_label": _event_source_label(source_event) if source_event else "",
            "source_at": source_event.recorded_at if source_event else None,
            "evidence_available": bool(source_event),
            "current": bool(session.current_question == question_id
                             and question_id in {f"P{number}" for number in range(1, 9)}
                             and answer is None),
        })
    return rows


def _timeline(session, include_content):
    if not session or not include_content:
        return []
    items = []
    event_kinds = {
        "response", "response_evaluated", "accepted", "declined", "confirmed",
        "correction_requested", "late_response", "participant_pause", "participant_resume",
        "clarification_accepted", "clarification_not_sent", "clarification_uncertain",
        "clarification_reserve", "clarification_decision", "evaluation_begin", "evaluation_failed",
        "document_pending", "multimodal_evidence",
    }
    labels = {
        "accepted": "Aceite registrado", "declined": "Participação recusada",
        "confirmed": "Confirmação final recebida", "response": "Resposta validada pelo roteiro",
        "response_evaluated": "Relato recebido — interpretação não consolidada",
        "correction_requested": "Pedido de correção recebido", "late_response": "Resposta recebida fora da etapa atual",
        "participant_pause": "Entrevista pausada pelo paciente", "participant_resume": "Entrevista retomada",
        "clarification_accepted": "Esclarecimento enviado", "clarification_not_sent": "Esclarecimento não enviado",
        "clarification_uncertain": "Envio do esclarecimento sem confirmação",
        "clarification_reserve": "Esclarecimento preparado", "clarification_decision": "Decisão de continuidade solicitada",
        "evaluation_begin": "Avaliação da resposta iniciada", "evaluation_failed": "Falha técnica na avaliação",
        "document_pending": "Documento recebido para processamento",
    }
    evaluation_labels = {
        "partial": "Resposta parcial", "ambiguous": "Resposta ainda não interpretada",
        "contradictory": "Informação contraditória — requer conferência",
        "off_topic": "Resposta fora do tema atual", "sufficient": "Resposta compreendida pelo roteiro",
    }
    events = list(InterviewEvent.objects.filter(
        session=session, kind__in=event_kinds,
    ).order_by("recorded_at", "pk"))
    media_by_incoming = {item.incoming_id: item for item in PilotConversationMedia.objects.filter(
        incoming__invite__session=session,
    ).select_related("incoming").order_by("pk")}
    # E9 stores an evaluated proposal and later an applied response. The latter
    # references the former; show the original text once, in its final validated
    # context, while retaining standalone ambiguous/partial attempts.
    evaluated_ids_applied = {
        event.data.get("previous_reference", {}).get("source_id")
        for event in events if event.kind == "response"
        and isinstance(event.data, dict)
        and isinstance(event.data.get("previous_reference"), dict)
    }
    for event in events:
        if event.kind == "response_evaluated" and event.pk in evaluated_ids_applied:
            continue
        data = event.data or {}
        if event.kind == "multimodal_evidence":
            media = media_by_incoming.get(event.channel_incoming_id)
            if media is not None:
                items.append({
                    "at": media.received_at, "order": (0, event.pk), "direction": "patient",
                    "kind": media.kind, "label": "Áudio enviado" if media.kind == "audio" else "Documento enviado",
                    "text": data.get("caption", ""), "source": data.get("source_kind", "patient_document"),
                    "validated": True, "proposed_fields": [], "transcript": data.get("source_text", ""),
                    "original_url": reverse("preconsultas:medical_conversation_media",
                                             args=[session.pk, media.pk]),
                    "filename": media.filename, "mime_type": media.mime_type,
                })
            continue
        text = data.get("source_text")
        is_raw_response = event.kind in {"response", "response_evaluated", "accepted", "declined",
                                         "confirmed", "correction_requested", "late_response"}
        if is_raw_response and isinstance(text, str) and text.strip():
            source = _event_source_label(event)
            if event.kind == "response_evaluated":
                source = evaluation_labels.get(data.get("classification"), "Aguardando validação do roteiro")
            items.append({
                "at": event.recorded_at, "order": (0, event.pk), "direction": "patient",
                "label": labels.get(event.kind, QUESTION_TITLES.get(event.question_id, "Resposta do paciente")),
                "text": text, "source": source,
                "validated": event.kind == "response",
                "proposed_fields": ([{"label": FIELD_TITLES.get(key, key), "value": value}
                                     for key, value in data.get("fields", {}).items()
                                     if isinstance(value, str) and value.strip()]
                                    if event.kind == "response_evaluated" else []),
            })
        elif event.kind in {"participant_pause", "participant_resume", "clarification_accepted",
                            "clarification_not_sent", "clarification_uncertain", "clarification_reserve",
                            "clarification_decision", "evaluation_begin", "evaluation_failed", "document_pending"}:
            items.append({"at": event.recorded_at, "order": (0, event.pk), "direction": "system",
                          "label": labels[event.kind], "text": "", "source": "Evento registrado",
                          "validated": False, "proposed_fields": []})
    invite = PilotWhatsAppInvite.objects.filter(session=session).first()
    if invite:
        pending_media = PilotWhatsAppIncoming.objects.filter(
            invite=invite, state__in=("media_pending", "media_failed"),
        ).select_related("private_media").order_by("occurred_at", "pk")
        for incoming in pending_media:
            media = getattr(incoming, "private_media", None)
            if media is not None:
                items.append({
                    "at": incoming.occurred_at, "order": (0, incoming.pk), "direction": "patient",
                    "kind": media.kind, "label": "Arquivo recebido",
                    "text": "", "source": incoming.state, "validated": False,
                    "proposed_fields": [], "transcript": "",
                    "original_url": reverse("preconsultas:medical_conversation_media",
                                             args=[session.pk, media.pk]),
                    "filename": media.filename, "mime_type": media.mime_type,
                })
        outbounds = list(invite.outbound_messages.order_by("created_at", "pk"))
        observed_ids = set(PilotWhatsAppOperationalEvent.objects.filter(
            outbound_id__in=[item.pk for item in outbounds], kind="outbound_response_observed",
        ).values_list("outbound_id", flat=True))
        for outbound in outbounds:
            if outbound.kind not in {"question", "clarification", "decision", "recap"}:
                continue
            status = {
                "accepted": "Aceita pelo provedor; entrega/leitura não confirmadas",
                "uncertain": "Resultado de envio incerto",
                "pending": "Preparada para envio", "failed": "Falha de envio pendente",
                "sending": "Envio em andamento",
            }.get(outbound.state, "Estado do envio indisponível")
            interaction_observed = outbound.pk in observed_ids
            if interaction_observed:
                status += "; interação posterior autenticada observada"
            attempt_labels = {
                "accepted": "Aceita pelo provedor; entrega/leitura não confirmadas",
                "uncertain": "Resultado incerto", "failed": "Falha operacional",
                "sending": "Em andamento", "pending": "Aguardando envio",
            }
            attempts = [{
                "number": attempt.attempt_number,
                "at": attempt.started_at,
                "label": attempt_labels.get(attempt.state, "Resultado indisponível"),
            } for attempt in PilotWhatsAppDeliveryAttempt.objects.filter(
                outbound=outbound,
            ).order_by("attempt_number", "pk")]
            items.append({
                "at": outbound.started_at or outbound.created_at,
                "order": (1, outbound.pk),
                "direction": "assistant",
                "label": QUESTION_TITLES.get(outbound.question_id, "Mensagem da entrevista"),
                "text": outbound.text,
                "source": status,
                "validated": False,
                "interaction_observed": interaction_observed,
                "attempts": attempts,
                "proposed_fields": [],
            })
    # Event PKs and outbound PKs make same-timestamp ordering stable; persisted
    # source rows remain unique and no answer is synthesized from a proposal.
    return sorted(items, key=lambda item: (item["at"], item["order"]))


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
    progress = project_interview_progress(session if can_read else None)
    return {
        "consultation": consultation,
        "session": session,
        "session_label": SESSION_LABELS.get(session.state, "Estado indisponível") if session else "Pré-consulta ainda não iniciada",
        "progress": progress,
        "progress_percent": progress["percent"],
        "can_read_clinical": can_read,
        "is_preliminary": bool(session and session.state != "completed"),
        "questions": questions,
        "timeline": _timeline(session, can_read),
        "documents": documents,
        "structured_facts": unique_fields,
        "missing_items": missing,
        "contradictions": contradictions,
        "status_url": reverse("preconsultas:medical_workspace_status", args=[consultation.slug]),
        "semantic_status": session_queue_status(session) if session and can_read else {
            "state": "idle", "failure_code": "", "retry_at": None,
            "work_id": None, "can_recover": False,
        },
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
    progress = project_interview_progress(session)
    accepted = bool(session and (session.answers or {}).get("P0", {}).get("outcome") == "answered")
    if not accepted:
        progress = project_interview_progress(None)
    semantic = session_queue_status(session) if session and accepted else {
        "state": "idle", "failure_code": "", "retry_at": None,
        "work_id": None, "can_recover": False,
    }
    semantic_updated = (PilotSemanticWork.objects.filter(incoming__invite__session=session)
                        .order_by("-updated_at").values_list("updated_at", flat=True).first()
                        if session else None)
    return {
        "revision": session.revision if session else 0,
        "state": session.state if session else "not_started",
        "progress": progress["percent"],
        "current_stage": progress["current_stage"],
        "completed_count": progress["completed_count"],
        "pending_count": progress["pending_count"],
        "total_stages": progress["total_stages"],
        "semantic": semantic,
        "version": ":".join([str(session.revision if session else 0), *updated,
                             semantic_updated.isoformat() if semantic_updated else ""]),
    }
