import re
import uuid
from django.conf import settings
from django.core.exceptions import ValidationError

from django.db import models
from django.utils import timezone


class Clinic(models.Model):
    name = models.CharField(max_length=160)

    def __str__(self):
        return self.name


class Doctor(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name="doctor",
    )
    name = models.CharField(max_length=160)
    display_registration = models.CharField(max_length=80)
    clinics = models.ManyToManyField(Clinic, related_name="doctors", blank=True)

    def __str__(self):
        return self.name


class ReceptionProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="reception_profile",
    )
    clinics = models.ManyToManyField(Clinic, related_name="reception_profiles", blank=True)

    def __str__(self):
        return str(self.user)


class Patient(models.Model):
    name = models.CharField(max_length=160)
    age = models.PositiveSmallIntegerField(null=True, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    clinics = models.ManyToManyField(
        Clinic, through="PatientClinic", related_name="patients", blank=True,
    )

    @property
    def masked_phone(self):
        digits = re.sub(r"\D", "", self.phone)
        if len(digits) < 4:
            return "Não informado"
        area = digits[:2] if len(digits) >= 10 else "**"
        return f"({area}) *****-{digits[-4:]}"

    def __str__(self):
        return self.name


class PatientClinic(models.Model):
    """Administrative clinic scope for a patient, independent of appointments."""
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="clinic_links")
    clinic = models.ForeignKey(Clinic, on_delete=models.PROTECT, related_name="patient_links")
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="patient_clinic_links_created",
    )

    class Meta:
        constraints = [models.UniqueConstraint(fields=["patient", "clinic"], name="patient_clinic_unique")]


class Consultation(models.Model):
    STATUS_READY = "ready"
    STATUS_IN_PROGRESS = "in_progress"
    STATUS_NOT_STARTED = "not_started"
    STATUS_INCOMPLETE = "incomplete"
    STATUS_CONSENT_DECLINED = "consent_declined"
    STATUS_AWAITING_CONSENT = "awaiting_consent"
    STATUS_AWAITING_PATIENT = "awaiting_patient"
    STATUS_COMPLETED = "completed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_READY, "Pronta"),
        (STATUS_IN_PROGRESS, "Em andamento"),
        (STATUS_NOT_STARTED, "Não iniciada"),
        (STATUS_INCOMPLETE, "Incompleta"),
        (STATUS_CONSENT_DECLINED, "Consentimento recusado"),
        (STATUS_AWAITING_CONSENT, "Aguardando consentimento"),
        (STATUS_AWAITING_PATIENT, "Aguardando confirmação do paciente"),
        (STATUS_COMPLETED, "Concluída"),
        (STATUS_CANCELLED, "Cancelada"),
    ]

    slug = models.SlugField(unique=True)
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT)
    doctor = models.ForeignKey(Doctor, on_delete=models.PROTECT)
    clinic = models.ForeignKey(Clinic, on_delete=models.PROTECT)
    scheduled_for = models.DateTimeField()
    duration_minutes = models.PositiveSmallIntegerField(default=30)
    APPOINTMENT_SCHEDULED = "scheduled"
    APPOINTMENT_CANCELLED = "cancelled"
    APPOINTMENT_STATUS_CHOICES = [
        (APPOINTMENT_SCHEDULED, "Agendada"),
        (APPOINTMENT_CANCELLED, "Cancelada"),
    ]
    appointment_status = models.CharField(
        max_length=16, choices=APPOINTMENT_STATUS_CHOICES, default=APPOINTMENT_SCHEDULED,
    )
    reception_priority = models.BooleanField(default=False)
    appointment_type = models.CharField(max_length=100, default="Consulta clínica")
    contact_lead_hours = models.PositiveSmallIntegerField(
        default=48,
        help_text="Valor demonstrativo; a regra definitiva ainda não foi definida.",
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    legacy_demo = models.BooleanField(default=False, editable=False)
    demo_day_offset = models.SmallIntegerField(
        null=True,
        blank=True,
        help_text="Deslocamento relativo à data local, usado somente nos dados fictícios.",
    )

    def __str__(self):
        return f"{self.patient} — {self.get_status_display()}"


class SourceItem(models.Model):
    KIND_MESSAGE = "message"
    KIND_AUDIO = "audio"
    KIND_PDF = "pdf"
    KIND_IMAGE = "image"
    KIND_CHOICES = [
        (KIND_MESSAGE, "Mensagem"),
        (KIND_AUDIO, "Áudio"),
        (KIND_PDF, "PDF"),
        (KIND_IMAGE, "Referência de imagem"),
    ]

    AUTHOR_PATIENT = "patient"
    AUTHOR_AI = "ai"
    AUTHOR_SIMULATION = "simulation"
    AUTHOR_CHOICES = [
        (AUTHOR_PATIENT, "Paciente"),
        (AUTHOR_AI, "Assistente virtual"),
        (AUTHOR_SIMULATION, "Entrada simulada"),
    ]

    consultation = models.ForeignKey(
        Consultation, related_name="sources", on_delete=models.CASCADE
    )
    source_key = models.SlugField(unique=True)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES)
    author = models.CharField(max_length=20, choices=AUTHOR_CHOICES)
    sent_at = models.DateTimeField()
    body = models.TextField(blank=True)
    filename = models.CharField(max_length=180, blank=True)
    description = models.CharField(max_length=240, blank=True)
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    demo_transcript = models.TextField(blank=True)
    inbound_message = models.OneToOneField(
        "InboundMessage", null=True, blank=True, on_delete=models.PROTECT,
        related_name="clinical_source",
    )
    materialized_at = models.DateTimeField(null=True, blank=True, editable=False)
    materialized_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="materialized_sources",
    )

    class Meta:
        ordering = ["sent_at", "id"]

    def __str__(self):
        return self.source_key

    def clean(self):
        if self.inbound_message_id:
            if (self.consultation_id != self.inbound_message.consultation_id
                    or not self.materialized_at or not self.materialized_by_id):
                raise ValidationError("Proveniência da fonte inconsistente.")

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk, inbound_message__isnull=False).exists():
            raise ValidationError("Fontes materializadas devem preservar a origem.")
        self.clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk, inbound_message__isnull=False).exists():
            raise ValidationError("Fontes materializadas devem ser preservadas.")
        return super().delete(*args, **kwargs)


class SummaryItem(models.Model):
    ATTR_PATIENT = "patient"
    ATTR_AI = "ai"
    ATTR_DOCTOR = "doctor"
    ATTRIBUTION_CHOICES = [
        (ATTR_PATIENT, "Relatado pelo paciente"),
        (ATTR_AI, "Síntese da IA"),
        (ATTR_DOCTOR, "Ajustado pelo médico"),
    ]

    consultation = models.ForeignKey(
        Consultation, related_name="summary_items", on_delete=models.CASCADE
    )
    item_key = models.SlugField(unique=True)
    section = models.CharField(max_length=80)
    label = models.CharField(max_length=120)
    original_value = models.TextField()
    attribution = models.CharField(max_length=20, choices=ATTRIBUTION_CHOICES)
    display_order = models.PositiveIntegerField(default=0)
    sources = models.ManyToManyField(SourceItem, related_name="summary_items")
    publication = models.ForeignKey("ClinicalPublication", null=True, blank=True, on_delete=models.PROTECT,
                                    related_name="items")
    publication_key = models.CharField(max_length=120, blank=True)
    publication_kind = models.CharField(max_length=10, blank=True)
    publication_basis = models.CharField(max_length=20, blank=True)

    class Meta:
        ordering = ["display_order", "id"]
        constraints = [models.UniqueConstraint(fields=["publication", "publication_kind", "publication_key"],
                                               name="unique_publication_item")]

    def __str__(self):
        return self.label


class DoctorNote(models.Model):
    consultation = models.ForeignKey(
        Consultation, related_name="doctor_notes", on_delete=models.CASCADE
    )
    text = models.TextField(max_length=1200)
    created_at = models.DateTimeField(auto_now_add=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                              related_name="clinical_notes")


class Correction(models.Model):
    ACTION_UPDATE = "update"
    ACTION_HIDE = "hide"
    ACTION_CHOICES = [
        (ACTION_UPDATE, "Corrigir"),
        (ACTION_HIDE, "Remover da visualização"),
    ]

    summary_item = models.ForeignKey(
        SummaryItem, related_name="corrections", on_delete=models.CASCADE
    )
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    previous_value = models.TextField()
    new_value = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                              related_name="clinical_corrections")

    class Meta:
        ordering = ["created_at", "id"]


class Feedback(models.Model):
    KIND_USEFUL = "useful"
    KIND_IRRELEVANT = "irrelevant"
    KIND_CORRECT = "correct"
    KIND_REMOVE = "remove"
    KIND_CHOICES = [
        (KIND_USEFUL, "Útil"),
        (KIND_IRRELEVANT, "Irrelevante"),
        (KIND_CORRECT, "Corrigir"),
        (KIND_REMOVE, "Remover da visualização"),
    ]

    consultation = models.ForeignKey(
        Consultation, related_name="feedback_entries", on_delete=models.CASCADE
    )
    summary_item = models.ForeignKey(
        SummaryItem, null=True, blank=True, on_delete=models.SET_NULL
    )
    kind = models.CharField(max_length=20, choices=KIND_CHOICES)
    created_at = models.DateTimeField(auto_now_add=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                              related_name="clinical_feedback")


class OperationalEvent(models.Model):
    KIND_CONSENT_RECORDED = "consent_recorded"
    KIND_STATE_CHANGED = "state_changed"
    KIND_CREATED = "created"
    KIND_INVITE_PLANNED = "invite_planned"
    KIND_INVITE_SIMULATED = "invite_simulated"
    KIND_AWAITING_CONSENT = "awaiting_consent"
    KIND_INTERVIEW_IN_PROGRESS = "interview_in_progress"
    KIND_READY = "ready"
    KIND_INCOMPLETE = "incomplete"
    KIND_CONSENT_DECLINED = "consent_declined"
    KIND_CHOICES = [
        (KIND_CONSENT_RECORDED, "Manifestação simulada registrada"),
        (KIND_STATE_CHANGED, "Estado operacional alterado"),
        (KIND_CREATED, "Registro criado"),
        (KIND_INVITE_PLANNED, "Convite previsto"),
        (KIND_INVITE_SIMULATED, "Convite demonstrativo"),
        (KIND_AWAITING_CONSENT, "Aguardando consentimento"),
        (KIND_INTERVIEW_IN_PROGRESS, "Entrevista em andamento"),
        (KIND_READY, "Pré-consulta pronta"),
        (KIND_INCOMPLETE, "Pré-consulta incompleta"),
        (KIND_CONSENT_DECLINED, "Consentimento recusado"),
    ]

    consultation = models.ForeignKey(
        Consultation, related_name="operational_events", on_delete=models.CASCADE
    )
    event_key = models.SlugField(unique=True)
    kind = models.CharField(max_length=30, choices=KIND_CHOICES)
    occurred_at = models.DateTimeField()
    detail = models.CharField(max_length=240)
    is_simulated = models.BooleanField(default=False)
    previous_status = models.CharField(max_length=20, blank=True)
    next_status = models.CharField(max_length=20, blank=True)
    origin = models.CharField(max_length=30, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="preconsultation_state_events",
    )

    class Meta:
        ordering = ["occurred_at", "id"]

    def __str__(self):
        return f"{self.consultation.slug}: {self.get_kind_display()}"


class ReceptionActivity(models.Model):
    """Append-only administrative history; payload contains no clinical text."""
    PATIENT_CREATED = "patient_created"
    PATIENT_UPDATED = "patient_updated"
    CONTACT_RECORDED = "contact_recorded"
    APPOINTMENT_CREATED = "appointment_created"
    APPOINTMENT_RESCHEDULED = "appointment_rescheduled"
    APPOINTMENT_CANCELLED = "appointment_cancelled"
    PRIORITY_CHANGED = "priority_changed"
    REMINDER_PREPARED = "reminder_prepared"
    KIND_CHOICES = [
        (PATIENT_CREATED, "Cadastro criado"),
        (PATIENT_UPDATED, "Cadastro atualizado"),
        (CONTACT_RECORDED, "Contato registrado"),
        (APPOINTMENT_CREATED, "Consulta agendada"),
        (APPOINTMENT_RESCHEDULED, "Consulta reagendada"),
        (APPOINTMENT_CANCELLED, "Consulta cancelada"),
        (PRIORITY_CHANGED, "Prioridade atualizada"),
        (REMINDER_PREPARED, "Lembrete preparado"),
    ]
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="reception_activities")
    consultation = models.ForeignKey(
        Consultation, null=True, blank=True, on_delete=models.PROTECT, related_name="reception_activities",
    )
    clinic = models.ForeignKey(Clinic, on_delete=models.PROTECT, related_name="reception_activities")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reception_activities",
    )
    kind = models.CharField(max_length=32, choices=KIND_CHOICES)
    occurred_at = models.DateTimeField(default=timezone.now)
    # Values are written from server-side allowlists (dates, appointment IDs, contact result).
    data = models.JSONField(default=dict)

    class Meta:
        ordering = ["-occurred_at", "-pk"]


class ConsentEvidence(models.Model):
    """Simulated manifestation, not patient identity or legal proof.

    Domain services append records; there is no consent Admin or public endpoint.
    Raw SQL/QuerySet writes are not an immutable storage boundary.
    """
    ACCEPTED = "accepted"
    DECLINED = "declined"
    LOCAL_SIMULATION = "local_simulation"
    consultation = models.ForeignKey(
        Consultation, related_name="consent_evidence", on_delete=models.PROTECT,
    )
    term_version = models.CharField(max_length=80)
    manifestation = models.CharField(
        max_length=8, choices=[(ACCEPTED, "Aceite simulado"), (DECLINED, "Recusa simulada")],
    )
    origin = models.CharField(max_length=30, default=LOCAL_SIMULATION, editable=False)
    occurred_at = models.DateTimeField(editable=False)
    is_simulated = models.BooleanField(default=True, editable=False)
    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="simulated_consent_evidence",
    )
    event = models.OneToOneField(
        OperationalEvent, on_delete=models.PROTECT, related_name="consent_evidence",
    )

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["consultation", "term_version"], name="unique_consent_consultation_version",
            ),
            models.CheckConstraint(
                condition=models.Q(is_simulated=True, origin="local_simulation"),
                name="consent_simulation_only",
            ),
            models.CheckConstraint(
                condition=models.Q(manifestation__in=["accepted", "declined"]),
                name="consent_manifestation_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(term_version=""), name="consent_version_not_empty",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Evidências não podem ser sobrescritas; registre uma nova versão.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Evidências simuladas devem ser preservadas.")


class InboundMessage(models.Model):
    """Durable private input; NOT a clinical SourceItem or operational payload."""
    consultation = models.ForeignKey(Consultation, on_delete=models.PROTECT, related_name="inbound_messages")
    origin = models.CharField(max_length=30, default="local_simulation")
    external_event_id = models.CharField(max_length=120)
    contract_version = models.CharField(max_length=20)
    kind = models.CharField(max_length=5, choices=[
        ("text", "Texto"), ("audio", "Referência de áudio"),
        ("image", "Referência de imagem"), ("pdf", "Referência de PDF"),
    ])
    text = models.TextField(blank=True)
    media = models.JSONField(default=dict, blank=True)
    declared_at = models.DateTimeField()
    received_at = models.DateTimeField(editable=False)
    operator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                 related_name="simulated_inbound_messages")
    consent = models.ForeignKey(ConsentEvidence, on_delete=models.PROTECT, related_name="inbound_messages")
    is_simulated = models.BooleanField(default=True, editable=False)

    class Meta:
        ordering = ["received_at", "id"]
        constraints = [
            models.UniqueConstraint(fields=["origin", "consultation", "external_event_id"],
                                    name="unique_inbound_namespace_event"),
            models.CheckConstraint(condition=models.Q(origin="local_simulation", is_simulated=True),
                                   name="inbound_simulation_only"),
            models.CheckConstraint(condition=models.Q(contract_version="sim.v1"), name="inbound_contract_v1"),
            models.CheckConstraint(condition=models.Q(kind__in=["text", "audio", "image", "pdf"]),
                                   name="inbound_kind_valid"),
            models.CheckConstraint(condition=~models.Q(external_event_id=""), name="inbound_id_not_empty"),
            models.CheckConstraint(
                condition=(models.Q(kind="text", media={}) & ~models.Q(text=""))
                | (models.Q(kind__in=["audio", "image", "pdf"], text="") & ~models.Q(media={})),
                name="inbound_content_matches_kind",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Mensagens recebidas não podem ser sobrescritas.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Mensagens recebidas devem ser preservadas.")


class SummaryRevision(models.Model):
    """Append-only snapshot of the EXISTING SummaryItem presentation, not AI DTOs."""
    consultation = models.ForeignKey(Consultation, on_delete=models.PROTECT, related_name="summary_revisions")
    summary_item = models.ForeignKey(SummaryItem, on_delete=models.PROTECT, related_name="revisions")
    logical_key = models.SlugField()
    number = models.PositiveIntegerField()
    created_at = models.DateTimeField(editable=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="summary_revisions")
    section = models.CharField(max_length=80)
    label = models.CharField(max_length=120)
    attribution = models.CharField(max_length=20, choices=SummaryItem.ATTRIBUTION_CHOICES)
    original_value = models.TextField()
    presented_value = models.TextField()
    is_hidden = models.BooleanField(default=False)
    # Snapshot reference only: demo reset may delete Correction without erasing history.
    correction_reference = models.PositiveBigIntegerField(null=True, blank=True)
    sources = models.ManyToManyField(SourceItem, through="SummaryRevisionSource", related_name="revisions")

    class Meta:
        ordering = ["number", "id"]
        constraints = [
            models.UniqueConstraint(fields=["consultation", "logical_key", "number"], name="unique_summary_revision"),
            models.CheckConstraint(condition=models.Q(number__gte=1), name="summary_revision_positive"),
        ]

    def clean(self):
        if (self.summary_item.consultation_id != self.consultation_id
                or self.summary_item.item_key != self.logical_key):
            raise ValidationError("Contexto da revisão inconsistente.")

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Revisões anteriores não podem ser sobrescritas.")
        self.clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Revisões anteriores devem ser preservadas.")


class SummaryRevisionSource(models.Model):
    revision = models.ForeignKey(SummaryRevision, on_delete=models.PROTECT, related_name="source_references")
    source = models.ForeignKey(SourceItem, on_delete=models.PROTECT, related_name="revision_references")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["revision", "source"], name="unique_revision_source")]

    def clean(self):
        if self.revision.consultation_id != self.source.consultation_id:
            raise ValidationError("Fonte e revisão devem pertencer à mesma consulta.")

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Referências de revisão não podem ser sobrescritas.")
        self.clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Referências de revisão devem ser preservadas.")


class AIExecution(models.Model):
    """Private technical processing, NEVER a clinical presentation or release."""
    consultation = models.ForeignKey(Consultation, on_delete=models.PROTECT, related_name="ai_executions")
    operation = models.CharField(max_length=20)
    contract_version = models.CharField(max_length=20)
    provider_id = models.CharField(max_length=120)
    provider_version = models.CharField(max_length=120)
    context_id = models.CharField(max_length=64)
    identity = models.CharField(max_length=64, unique=True)
    request = models.JSONField()
    status = models.CharField(max_length=12, default="running")
    result = models.JSONField(null=True, blank=True)
    error_code = models.CharField(max_length=30, blank=True)
    created_at = models.DateTimeField(editable=False)
    finished_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="ai_executions")

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(operation__in=["next_question", "extract_structured", "build_summary"]),
                                   name="ai_execution_operation"),
            models.CheckConstraint(condition=models.Q(contract_version="ai.v1"), name="ai_execution_contract"),
            models.CheckConstraint(condition=models.Q(status__in=["running", "succeeded", "failed", "obsolete"]),
                                   name="ai_execution_status"),
            models.CheckConstraint(condition=~models.Q(status="succeeded") | models.Q(result__isnull=False),
                                   name="ai_execution_success_result"),
        ]


class AIAttempt(models.Model):
    execution = models.ForeignKey(AIExecution, on_delete=models.PROTECT, related_name="attempts")
    number = models.PositiveSmallIntegerField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="ai_attempts")
    started_at = models.DateTimeField(editable=False)
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=12, default="running")
    error_code = models.CharField(max_length=30, blank=True)
    # Only structurally validated output; malformed/raw provider errors are discarded.
    result = models.JSONField(null=True, blank=True)

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(fields=["execution", "number"], name="ai_attempt_number"),
            models.CheckConstraint(condition=models.Q(number__gte=1, number__lte=3), name="ai_attempt_bounds"),
            models.CheckConstraint(condition=models.Q(status__in=["running", "succeeded", "failed", "obsolete"]),
                                   name="ai_attempt_status"),
        ]

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exclude(status="running").exists():
            raise ValidationError("Tentativas finalizadas devem ser preservadas.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Tentativas técnicas devem ser preservadas.")


class AIExecutionSource(models.Model):
    execution = models.ForeignKey(AIExecution, on_delete=models.PROTECT, related_name="source_references")
    source = models.ForeignKey(SourceItem, on_delete=models.PROTECT, related_name="ai_references")
    version = models.CharField(max_length=64)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["execution", "source"], name="ai_execution_source_unique")]

    def clean(self):
        if self.execution.consultation_id != self.source.consultation_id:
            raise ValidationError("Referência técnica fora da consulta.")

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Referência técnica deve ser preservada.")
        self.clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Referências técnicas devem ser preservadas.")


class PilotConversationalAISessionGateEventQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("O histórico de autorização de IA deve ser preservado.")

    def delete(self):
        raise ValidationError("O histórico de autorização de IA deve ser preservado.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError("O histórico de autorização de IA deve ser preservado.")


class PilotConversationalAISessionGateEvent(models.Model):
    """Append-only authorization history for external AI on one demo interview."""

    session = models.ForeignKey("InterviewSession", on_delete=models.PROTECT,
                                related_name="conversational_ai_gate_events")
    enabled = models.BooleanField()
    operator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                 related_name="conversational_ai_gate_events")
    reason = models.CharField(max_length=300)
    fictitious_data_confirmed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    objects = models.Manager.from_queryset(PilotConversationalAISessionGateEventQuerySet)()

    class Meta:
        indexes = [models.Index(fields=["session", "id"], name="ai_session_gate_latest")]

    def clean(self):
        if not self.reason or not self.reason.strip():
            raise ValidationError({"reason": "Informe o motivo administrativo da alteração."})
        if self.enabled and not self.fictitious_data_confirmed:
            raise ValidationError({"fictitious_data_confirmed": "A habilitação exige confirmação de dados fictícios."})

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("O histórico de autorização de IA deve ser preservado.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("O histórico de autorização de IA deve ser preservado.")


class PilotConversationalAIDemoContactPolicyEventQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("O histórico de contatos demonstrativos deve ser preservado.")

    def delete(self):
        raise ValidationError("O histórico de contatos demonstrativos deve ser preservado.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError("O histórico de contatos demonstrativos deve ser preservado.")


class PilotConversationalAIDemoContactPolicyEvent(models.Model):
    """Append-only approval for one explicitly fictitious WhatsApp contact."""

    patient = models.ForeignKey(Patient, on_delete=models.PROTECT,
                                related_name="conversational_ai_demo_policy_events")
    clinic = models.ForeignKey(Clinic, on_delete=models.PROTECT,
                               related_name="conversational_ai_demo_policy_events")
    instance = models.CharField(max_length=64)
    contact_fingerprint = models.CharField(max_length=64)
    enabled = models.BooleanField()
    operator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                 related_name="conversational_ai_demo_policy_events")
    reason = models.CharField(max_length=300)
    fictitious_data_confirmed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    objects = models.Manager.from_queryset(PilotConversationalAIDemoContactPolicyEventQuerySet)()

    class Meta:
        indexes = [models.Index(fields=["patient", "clinic", "instance", "id"],
                                name="ai_demo_contact_latest")]
        constraints = [models.CheckConstraint(
            condition=~models.Q(enabled=True) | models.Q(fictitious_data_confirmed=True),
            name="ai_demo_enabled_is_fictitious",
        )]

    def clean(self):
        if not self.reason or not self.reason.strip():
            raise ValidationError({"reason": "Informe a justificativa administrativa."})
        if self.enabled and not self.fictitious_data_confirmed:
            raise ValidationError({"fictitious_data_confirmed": "A autorização exige confirmação fictícia."})
        if self.patient_id and self.clinic_id and not (
                PatientClinic.objects.filter(patient_id=self.patient_id, clinic_id=self.clinic_id).exists()
                or Consultation.objects.filter(patient_id=self.patient_id, clinic_id=self.clinic_id).exists()):
            raise ValidationError("O paciente não possui vínculo com a unidade informada.")

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("O histórico de contatos demonstrativos deve ser preservado.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("O histórico de contatos demonstrativos deve ser preservado.")


class ClinicalPublication(models.Model):
    """Explicit initial simulated publication; not a signed clinical approval."""
    consultation = models.OneToOneField(Consultation, on_delete=models.PROTECT, related_name="publication")
    doctor = models.ForeignKey(Doctor, on_delete=models.PROTECT, related_name="publications")
    clinic = models.ForeignKey(Clinic, on_delete=models.PROTECT, related_name="publications")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="clinical_publications")
    execution = models.ForeignKey(AIExecution, on_delete=models.PROTECT, related_name="publications")
    published_at = models.DateTimeField(editable=False)
    context_id = models.CharField(max_length=64)
    result_snapshot = models.JSONField()
    source_snapshot = models.JSONField()
    is_simulated = models.BooleanField(default=True, editable=False)
    requires_validation_at = models.DateTimeField(null=True, blank=True, editable=False)
    validation_requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                                on_delete=models.PROTECT, related_name="publication_validations")
    event = models.OneToOneField(OperationalEvent, on_delete=models.PROTECT, related_name="clinical_publication")

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(is_simulated=True), name="publication_simulation_only")]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Publicações anteriores devem ser preservadas.")
        if (self.execution.consultation_id != self.consultation_id or self.execution.operation != "build_summary"
                or self.event.consultation_id != self.consultation_id):
            raise ValidationError("Publicação inconsistente.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Publicações anteriores devem ser preservadas.")




class InterviewSession(models.Model):
    """State of one simulated interview, separate from the consultation status."""

    consultation = models.ForeignKey(Consultation, on_delete=models.PROTECT, related_name="interviews")
    previous_session = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="followup",
    )
    script = models.JSONField()
    state = models.CharField(max_length=24, default="created")
    revision = models.PositiveBigIntegerField(default=0)
    resume_state = models.CharField(max_length=24, null=True, blank=True)
    current_question = models.CharField(max_length=3, null=True, blank=True)
    question_state = models.CharField(max_length=24, null=True, blank=True)
    clarification_counts = models.JSONField(default=dict)
    clarification_reservation = models.CharField(max_length=10, null=True, blank=True)
    routine_visit = models.BooleanField(default=False)
    answers = models.JSONField(default=dict)
    documents = models.JSONField(default=list)
    recap_version = models.CharField(max_length=64, null=True, blank=True)
    closure = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["consultation"],
                condition=models.Q(state__in=[
                    "created", "awaiting_acceptance", "in_progress", "awaiting_confirmation", "paused",
                ]),
                name="one_active_interview_per_consultation",
            ),
        ]


class InterviewEvent(models.Model):
    """Private evidence and audit history. Late inputs have no session revision."""

    session = models.ForeignKey(InterviewSession, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    revision = models.PositiveBigIntegerField(null=True)
    kind = models.CharField(max_length=36)
    origin = models.CharField(max_length=24, default="internal")
    channel_incoming = models.ForeignKey(
        "PilotWhatsAppIncoming", null=True, blank=True, on_delete=models.PROTECT,
        related_name="interview_events",
    )
    channel_outbound = models.ForeignKey(
        "PilotWhatsAppOutbound", null=True, blank=True, on_delete=models.PROTECT,
        related_name="interview_events",
    )
    question_id = models.CharField(max_length=3, null=True, blank=True)
    data = models.JSONField(default=dict)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "revision"], name="unique_interview_event_revision"),
        ]




class PilotWhatsAppInvite(models.Model):
    """One delivery intention for an explicitly authorized pilot destination."""

    session = models.OneToOneField(InterviewSession, on_delete=models.PROTECT, related_name="wa_invite")
    operator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    instance = models.CharField(max_length=64)
    recipient = models.CharField(max_length=15)
    # Nullable so new invitations use the explicit CONFIRMO/RECUSO commands.
    # Existing codes remain only as historical data for already-sent invitations.
    reply_code = models.CharField(max_length=12, unique=True, null=True, blank=True)
    expected_revision = models.PositiveBigIntegerField()
    state = models.CharField(max_length=16, default="pending")
    attempts = models.PositiveSmallIntegerField(default=0)
    provider_message_id = models.CharField(max_length=200, null=True)
    failure_code = models.CharField(max_length=32, blank=True)
    available_at = models.DateTimeField(default=timezone.now)
    started_at = models.DateTimeField(null=True)
    active = models.BooleanField(default=True)
    recovery_used = models.BooleanField(default=False)
    recovery_authorized_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="authorized_wa_recoveries",
    )
    recovery_authorized_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["state", "available_at"], name="pilot_wa_outbox_ready")]


class AuroraAppointmentSubmission(models.Model):
    """Idempotency record for a reception-created appointment request."""
    request_key = models.UUIDField(unique=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                              related_name="aurora_appointment_submissions")
    payload_digest = models.CharField(max_length=64)
    consultation = models.OneToOneField(Consultation, null=True, blank=True, on_delete=models.PROTECT,
                                        related_name="creation_submission")
    invite = models.OneToOneField("PilotWhatsAppInvite", null=True, blank=True, on_delete=models.PROTECT,
                                  related_name="aurora_submission")
    created_at = models.DateTimeField(auto_now_add=True)


class PilotWhatsAppTestContactAuthorization(models.Model):
    """Operator-recorded authorization to invite one participant to a fictitious test."""
    consultation = models.OneToOneField(Consultation, on_delete=models.PROTECT,
                                        related_name="wa_test_contact_authorization")
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT,
                                related_name="wa_test_contact_authorizations")
    clinic = models.ForeignKey(Clinic, on_delete=models.PROTECT,
                               related_name="wa_test_contact_authorizations")
    instance = models.CharField(max_length=64)
    authorized_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                     related_name="wa_test_contact_authorizations")
    participant_authorized = models.BooleanField(default=False)
    authorized_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(participant_authorized=True),
                                               name="wa_test_contact_confirmed")]

    def clean(self):
        if (self.consultation_id and self.patient_id and self.clinic_id
                and (self.consultation.patient_id != self.patient_id
                     or self.consultation.clinic_id != self.clinic_id)):
            raise ValidationError("A autorização deve corresponder à consulta, paciente e clínica.")

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("A autorização de teste é um registro imutável.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("A autorização de teste deve ser preservada.")


class PilotWhatsAppDeliveryAttempt(models.Model):
    """Auditable metadata only; provider bodies and participant identifiers are excluded."""

    attempt_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    invite = models.ForeignKey(
        PilotWhatsAppInvite, null=True, blank=True, on_delete=models.PROTECT,
        related_name="delivery_attempts",
    )
    outbound = models.ForeignKey(
        "PilotWhatsAppOutbound", null=True, blank=True, on_delete=models.PROTECT,
        related_name="delivery_attempts",
    )
    attempt_number = models.PositiveSmallIntegerField()
    state = models.CharField(max_length=16)
    stage = models.CharField(max_length=32)
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    error_category = models.CharField(max_length=40, blank=True)
    failure_code = models.CharField(max_length=40, blank=True)
    provider_identity_result = models.CharField(max_length=32, blank=True)
    is_recovery = models.BooleanField(default=False)
    authorized_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="authorized_wa_delivery_attempts",
    )
    started_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(models.Q(invite__isnull=False, outbound__isnull=True)
                           | models.Q(invite__isnull=True, outbound__isnull=False)),
                name="pilot_wa_attempt_one_target",
            ),
            models.UniqueConstraint(fields=["invite", "attempt_number"],
                                    condition=models.Q(invite__isnull=False),
                                    name="pilot_wa_attempt_invite_number"),
            models.UniqueConstraint(fields=["outbound", "attempt_number"],
                                    condition=models.Q(outbound__isnull=False),
                                    name="pilot_wa_attempt_out_number"),
        ]


class PilotWhatsAppIncoming(models.Model):
    """Minimal normalized record of an authenticated participant message."""

    invite = models.ForeignKey(PilotWhatsAppInvite, on_delete=models.PROTECT, related_name="replies")
    identity = models.CharField(max_length=64, unique=True)
    correlation_digest = models.CharField(max_length=64, blank=True, default="")
    event_version = models.CharField(max_length=64)
    normalized = models.JSONField()
    external_ai_identity_verified = models.BooleanField(default=False, db_default=False)
    semantic_attempts = models.PositiveSmallIntegerField(default=0)
    semantic_retry_at = models.DateTimeField(null=True, blank=True)
    state = models.CharField(max_length=16, default="pending")
    recorded_at = models.DateTimeField(auto_now_add=True)
    occurred_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=["state", "id"], name="pilot_wa_inbox_ready")]


class PilotWhatsAppIdentityBinding(models.Model):
    """Clinic and instance scoped, verified mapping from a provider ID to a patient."""
    KIND_CHOICES = [("pn", "Phone JID"), ("lid", "Linked ID")]
    PROVENANCE_CHOICES = [("provider_pair", "Provider supplied PN/LID pair"),
                          ("provider_number_lookup", "Provider verified phone-to-JID lookup"),
                          ("operator_confirmed", "Legacy unverified operator assertion"),
                          ("independent_voice_call", "Independent voice challenge"),
                          ("pilot_test_manual", "Manual test-only pilot link"),
                          ("homologation_invite_code", "Homologation invitation code and channel reply")]

    instance = models.CharField(max_length=64)
    clinic = models.ForeignKey(Clinic, on_delete=models.PROTECT, related_name="whatsapp_identity_bindings")
    patient = models.ForeignKey("Patient", on_delete=models.PROTECT, related_name="whatsapp_identity_bindings")
    identity_kind = models.CharField(max_length=8, choices=KIND_CHOICES)
    identity_digest = models.CharField(max_length=64)
    provenance = models.CharField(max_length=24, choices=PROVENANCE_CHOICES)
    provider_number_digest = models.CharField(max_length=64, blank=True, default="")
    provider_number_verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.PROTECT, related_name="verified_whatsapp_identities")
    verified_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["instance", "clinic", "identity_digest"], name="pilot_wa_identity_scoped_unique",
        )]
        indexes = [models.Index(fields=["instance", "clinic", "identity_digest"],
                                name="pilot_wa_identity_lookup")]


class PilotWhatsAppQuarantinedEvent(models.Model):
    """Encrypted, short-lived authenticated inbound event awaiting identity proof."""
    STATE_CHOICES = [("pending", "Pendente"), ("reprocessed", "Reprocessado"), ("expired", "Expirado")]

    event_digest = models.CharField(max_length=64, unique=True)
    instance = models.CharField(max_length=64)
    provenance = models.CharField(max_length=48, default="whatsapp_evolution_messages_upsert")
    encrypted_payload = models.TextField()
    state = models.CharField(max_length=16, choices=STATE_CHOICES, default="pending")
    received_at = models.DateTimeField(default=timezone.now, editable=False)
    expires_at = models.DateTimeField()
    verified_binding = models.ForeignKey(PilotWhatsAppIdentityBinding, null=True, blank=True,
                                         on_delete=models.PROTECT, related_name="reprocessed_events")
    processed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                     on_delete=models.PROTECT, related_name="reprocessed_whatsapp_events")
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["state", "expires_at"], name="pilot_wa_quarantine_ttl")]


class PilotWhatsAppIdentityProof(models.Model):
    """Audited, one-time voice challenge used to bind an unresolved provider PN.

    The provider identity remains opaque and is stored only as an HMAC digest.
    A call-log reference and evidence checksum are required at completion so a
    reviewer can verify the independent contact outside this application.
    """
    STATE_CHOICES = [("pending", "Pendente"), ("awaiting_review", "Aguardando revisão"),
                     ("verified", "Verificado"), ("reprocessed", "Reprocessado"),
                     ("expired", "Expirado")]

    event = models.ForeignKey(PilotWhatsAppQuarantinedEvent, on_delete=models.PROTECT,
                              related_name="identity_proofs")
    instance = models.CharField(max_length=64)
    clinic = models.ForeignKey(Clinic, on_delete=models.PROTECT,
                               related_name="whatsapp_identity_proofs")
    patient = models.ForeignKey("Patient", on_delete=models.PROTECT,
                                related_name="whatsapp_identity_proofs")
    identity_digest = models.CharField(max_length=64)
    challenge_digest = models.CharField(max_length=64)
    state = models.CharField(max_length=16, choices=STATE_CHOICES, default="pending")
    method = models.CharField(max_length=24, default="voice_call")
    call_reference = models.CharField(max_length=120, blank=True)
    evidence_sha256 = models.CharField(max_length=64, blank=True)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                     related_name="requested_whatsapp_identity_proofs")
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.PROTECT,
                                    related_name="verified_whatsapp_identity_proofs")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.PROTECT,
                                    related_name="reviewed_whatsapp_identity_proofs")
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    verified_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reprocessed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["event"], condition=models.Q(state__in=("pending", "awaiting_review")),
            name="pilot_wa_one_pending_proof_per_event",
        )]
        indexes = [models.Index(fields=["state", "expires_at"],
                                name="pilot_wa_identity_proof_ttl")]


class PilotWhatsAppTestIdentityLink(models.Model):
    """Auditable, explicitly test-only manual PN association for a pilot event."""
    event = models.OneToOneField(PilotWhatsAppQuarantinedEvent, on_delete=models.PROTECT,
                                 related_name="test_identity_link")
    binding = models.ForeignKey(PilotWhatsAppIdentityBinding, on_delete=models.PROTECT,
                                related_name="test_link_audits")
    instance = models.CharField(max_length=64)
    clinic = models.ForeignKey(Clinic, on_delete=models.PROTECT,
                               related_name="whatsapp_test_identity_links")
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT,
                                related_name="whatsapp_test_identity_links")
    identity_digest = models.CharField(max_length=64)
    operator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                 related_name="whatsapp_test_identity_links")
    justification = models.CharField(max_length=500)
    fictitious_record_confirmed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["instance", "clinic", "created_at"],
                                name="pilot_wa_test_link_scope")]


class PilotWhatsAppInvitationIdentityLink(models.Model):
    """Auditable test-only proof-of-channel association from a unique invitation reply."""
    event = models.ForeignKey(PilotWhatsAppQuarantinedEvent, on_delete=models.PROTECT,
                              related_name="invitation_identity_links")
    invite = models.ForeignKey(PilotWhatsAppInvite, on_delete=models.PROTECT,
                               related_name="invitation_identity_links")
    authorization = models.ForeignKey(PilotWhatsAppTestContactAuthorization, on_delete=models.PROTECT,
                                      related_name="identity_links")
    binding = models.ForeignKey(PilotWhatsAppIdentityBinding, on_delete=models.PROTECT,
                                related_name="invitation_identity_links")
    instance = models.CharField(max_length=64)
    clinic = models.ForeignKey(Clinic, on_delete=models.PROTECT,
                               related_name="whatsapp_invitation_identity_links")
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT,
                                related_name="whatsapp_invitation_identity_links")
    identity_digest = models.CharField(max_length=64)
    identity_kind = models.CharField(max_length=8, choices=PilotWhatsAppIdentityBinding.KIND_CHOICES)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["event", "identity_digest"],
                                                name="pilot_wa_invite_identity_event_unique")]
        indexes = [models.Index(fields=["instance", "clinic", "created_at"],
                                name="pilot_wa_invite_identity_scope")]

    def clean(self):
        if self.binding_id and (self.binding.instance != self.instance
                                or self.binding.clinic_id != self.clinic_id
                                or self.binding.patient_id != self.patient_id
                                or self.binding.identity_digest != self.identity_digest
                                or self.binding.identity_kind != self.identity_kind
                                or self.binding.provenance != "homologation_invite_code"):
            raise ValidationError("O vínculo de identidade não corresponde à auditoria.")
        if self.event_id and self.event.instance != self.instance:
            raise ValidationError("O evento não corresponde à instância do vínculo.")
        if self.invite_id and (self.invite.instance != self.instance
                               or self.invite.session.consultation.patient_id != self.patient_id
                               or self.invite.session.consultation.clinic_id != self.clinic_id):
            raise ValidationError("O convite não corresponde ao escopo do vínculo.")
        if self.authorization_id and (
                not self.authorization.participant_authorized
                or self.authorization.instance != self.instance
                or self.authorization.patient_id != self.patient_id
                or self.authorization.clinic_id != self.clinic_id
                or self.authorization.consultation_id != self.invite.session.consultation_id):
            raise ValidationError("A autorização não corresponde ao convite e ao vínculo.")

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("A auditoria de associação deve ser preservada.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("A auditoria de associação deve ser preservada.")


class PilotWhatsAppOutbound(models.Model):
    """Durable, idempotent question/clarification/recap delivery intent."""
    invite = models.ForeignKey(PilotWhatsAppInvite, on_delete=models.PROTECT, related_name="outbound_messages")
    correlation_digest = models.CharField(max_length=64, blank=True, default="")
    idempotency_key = models.CharField(max_length=96, unique=True)
    revision = models.PositiveBigIntegerField()
    question_id = models.CharField(max_length=3)
    kind = models.CharField(max_length=16)
    text = models.TextField()
    state = models.CharField(max_length=16, default="pending")
    attempts = models.PositiveSmallIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now)
    started_at = models.DateTimeField(null=True)
    provider_message_id = models.CharField(max_length=200, null=True)
    failure_code = models.CharField(max_length=32, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["state", "available_at"], name="pilot_wa_out_ready")]


class PilotWhatsAppOperationalEvent(models.Model):
    """Allowlisted operational signals. Never stores participant content or identifiers."""
    KIND_CHOICES = [
        ("invitation_queued", "Convite na fila"), ("invitation_sent", "Convite enviado"),
        ("interview_started", "Pré-consulta iniciada"), ("interview_paused", "Pré-consulta pausada"),
        ("interview_resumed", "Pré-consulta retomada"), ("interview_completed", "Pré-consulta concluída"),
        ("interview_declined", "Participação recusada"), ("delivery_attention", "Envio requer atenção"),
        ("inbound_received", "Resposta recebida"), ("inbound_processed", "Resposta processada"),
        ("outbound_queued", "Próxima pergunta preparada"),
        ("outbound_accepted", "Mensagem aceita pelo provedor"),
        ("outbound_response_observed", "Resposta posterior observada"),
    ]
    consultation = models.ForeignKey(Consultation, on_delete=models.PROTECT, related_name="pilot_wa_events")
    outbound = models.ForeignKey(
        PilotWhatsAppOutbound, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="operational_events",
    )
    kind = models.CharField(max_length=32, choices=KIND_CHOICES)
    occurred_at = models.DateTimeField(default=timezone.now)


class PilotDocument(models.Model):
    """Logical document identity within a fictitious interview."""

    session = models.ForeignKey(InterviewSession, on_delete=models.PROTECT, related_name="pilot_documents")
    current_version = models.ForeignKey(
        "PilotDocumentVersion", null=True, on_delete=models.PROTECT, related_name="+",
    )


class PilotDocumentVersion(models.Model):
    """Immutable source metadata and durable processing state."""

    document = models.ForeignKey(PilotDocument, on_delete=models.PROTECT, related_name="versions")
    operator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    version = models.CharField(max_length=64, unique=True)
    blob_ref = models.CharField(max_length=32, unique=True)
    sha256 = models.CharField(max_length=64)
    filename = models.CharField(max_length=180)
    mime_type = models.CharField(max_length=32)
    size_bytes = models.PositiveIntegerField()
    state = models.CharField(max_length=16, default="queued")
    available_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["state", "available_at"], name="pilot_doc_queue_ready")]


class PilotDocumentAttempt(models.Model):
    """One correlated document.v1 attempt and its retained outcome."""

    document_version = models.ForeignKey(PilotDocumentVersion, on_delete=models.PROTECT, related_name="attempts")
    number = models.PositiveSmallIntegerField()
    request = models.JSONField()
    result = models.JSONField(null=True)
    result_version = models.CharField(max_length=64, blank=True)
    state = models.CharField(max_length=16, default="processing")
    lease_until = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["document_version", "number"], name="pilot_doc_attempt_unique"),
        ]


class PilotConversationMedia(models.Model):
    """Immutable private media attached to one authenticated WhatsApp input."""

    KIND_CHOICES = [("audio", "Áudio"), ("image", "Imagem"), ("pdf", "PDF")]
    STATE_CHOICES = [
        ("download_pending", "Download pendente"), ("downloading", "Baixando"),
        ("queued", "Na fila"), ("processing", "Processando"),
        ("succeeded", "Processado"), ("failed", "Falha"), ("rejected", "Rejeitado"),
    ]

    incoming = models.OneToOneField(
        PilotWhatsAppIncoming, on_delete=models.PROTECT, related_name="private_media",
    )
    kind = models.CharField(max_length=8, choices=KIND_CHOICES)
    blob_ref = models.CharField(max_length=32, unique=True, null=True, blank=True)
    source_version = models.CharField(max_length=64, unique=True)
    sha256 = models.CharField(max_length=64, blank=True, default="")
    mime_type = models.CharField(max_length=40)
    filename = models.CharField(max_length=180)
    size_bytes = models.PositiveBigIntegerField(null=True, blank=True)
    session_revision = models.PositiveBigIntegerField()
    metadata = models.JSONField(default=dict, blank=True)
    # Evolution needs the original WebMessageInfo to decrypt media. Keep the
    # provider envelope encrypted only until download succeeds or its short TTL.
    encrypted_provider_message = models.TextField(blank=True, default="")
    provider_payload_expires_at = models.DateTimeField(null=True, blank=True)
    state = models.CharField(max_length=16, choices=STATE_CHOICES, default="queued")
    failure_code = models.CharField(max_length=48, blank=True, default="")
    available_at = models.DateTimeField(default=timezone.now)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["state", "available_at", "incoming"],
                                name="pilot_media_queue_ready")]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("A origem privada de mídia é imutável.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("A origem privada de mídia deve ser preservada.")


class PilotConversationMediaAttempt(models.Model):
    """Versioned processing result; it never overwrites the received original."""

    media = models.ForeignKey(PilotConversationMedia, on_delete=models.PROTECT, related_name="attempts")
    number = models.PositiveSmallIntegerField()
    capability = models.CharField(max_length=24)
    processor_id = models.CharField(max_length=80)
    processor_version = models.CharField(max_length=80)
    request = models.JSONField()
    result = models.JSONField(null=True)
    result_version = models.CharField(max_length=64, blank=True)
    state = models.CharField(max_length=12, default="processing")
    lease_until = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["media", "number"],
                                                name="pilot_media_attempt_unique")]
        indexes = [models.Index(fields=["state", "lease_until"], name="pilot_media_attempt_lease")]


class PilotSemanticWork(models.Model):
    """Durable semantic stage for one authenticated conversation input.

    Media acquisition/transcription remains owned by the I8 media pipeline. This
    row starts only after a text input or a media transcript/extraction is ready
    for interpretation, so a successful transcription is never mistaken for a
    completed conversational turn.
    """

    STATE_CHOICES = [
        ("queued", "Aguardando interpretação"),
        ("processing", "Interpretando"),
        ("retrying", "Aguardando provedor"),
        ("applied", "Aplicado à entrevista"),
        ("no_fields", "Sem novos campos relevantes"),
        ("obsolete", "Revisão obsoleta"),
        ("blocked", "Bloqueado por política"),
        ("needs_attention", "Intervenção necessária"),
    ]

    incoming = models.OneToOneField(
        PilotWhatsAppIncoming, on_delete=models.PROTECT, related_name="semantic_work",
    )
    media = models.ForeignKey(
        PilotConversationMedia, null=True, blank=True, on_delete=models.PROTECT,
        related_name="semantic_work_items",
    )
    source_version = models.CharField(max_length=64)
    expected_revision = models.PositiveBigIntegerField()
    state = models.CharField(max_length=20, choices=STATE_CHOICES, default="queued")
    attempt_count = models.PositiveSmallIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now)
    lease_until = models.DateTimeField(null=True, blank=True)
    failure_code = models.CharField(max_length=64, blank=True, default="")
    provider_id = models.CharField(max_length=80, blank=True, default="")
    model_id = models.CharField(max_length=120, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["state", "available_at", "id"], name="pilot_semantic_ready"),
            models.Index(fields=["state", "lease_until"], name="pilot_semantic_lease"),
        ]


class PilotSemanticAttempt(models.Model):
    """Append-only record of a semantic provider/validation attempt."""

    STATE_CHOICES = [
        ("processing", "Em andamento"), ("proposed", "Proposta validada"),
        ("applied", "Aplicada"), ("retrying", "Retentativa agendada"),
        ("no_fields", "Sem campos relevantes"), ("rejected", "Contrato rejeitado"),
        ("obsolete", "Resultado obsoleto"), ("blocked", "Bloqueada"),
        ("failed", "Falha terminal"),
    ]

    work = models.ForeignKey(PilotSemanticWork, on_delete=models.PROTECT, related_name="attempts")
    number = models.PositiveSmallIntegerField()
    source_version = models.CharField(max_length=64)
    expected_revision = models.PositiveBigIntegerField()
    provider_id = models.CharField(max_length=80, blank=True, default="")
    model_id = models.CharField(max_length=120, blank=True, default="")
    state = models.CharField(max_length=16, choices=STATE_CHOICES, default="processing")
    failure_code = models.CharField(max_length=64, blank=True, default="")
    result = models.JSONField(null=True, blank=True)
    result_version = models.CharField(max_length=64, blank=True, default="")
    latency_ms = models.PositiveIntegerField(null=True, blank=True)
    retry_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["work", "number"],
                                                name="pilot_semantic_attempt_unique")]
        indexes = [models.Index(fields=["state", "started_at"], name="pilot_semantic_attempt_state")]


class PilotEvidenceContext(models.Model):
    """Current material-evidence fingerprint, independent from interview revision."""

    session = models.OneToOneField(InterviewSession, on_delete=models.PROTECT, related_name="evidence_context")
    revision = models.PositiveBigIntegerField(default=0)
    context_id = models.CharField(max_length=64)
    updated_at = models.DateTimeField(auto_now=True)


class PilotPublicationCandidate(models.Model):
    """Versioned immutable snapshot assembled from the confirmed P9 and E7 evidence."""

    CURRENT = "current"
    SUPERSEDED = "superseded"
    session = models.ForeignKey(InterviewSession, on_delete=models.PROTECT, related_name="publication_candidates")
    number = models.PositiveBigIntegerField()
    version = models.CharField(max_length=64)
    context_id = models.CharField(max_length=64)
    evidence_revision = models.PositiveBigIntegerField()
    interview_revision = models.PositiveBigIntegerField()
    content = models.JSONField()
    evidence = models.JSONField(default=list)
    gaps = models.JSONField(default=dict)
    state = models.CharField(max_length=16, default=CURRENT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="pilot_publication_candidates")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "number"], name="pilot_candidate_session_number"),
            models.UniqueConstraint(fields=["session"], condition=models.Q(state="current"),
                                    name="pilot_one_current_candidate"),
            models.CheckConstraint(condition=models.Q(state__in=["current", "superseded"]),
                                   name="pilot_candidate_state"),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            original = type(self).objects.get(pk=self.pk)
            immutable = ("session_id", "number", "version", "context_id", "evidence_revision",
                         "interview_revision", "content", "evidence", "gaps", "created_by_id", "created_at")
            if any(getattr(self, name) != getattr(original, name) for name in immutable):
                raise ValidationError("Candidatos versionados não podem ser sobrescritos.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Candidatos versionados devem ser preservados.")


class PilotPublication(models.Model):
    """Versioned E8 publication; deliberately separate from legacy ClinicalPublication."""

    CURRENT = "current"
    REVALIDATION = "requires_revalidation"
    WITHDRAWN = "withdrawn"
    session = models.ForeignKey(InterviewSession, on_delete=models.PROTECT, related_name="pilot_publications")
    candidate = models.ForeignKey(PilotPublicationCandidate, on_delete=models.PROTECT,
                                  related_name="publications")
    revision = models.PositiveBigIntegerField()
    state = models.CharField(max_length=24, default=CURRENT)
    partial = models.BooleanField(default=False)
    evidence_revision = models.PositiveBigIntegerField()
    context_id = models.CharField(max_length=64)
    candidate_version = models.CharField(max_length=64)
    content_snapshot = models.JSONField()
    evidence_snapshot = models.JSONField(default=list)
    gaps_snapshot = models.JSONField(default=dict)
    acknowledged_documents = models.JSONField(default=list)
    published_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                     related_name="pilot_publications")
    published_at = models.DateTimeField(auto_now_add=True)
    withdrawn_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                     related_name="pilot_publications_withdrawn")
    withdrawn_at = models.DateTimeField(null=True, blank=True)
    withdrawal_reason = models.CharField(max_length=1000, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "revision"], name="pilot_publication_session_revision"),
            models.UniqueConstraint(fields=["session"], condition=models.Q(state="current"),
                                    name="pilot_one_current_publication"),
            models.CheckConstraint(condition=models.Q(state__in=["current", "requires_revalidation", "withdrawn"]),
                                   name="pilot_publication_state"),
            models.CheckConstraint(
                condition=(models.Q(state="withdrawn", withdrawn_by__isnull=False, withdrawn_at__isnull=False)
                           | (~models.Q(state="withdrawn") & models.Q(withdrawn_by__isnull=True,
                                                                    withdrawn_at__isnull=True))),
                name="pilot_withdrawal_metadata",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            original = type(self).objects.get(pk=self.pk)
            immutable = ("session_id", "candidate_id", "revision", "partial", "evidence_revision",
                         "context_id", "candidate_version", "content_snapshot", "evidence_snapshot",
                         "gaps_snapshot", "acknowledged_documents", "published_by_id", "published_at")
            if any(getattr(self, name) != getattr(original, name) for name in immutable):
                raise ValidationError("Versões de publicação não podem ser sobrescritas.")
        elif self.candidate.session_id != self.session_id:
            raise ValidationError("Candidato e publicação devem pertencer à mesma entrevista.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Histórico de publicação deve ser preservado.")


class MedicalReview(models.Model):
    PENDING = "pending"
    IN_REVIEW = "in_review"
    COMPLETED = "completed"
    publication = models.OneToOneField(PilotPublication, on_delete=models.PROTECT, related_name="medical_review")
    revision = models.PositiveBigIntegerField(default=0)
    state = models.CharField(max_length=16, default=PENDING)
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="pilot_reviews_started")
    started_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                     related_name="pilot_reviews_completed")
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(state__in=["pending", "in_review", "completed"]),
                                   name="pilot_review_state"),
            models.CheckConstraint(
                condition=(models.Q(state="pending", started_by__isnull=True, started_at__isnull=True,
                                    completed_by__isnull=True, completed_at__isnull=True)
                           | models.Q(state="in_review", started_by__isnull=False, started_at__isnull=False,
                                     completed_by__isnull=True, completed_at__isnull=True)
                           | models.Q(state="completed", started_by__isnull=False, started_at__isnull=False,
                                     completed_by__isnull=False, completed_at__isnull=False)),
                name="pilot_review_actor_timestamps",
            ),
        ]


class MedicalCorrection(models.Model):
    review = models.ForeignKey(MedicalReview, on_delete=models.PROTECT, related_name="corrections")
    publication_revision = models.PositiveBigIntegerField()
    item_key = models.CharField(max_length=120)
    previous_value = models.TextField()
    replacement = models.TextField()
    reason = models.CharField(max_length=1000)
    evidence_references = models.JSONField(default=list)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                              related_name="pilot_medical_corrections")
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Correções médicas devem ser preservadas como eventos append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Correções médicas devem ser preservadas.")


class PilotPublicationEvent(models.Model):
    """Append-only domain audit for candidate, publication, evidence and review actions."""

    session = models.ForeignKey(InterviewSession, on_delete=models.PROTECT, related_name="publication_events")
    candidate = models.ForeignKey(PilotPublicationCandidate, null=True, blank=True,
                                  on_delete=models.PROTECT, related_name="events")
    publication = models.ForeignKey(PilotPublication, null=True, blank=True,
                                    on_delete=models.PROTECT, related_name="events")
    review = models.ForeignKey(MedicalReview, null=True, blank=True,
                               on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                              related_name="pilot_publication_events")
    action = models.CharField(max_length=32)
    origin = models.CharField(max_length=32)
    occurred_at = models.DateTimeField(auto_now_add=True)
    data = models.JSONField(default=dict)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Eventos de publicação não podem ser sobrescritos.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Eventos de publicação devem ser preservados.")
