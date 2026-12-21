"""Session-scoped external-AI authorization uses only fictitious fixtures."""
import os
from datetime import timedelta
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.utils import timezone

from . import ai_session_gate, interview, whatsapp
from .models import (InterviewSession, PilotConversationalAIDemoContactPolicyEvent,
                     PilotConversationalAISessionGateEvent, PilotWhatsAppIncoming,
                     PilotWhatsAppInvite, PilotWhatsAppOutbound, PilotWhatsAppQuarantinedEvent,
                     PilotWhatsAppTestContactAuthorization)
from .test_interview import DemoActors
from .test_pilot_whatsapp_e9 import WhatsAppE9Fixture
from .test_pilot_whatsapp import CONFIG, RECIPIENT
from .conversational_ai import Interpretation, InterpretationError


class ExternalAISessionGateTests(DemoActors, TestCase):
    def setUp(self):
        super().setUp()
        self.operate("invite")
        self.session_id = self.current.session_id
        self.invite = PilotWhatsAppInvite.objects.create(
            session_id=self.session_id, operator=self.reception_user, instance="fictional-groq-test",
            recipient="5511999000101", reply_code="A1B2C3D4E5F6", expected_revision=self.current.revision,
            state="accepted", active=True, started_at=timezone.now(),
        )
        self.case.patient.phone = self.invite.recipient
        self.case.patient.save(update_fields=["phone"])
        consent = PilotWhatsAppIncoming.objects.create(
            invite=self.invite, identity="c" * 64, event_version="test.v1",
            normalized={}, state="applied", external_ai_identity_verified=True,
        )
        self.current = interview.record_whatsapp_agreement(
            self.session_id, actor=self.reception_user, expected_revision=self.current.revision,
            source_text="CONFIRMO", accepted=True, channel_event_id=consent.pk, channel_incoming=consent,
        )
        self.current = self.operate("present")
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
            "PRECONSULTA_AI_DEMO_POLICY_OPERATOR": self.admin_user.get_username(),
            "PRECONSULTA_AI_DEMO_APPROVED_CONTACTS": ai_session_gate.contact_policy_entry(self.case, self.invite),
            "PRECONSULTA_AI_BASE_URL": "https://api.groq.com/openai/v1",
            "PRECONSULTA_AI_MODEL": "qwen/qwen3.8-27b",
            "PRECONSULTA_AI_API_KEY": "fictional-test-key",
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
            with patch.dict(os.environ, {"PRECONSULTA_AI_DEMO_APPROVED_CONTACTS": ""}):
                self.assertIsNone(ai_session_gate.active_external_gate_event(self.session_id))

            with patch.dict(os.environ, {"PRECONSULTA_CONVERSATIONAL_AI_PROVIDER": "openai_responses"}):
                self.assertTrue(ai_session_gate.external_provider_selected())
                with patch.dict(os.environ, {"PRECONSULTA_AI_BASE_URL": ""}):
                    self.assertTrue(ai_session_gate._external_runtime_ready())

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

    def test_enable_is_blocked_outside_homologation_or_without_policy_operator(self):
        for overrides, expected in (
            ({"PRECONSULTA_DEPLOYMENT_ENV": "production"}, "external_ai_configuration_not_ready"),
            ({"PRECONSULTA_AI_DEMO_POLICY_OPERATOR": self.reception_user.get_username()},
             "external_ai_configuration_not_ready"),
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
            state="pending", occurred_at=now, external_ai_identity_verified=True,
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
                state="pending", occurred_at=now, external_ai_identity_verified=True,
            )
            with patch("preconsultas.conversational_ai.interpret_answer", return_value=None) as interpret:
                whatsapp._semantic_reply_candidate(incoming.pk)
            interpret.assert_called_once()
            self.assertEqual(interpret.call_args.kwargs["previous_answers"], [])
            self.assertEqual(interpret.call_args.kwargs["previous_fields"], {})
            self.assertTrue(InterviewEvent.objects.filter(pk=old.pk).exists())

    def test_audited_contact_policy_can_replace_private_allowlist_and_can_be_revoked(self):
        from .models import PilotConversationalAIDemoContactPolicyEvent

        flags = {**self.flags, "PRECONSULTA_AI_DEMO_APPROVED_CONTACTS": "",
                 "PRECONSULTA_AI_DEMO_CONTACT_POLICY_UI_ENABLED": "true"}
        with patch.dict(os.environ, flags):
            approval = ai_session_gate.set_demo_contact_policy(
                actor=self.admin_user, patient_id=self.case.patient_id, clinic_id=self.case.clinic_id,
                instance=self.invite.instance, enabled=True,
                reason="Contato fictício controlado para demonstração da entrevista.",
                fictitious_data_confirmed=True,
            )
            self.assertTrue(approval.enabled)
            self.assertNotIn(self.case.patient.phone, approval.contact_fingerprint)
            self.assertTrue(ai_session_gate._eligible_fictitious_invite(
                InterviewSession.objects.get(pk=self.session_id),
            ))
            self.enable()
            self.assertIsNotNone(ai_session_gate.active_external_gate_event(self.session_id))
            self.case.patient.phone = "5511999000199"
            self.case.patient.save(update_fields=["phone"])
            revocation = ai_session_gate.set_demo_contact_policy(
                actor=self.admin_user, patient_id=self.case.patient_id, clinic_id=self.case.clinic_id,
                instance=self.invite.instance, enabled=False,
                reason="Revogar autorização do contato de teste.",
            )
            self.assertFalse(revocation.enabled)
            self.assertEqual(revocation.contact_fingerprint, approval.contact_fingerprint)
            self.assertIsNone(ai_session_gate.active_external_gate_event(self.session_id))
            self.assertEqual(PilotConversationalAIDemoContactPolicyEvent.objects.count(), 2)

    def test_contact_policy_revocation_overrides_legacy_allowlist(self):
        flags = {**self.flags, "PRECONSULTA_AI_DEMO_CONTACT_POLICY_UI_ENABLED": "true"}
        with patch.dict(os.environ, flags):
            ai_session_gate.set_demo_contact_policy(
                actor=self.admin_user, patient_id=self.case.patient_id, clinic_id=self.case.clinic_id,
                instance=self.invite.instance, enabled=True,
                reason="Contato fictício controlado para demonstração da entrevista.",
                fictitious_data_confirmed=True,
            )
            self.enable()
            self.assertTrue(ai_session_gate._contact_is_approved(
                InterviewSession.objects.get(pk=self.session_id), self.invite,
            ))
            ai_session_gate.set_demo_contact_policy(
                actor=self.admin_user, patient_id=self.case.patient_id, clinic_id=self.case.clinic_id,
                instance=self.invite.instance, enabled=False,
                reason="Revogar autorização do contato de teste.",
            )
            self.assertFalse(ai_session_gate._contact_is_approved(
                InterviewSession.objects.get(pk=self.session_id), self.invite,
            ))

    def test_contact_policy_is_rejected_without_explicit_fake_data_confirmation(self):
        with patch.dict(os.environ, self.flags | {"PRECONSULTA_AI_DEMO_CONTACT_POLICY_UI_ENABLED": "true"}):
            with self.assertRaises(ValidationError) as error:
                ai_session_gate.set_demo_contact_policy(
                    actor=self.admin_user, patient_id=self.case.patient_id, clinic_id=self.case.clinic_id,
                    instance=self.invite.instance, enabled=True,
                    reason="Contato fictício controlado para demonstração da entrevista.",
                    fictitious_data_confirmed=False,
                )
        self.assertIn("fictício", str(error.exception))
        self.assertFalse(PilotConversationalAIDemoContactPolicyEvent.objects.exists())




class AutomaticExternalAIProviderTests(WhatsAppE9Fixture, TestCase):
    def policy(self, *cases):
        approved = []
        for case in cases:
            case.patient.refresh_from_db()
            approved.append(f"{case.patient_id}:{case.clinic_id}:{CONFIG.instance}:{case.patient.phone}")
        return patch.dict(os.environ, {
            "PRECONSULTA_DEPLOYMENT_ENV": "homologation",
            "PRECONSULTA_CONVERSATIONAL_AI_ENABLED": "true",
            "PRECONSULTA_CONVERSATIONAL_AI_PROVIDER": "openai_compatible",
            "PRECONSULTA_AI_ALLOW_EXTERNAL_DATA": "true",
            "PRECONSULTA_AI_SESSION_GATE_ENABLED": "true",
            "PRECONSULTA_AI_DEMO_POLICY_OPERATOR": self.admin_user.get_username(),
            "PRECONSULTA_AI_DEMO_APPROVED_CONTACTS": ",".join(approved),
            "PRECONSULTA_AI_BASE_URL": "https://api.groq.com/openai/v1",
            "PRECONSULTA_AI_MODEL": "qwen/qwen3.8-27b",
            "PRECONSULTA_AI_API_KEY": "fictional-test-key",
        })

    def another_invite(self, number):
        models = type(self.case)
        patient = self.case.patient
        if number != RECIPIENT:
            patient = type(patient).objects.create(name="Segundo paciente fictício", phone=number)
        case = models.objects.create(
            slug="next-fictional-groq", clinic=self.clinic, doctor=self.doctor,
            patient=patient, scheduled_for=timezone.now() + timedelta(hours=2),
        )
        session_id, invite_id = whatsapp.start_from_consultation(
            case.pk, actor=self.reception_user, recipient=number, config=CONFIG, send_authorized=True,
        )
        whatsapp.drain(self.fake)
        return case, session_id, invite_id

    def test_first_p1_and_future_consecutive_session_get_individual_grants(self):
        self.boot_invitation()
        with self.policy(self.case):
            self.answer("CONFIRMO", "AUTO-P0")
            grant = ai_session_gate.active_external_gate_event(self.session_id)
            self.assertEqual(grant.operator_id, self.admin_user.pk)
            self.assertEqual(InterviewSession.objects.get(pk=self.session_id).current_question, "P1")
            text = "Relato da primeira entrevista."
            with patch("preconsultas.conversational_ai.interpret_answer", return_value=Interpretation(
                "sufficient", {"reason": text}, None, "fake", "fake", 2,
                {"reason": [{"turn": "current", "quote": text}]},
            )) as interpret:
                self.answer(text, "AUTO-P1")
            interpret.assert_called_once()
            session = InterviewSession.objects.get(pk=self.session_id)
            self.assertEqual(session.current_question, "P2")
            whatsapp.cancel_interview_session(session.pk, actor=self.reception_user,
                                              expected_revision=session.revision, reason="Encerrar ensaio fictício.")
            _, second_id, _ = self.another_invite(RECIPIENT)
            self.answer("CONFIRMO", "AUTO-NEXT-P0")
            second_grant = ai_session_gate.active_external_gate_event(second_id)
            self.assertNotEqual(second_grant.pk, grant.pk)
            with patch("preconsultas.conversational_ai.interpret_answer", return_value=None) as interpret:
                self.answer("Motivo fictício para a consulta.", "AUTO-NEXT-P1")
            self.assertEqual(interpret.call_args.kwargs["previous_answers"], [])
        self.assertEqual(PilotConversationalAISessionGateEvent.objects.filter(enabled=True).count(), 2)
        self.assertEqual(PilotConversationalAISessionGateEvent.objects.filter(enabled=False).count(), 1)

    def test_provider_failure_preserves_original_turn_and_blocks_later_reply_order(self):
        from .models import InterviewEvent

        self.boot_invitation()
        with self.policy(self.case):
            self.answer("CONFIRMO", "AUTO-OUTAGE-P0")
            first = "Tenho uma dor fictícia no joelho que começou há cinco dias."
            with patch("preconsultas.conversational_ai.interpret_answer",
                       side_effect=InterpretationError("transport_unavailable")):
                self.answer(first, "AUTO-OUTAGE-P1")
            original = self.invite.replies.get(normalized__data__provider_message_id="AUTO-OUTAGE-P1")
            self.assertEqual((original.state, original.semantic_attempts), ("pending", 1))
            self.assertIsNotNone(original.semantic_retry_at)
            self.assertFalse(InterviewEvent.objects.filter(session_id=self.session_id, kind="response",
                                                            question_id="P1").exists())
            self.assertEqual(InterviewSession.objects.get(pk=self.session_id).current_question, "P1")

            with patch("preconsultas.whatsapp.conversational_ai.interpret_answer") as later_model:
                self.answer("Quero acrescentar outra informação fictícia.", "AUTO-OUTAGE-P1-LATER")
                later_model.assert_not_called()
            self.assertGreaterEqual(self.invite.replies.filter(state="pending").count(), 2)

    def test_two_contacts_have_separate_context_and_revocation_is_respected(self):
        self.boot_invitation()
        self.case.patient.refresh_from_db()
        other_number = "5511987654321"
        other, second_id, _ = self.another_invite(other_number)

        def second_answer(text, event_id):
            event = self.event(text, event_id)
            event["data"]["key"]["remoteJid"] = f"{other_number}@s.whatsapp.net"
            self.assertEqual(self.post(event).status_code, 202)
            whatsapp.drain(self.fake)

        with self.policy(self.case, other):
            self.answer("CONFIRMO", "TWO-P0-A")
            second_answer("CONFIRMO", "TWO-P0-B")
            first_grant = ai_session_gate.active_external_gate_event(self.session_id)
            second_grant = ai_session_gate.active_external_gate_event(second_id)
            self.assertNotEqual(first_grant.pk, second_grant.pk)
            with patch("preconsultas.conversational_ai.interpret_answer", return_value=None):
                self.answer("Motivo fictício para a consulta.", "TWO-P1-A")
            ai_session_gate.set_external_ai_session_gate(
                self.session_id, actor=self.admin_user, enabled=False, reason="Revogação de teste por sessão.",
            )
            with patch("preconsultas.conversational_ai.interpret_answer",
                       side_effect=InterpretationError("provider_unavailable")) as interpret:
                self.answer("Começou ontem e permaneceu igual.", "TWO-P2-A")
                interpret.assert_not_called()
                second_answer("Motivo fictício para a consulta.", "TWO-P1-B")
                interpret.assert_called_once()
                self.assertEqual(interpret.call_args.kwargs["previous_answers"], [])
            self.assertEqual(InterviewSession.objects.get(pk=second_id).current_question, "P1")
            deferred = PilotWhatsAppIncoming.objects.filter(invite__session_id=second_id,
                                                              normalized__data__provider_message_id="TWO-P1-B").first()
            self.assertEqual((deferred.state, deferred.semantic_attempts), ("pending", 1))
            self.assertIsNotNone(ai_session_gate.active_external_gate_event(second_id))
            with patch.dict(os.environ, {"PRECONSULTA_AI_SESSION_GATE_ENABLED": "false"}):
                self.assertIsNone(ai_session_gate.active_external_gate_event(second_id))

    def test_unapproved_contact_and_refusal_do_not_grant(self):
        self.boot_invitation()
        with self.policy():
            self.answer("CONFIRMO", "UNAPPROVED-P0")
            with patch("preconsultas.conversational_ai.interpret_answer") as interpret:
                self.answer("Motivo fictício para a consulta.", "UNAPPROVED-P1")
                interpret.assert_not_called()
        self.assertFalse(PilotConversationalAISessionGateEvent.objects.exists())

    def test_refusal_never_grants_even_for_approved_contact(self):
        self.boot_invitation()
        with self.policy(self.case):
            self.answer("RECUSO", "DECLINED-P0")
        self.assertFalse(PilotConversationalAISessionGateEvent.objects.exists())
        self.assertEqual(InterviewSession.objects.get(pk=self.session_id).state, "declined")

    def test_legacy_invite_code_binding_does_not_resolve_sender_or_authorize_ai(self):
        from .models import PilotWhatsAppIdentityBinding
        from .whatsapp_identity import identities_from_key, identity_digest

        self.boot_invitation()
        raw_jid = "12345678901234@lid"
        identity, = identities_from_key({"remoteJid": raw_jid})
        PilotWhatsAppIdentityBinding.objects.create(
            instance=CONFIG.instance, clinic=self.clinic, patient=self.case.patient,
            identity_kind="lid", identity_digest=identity_digest(CONFIG.instance, identity),
            provenance="homologation_invite_code",
        )
        with self.policy(self.case), patch.dict(os.environ, {"PILOT_WA_TEST_AUTOMATION_ENABLED": "true"}):
            event = self.event("CONFIRMO", "CODE-ONLY-P0")
            event["data"]["key"]["remoteJid"] = raw_jid
            self.assertEqual(self.post(event).status_code, 202)
            self.assertFalse(self.invite.replies.exists())
            self.assertEqual(PilotWhatsAppQuarantinedEvent.objects.count(), 1)
            self.assertEqual(InterviewSession.objects.get(pk=self.session_id).state, "awaiting_acceptance")
            self.assertIsNone(ai_session_gate.active_external_gate_event(self.session_id))
        self.assertFalse(PilotConversationalAISessionGateEvent.objects.exists())

    def test_same_contact_rejects_a_second_invite_before_acceptance(self):
        self.boot_invitation()
        with self.assertRaises(whatsapp.ChannelError) as error:
            self.another_invite(RECIPIENT)
        self.assertEqual(str(error.exception), "active_interview_conflict")
        self.assertEqual(PilotWhatsAppInvite.objects.filter(instance=CONFIG.instance).count(), 1)
        with self.policy(self.case):
            self.answer("CONFIRMO", "UNAMBIGUOUS-P0")
        self.assertEqual(InterviewSession.objects.get(pk=self.session_id).current_question, "P1")
        self.assertEqual(PilotConversationalAISessionGateEvent.objects.filter(enabled=True).count(), 1)
