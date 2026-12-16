"""Session-scoped external-AI authorization uses only fictitious fixtures."""
import os
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.utils import timezone

from . import ai_session_gate, interview, whatsapp
from .models import (InterviewSession, PilotConversationalAISessionGateEvent, PilotWhatsAppIncoming,
                     PilotWhatsAppInvite, PilotWhatsAppOutbound, PilotWhatsAppTestContactAuthorization)
from .test_interview import DemoActors


class ExternalAISessionGateTests(DemoActors, TestCase):
    def setUp(self):
        super().setUp()
        self.operate("invite")
        self.current = self.respond("Sim, aceito.")
        self.current = self.operate("present")
        self.session_id = self.current.session_id
        self.invite = PilotWhatsAppInvite.objects.create(
            session_id=self.session_id, operator=self.reception_user, instance="fictional-groq-test",
            recipient="5511999000101", reply_code="A1B2C3D4E5F6", expected_revision=self.current.revision,
            state="accepted", active=True, started_at=timezone.now(),
        )
        PilotWhatsAppTestContactAuthorization.objects.create(
            consultation=self.case, patient=self.case.patient, clinic=self.clinic,
            instance=self.invite.instance, authorized_by=self.reception_user,
            participant_authorized=True,
        )
        self.flags = {
            "PRECONSULTA_DEPLOYMENT_ENV": "homologation",
            "PRECONSULTA_CONVERSATIONAL_AI_ENABLED": "true",
            "PRECONSULTA_CONVERSATIONAL_AI_PROVIDER": "openai_compatible",
            "PRECONSULTA_AI_ALLOW_EXTERNAL_DATA": "true",
            "PRECONSULTA_AI_SESSION_GATE_ENABLED": "true",
            "PRECONSULTA_AI_DEMO_ALLOWED_SESSION_IDS": str(self.session_id),
            "PRECONSULTA_AI_DEMO_ALLOWED_CONSULTATION_IDS": str(self.case.pk),
            "PRECONSULTA_AI_BASE_URL": "https://api.groq.com/openai/v1",
            "PRECONSULTA_AI_MODEL": "qwen/qwen3.8-27b",
            "PRECONSULTA_AI_API_KEY": "fictional-test-key",
            "PILOT_WA_TEST_ALLOWED_PATIENT_IDS": str(self.case.patient_id),
        }

    def enable(self, *, session_id=None, actor=None, **kwargs):
        return ai_session_gate.set_external_ai_session_gate(
            session_id or self.session_id, actor=actor or self.admin_user, enabled=True,
            reason="Demonstração fictícia autorizada pela equipe.",
            fictitious_data_confirmed=True, **kwargs,
        )

    def test_external_ai_requires_runtime_scope_and_an_audited_grant(self):
        with patch.dict(os.environ, self.flags):
            self.assertIsNone(ai_session_gate.active_external_gate_event(self.session_id))
            grant = self.enable()
            self.assertEqual(grant.operator_id, self.admin_user.pk)
            self.assertTrue(grant.fictitious_data_confirmed)
            self.assertEqual(ai_session_gate.active_external_gate_event(self.session_id).pk, grant.pk)

            other_case = type(self.case).objects.create(
                slug="demo-gate-other-session", clinic=self.clinic, doctor=self.doctor,
                patient=self.case.patient, scheduled_for=timezone.now(),
                status=type(self.case).STATUS_NOT_STARTED,
            )
            other_session = interview.create_session(other_case.pk, actor=self.reception_user)
            self.assertIsNone(ai_session_gate.active_external_gate_event(other_session.session_id))
            with patch.dict(os.environ, {
                "PRECONSULTA_AI_DEMO_ALLOWED_SESSION_IDS": f"{self.session_id},{other_session.session_id}",
            }):
                self.assertFalse(ai_session_gate._eligible_fictitious_invite(
                    InterviewSession.objects.get(pk=other_session.session_id),
                ))
                self.assertIsNone(ai_session_gate.active_external_gate_event(other_session.session_id))
            with patch.dict(os.environ, {
                "PRECONSULTA_AI_DEMO_ALLOWED_CONSULTATION_IDS": f"{self.case.pk},999999",
            }):
                self.assertIsNone(ai_session_gate.active_external_gate_event(self.session_id))

            with patch.dict(os.environ, {"PRECONSULTA_CONVERSATIONAL_AI_ENABLED": "false"}):
                self.assertIsNone(ai_session_gate.active_external_gate_event(self.session_id))

    def test_revoke_is_append_only_and_invalidates_an_inflight_candidate(self):
        with patch.dict(os.environ, self.flags):
            grant = self.enable()
            self.assertTrue(ai_session_gate.candidate_gate_is_current(self.session_id, grant.pk))
            revoke = ai_session_gate.set_external_ai_session_gate(
                self.session_id, actor=self.admin_user, enabled=False,
                reason="Pausar a demonstração externa.",
            )
            self.assertFalse(revoke.enabled)
            self.assertFalse(ai_session_gate.candidate_gate_is_current(self.session_id, grant.pk))
            self.assertIsNone(ai_session_gate.active_external_gate_event(self.session_id))
            self.assertEqual(PilotConversationalAISessionGateEvent.objects.filter(session_id=self.session_id).count(), 2)
            with self.assertRaises(ValidationError):
                grant.delete()
            with self.assertRaises(ValidationError):
                PilotConversationalAISessionGateEvent.objects.filter(pk=grant.pk).update(enabled=False)
            with self.assertRaises(ValidationError):
                PilotConversationalAISessionGateEvent.objects.filter(pk=grant.pk).delete()

    def test_enable_rejects_staffless_operator_and_missing_fictional_confirmation(self):
        with patch.dict(os.environ, self.flags):
            with self.assertRaises(PermissionDenied):
                self.enable(actor=self.doctor_user)
            with self.assertRaises(ai_session_gate.AISessionGateError) as error:
                ai_session_gate.set_external_ai_session_gate(
                    self.session_id, actor=self.admin_user, enabled=True,
                    reason="Demonstração fictícia autorizada pela equipe.",
                    fictitious_data_confirmed=False,
                )
            self.assertEqual(error.exception.code, "fictitious_data_confirmation_required")
            self.assertFalse(PilotConversationalAISessionGateEvent.objects.exists())

    def test_enable_is_blocked_outside_homologation_or_without_session_allowlist(self):
        for overrides, expected in (
            ({"PRECONSULTA_DEPLOYMENT_ENV": "production"}, "external_ai_configuration_not_ready"),
            ({"PRECONSULTA_AI_DEMO_ALLOWED_SESSION_IDS": "999999"}, "external_ai_configuration_not_ready"),
        ):
            with self.subTest(overrides=overrides), patch.dict(os.environ, self.flags), patch.dict(os.environ, overrides):
                with self.assertRaises(ai_session_gate.AISessionGateError) as error:
                    self.enable()
                self.assertEqual(error.exception.code, expected)
        self.assertFalse(PilotConversationalAISessionGateEvent.objects.exists())

    def test_whatsapp_worker_does_not_call_external_provider_without_the_session_grant(self):
        now = timezone.now()
        PilotWhatsAppOutbound.objects.create(
            invite=self.invite, idempotency_key="gate-test-p1", revision=self.current.revision,
            question_id="P1", kind="question", text="Pergunta fictícia de teste?", state="accepted",
            started_at=now,
        )
        incoming = PilotWhatsAppIncoming.objects.create(
            invite=self.invite, identity="a" * 64, event_version="test.v1",
            normalized={"data": {"content": {"text": "Aconteceu algo fictício que não sei explicar."}}},
            state="pending", occurred_at=now,
        )
        with patch.dict(os.environ, self.flags), patch(
            "preconsultas.conversational_ai.interpret_answer",
        ) as interpret:
            candidate = whatsapp._semantic_reply_candidate(incoming.pk)
        self.assertIsNone(candidate)
        interpret.assert_not_called()
        whatsapp._apply_reply_locked(incoming.pk)
        incoming.refresh_from_db()
        self.assertEqual(incoming.state, "applied")
        evaluation = InterviewSession.objects.get(pk=self.session_id).events.filter(
            kind="response_evaluated",
        ).latest("pk")
        self.assertEqual(evaluation.data["classification"], "ambiguous")
        self.assertNotIn("interpreter", evaluation.data)

    def test_external_provider_does_not_receive_pregrant_history(self):
        from .models import InterviewEvent

        with patch.dict(os.environ, self.flags):
            old = InterviewEvent.objects.create(
                session_id=self.session_id, kind="response_evaluated", question_id="P1",
                data={"source_text": "Relato fictício prévio.", "fields": {"complaint": "relato"}},
            )
            self.enable()
            now = timezone.now()
            PilotWhatsAppOutbound.objects.create(
                invite=self.invite, idempotency_key="gate-history-p1", revision=self.current.revision,
                question_id="P1", kind="question", text="Pergunta fictícia?", state="accepted", started_at=now,
            )
            incoming = PilotWhatsAppIncoming.objects.create(
                invite=self.invite, identity="b" * 64, event_version="test.v1",
                normalized={"data": {"content": {"text": "Resposta fictícia atual."}}},
                state="pending", occurred_at=now,
            )
            with patch("preconsultas.conversational_ai.interpret_answer", return_value=None) as interpret:
                whatsapp._semantic_reply_candidate(incoming.pk)
            interpret.assert_called_once()
            self.assertEqual(interpret.call_args.kwargs["previous_answers"], [])
            self.assertEqual(interpret.call_args.kwargs["previous_fields"], {})
            self.assertTrue(InterviewEvent.objects.filter(pk=old.pk).exists())
