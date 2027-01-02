"""E9 transport tests use fictitious content and never call the provider."""
import json
from datetime import timedelta
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from . import aurora_services, conversation_media, interview, whatsapp
from .conversational_ai import Interpretation, InterpretationError, RecapCorrection
from .models import (Clinic, Consultation, InterviewEvent, InterviewSession, Patient, PilotConversationMedia,
                     ReceptionProfile,
                     PilotWhatsAppDeliveryAttempt, PilotWhatsAppIncoming, PilotWhatsAppInvite,
                     PilotWhatsAppOperationalEvent,
                     PilotWhatsAppOutbound)
from .test_interview import DemoActors, FIXTURE_ANSWERS
from .test_pilot_whatsapp import CONFIG, RECIPIENT
from .whatsapp_evolution import EvolutionClient
from .whatsapp_identity import identities_from_key


class WhatsAppE9Fixture(DemoActors):
    def setUp(self):
        super().setUp()
        self.fake = Mock(spec=EvolutionClient)
        self.fake.config = CONFIG
        self.fake.state.return_value = "open"
        self.fake.send_invite.return_value = "INVITE-1"
        self.fake.send_text.return_value = "OUT-1"
        self.fake.resolve_whatsapp_number.side_effect = lambda recipient: identities_from_key(
            {"remoteJid": f"{recipient}@s.whatsapp.net"},
        )[0]
        self.patient_count = Patient.objects.count()
        self.consultation_count = Consultation.objects.count()
        Patient.objects.filter(pk=self.case.patient_id).update(phone=RECIPIENT)
        self.session_id, self.invite_id = whatsapp.start_from_consultation(
            self.case.pk, actor=self.reception_user, recipient=RECIPIENT,
            config=CONFIG, send_authorized=True,
        )

    @property
    def invite(self):
        return PilotWhatsAppInvite.objects.get(pk=self.invite_id)

    def event(self, text, provider_id, *, timestamp=None):
        return {
            "event": "messages.upsert", "instance": CONFIG.instance,
            "data": {
                "key": {"id": provider_id, "fromMe": False,
                        "remoteJid": f"{RECIPIENT}@s.whatsapp.net"},
                "message": {"conversation": text},
                "messageTimestamp": int((timestamp or timezone.now()).timestamp()),
            },
        }

    def post(self, payload):
        from unittest.mock import patch
        with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
            return self.client.post(
                "/pilot/whatsapp/webhook/", json.dumps(payload), content_type="application/json",
                headers={"X-Pilot-Webhook-Secret": CONFIG.webhook_secret},
            )

    def boot_invitation(self):
        whatsapp.drain(self.fake)
        self.assertEqual(self.invite.state, "accepted")
        self.assertEqual(interview.progress(self.session_id, actor=self.reception_user).state,
                         "awaiting_acceptance")

    def answer(self, text, provider_id):
        response = self.post(self.event(text, provider_id))
        self.assertEqual(response.status_code, 202)
        whatsapp.drain(self.fake)


class WhatsAppE9Tests(WhatsAppE9Fixture, TestCase):
    def test_patient_document_may_arrive_spontaneously_before_p7(self):
        self.boot_invitation()
        self.answer("CONFIRMO", "IN-P0-SPONTANEOUS-DOC")
        self.assertEqual(InterviewSession.objects.get(pk=self.session_id).current_question, "P1")
        media = self.event("", "IN-P1-SPONTANEOUS-PDF")
        media["data"]["message"] = {"documentMessage": {"mimetype": "application/pdf"}}
        response = self.post(media)
        self.assertEqual(response.status_code, 202)
        incoming = PilotWhatsAppIncoming.objects.get(
            normalized__data__provider_message_id="IN-P1-SPONTANEOUS-PDF",
        )
        self.assertEqual(incoming.state, "media_pending")
        stored = PilotConversationMedia.objects.get(incoming=incoming)
        self.assertEqual((stored.kind, stored.state), ("pdf", "download_pending"))
        self.assertEqual(InterviewSession.objects.get(pk=self.session_id).current_question, "P1")

    def test_provider_rate_limit_defers_same_authenticated_reply_then_semantic_path_applies(self):
        from django.utils import timezone

        self.boot_invitation()
        self.answer("CONFIRMO", "IN-P0-RATE")
        text = "Uma dor fictícia no joelho direito começou há cinco dias."
        with patch("preconsultas.whatsapp.conversational_ai.interpret_answer",
                   side_effect=InterpretationError("provider_rate_limited", retry_after=4)):
            self.answer(text, "IN-P1-RATE")
        reply = self.invite.replies.latest("pk")
        self.assertEqual((reply.state, reply.semantic_attempts), ("pending", 1))
        self.assertIsNotNone(reply.semantic_retry_at)
        state = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual(state.current_question, "P1")
        self.assertFalse(PilotWhatsAppOutbound.objects.filter(
            invite=self.invite, question_id="P1", state="pending",
        ).exists())

        PilotWhatsAppIncoming.objects.filter(pk=reply.pk).update(semantic_retry_at=timezone.now())
        with patch("preconsultas.whatsapp.conversational_ai.interpret_answer",
                   side_effect=InterpretationError("provider_rate_limited", retry_after=4)):
            whatsapp.drain(self.fake)
        reply.refresh_from_db()
        self.assertEqual((reply.state, reply.semantic_attempts), ("pending", 2))
        self.assertEqual(InterviewSession.objects.get(pk=self.session_id).current_question, "P1")

        fields = {"reason": text}
        interpretation = Interpretation(
            "sufficient", fields, None, "openai_compatible", "fictional-model", 1200,
            {"reason": [{"turn": "current", "quote": text}]},
        )
        PilotWhatsAppIncoming.objects.filter(pk=reply.pk).update(semantic_retry_at=timezone.now())
        with patch("preconsultas.whatsapp.conversational_ai.interpret_answer", return_value=interpretation):
            whatsapp.drain(self.fake)
        reply.refresh_from_db()
        state.refresh_from_db()
        self.assertEqual(reply.state, "applied")
        self.assertNotEqual(state.current_question, "P1")
        response = InterviewEvent.objects.get(session_id=self.session_id, kind="response", question_id="P1")
        self.assertEqual(response.data["fields"]["reason"], text)
        self.assertEqual(response.data["interpreter"]["provider"], "openai_compatible")

    def test_semantic_interpreter_resolves_natural_p2_and_queues_p3_without_loop(self):
        self.boot_invitation()
        self.answer("CONFIRMO", "IN-P0-AI")
        self.answer(FIXTURE_ANSWERS["P1"][0], "IN-P1-AI")
        state = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual(state.current_question, "P2")
        answer = "Ha 3 dias, era uma dor fraca e agora estou muita dificuldade de engolir."
        transaction_depth = len(connection.atomic_blocks)
        def interpret_outside_transaction(*_args, **_kwargs):
            self.assertEqual(len(connection.atomic_blocks), transaction_depth)
            return Interpretation(
                classification="partial",
                fields={"onset": "há 3 dias", "evolution": "dor fraca dificuldade engolir"},
                clarification=None, provider="fake", model="fake-model", latency_ms=1,
                evidence={
                    "onset": [{"turn": "current", "quote": "Ha 3 dias"}],
                    "evolution": [{"turn": "current", "quote": "era uma dor fraca e agora estou muita dificuldade de engolir"}],
                },
            )
        with patch("preconsultas.whatsapp.conversational_ai.interpret_answer",
                   side_effect=interpret_outside_transaction) as model:
            self.answer(answer, "IN-P2-NATURAL")
            model.assert_called_once()
        state.refresh_from_db()
        evaluated = InterviewEvent.objects.filter(session_id=self.session_id, kind="response_evaluated",
                                                  question_id="P2").first()
        self.assertEqual((state.current_question, state.question_state), ("P3", "awaiting_answer"),
                         msg=evaluated.data if evaluated else "No semantic evaluation event")
        response = InterviewEvent.objects.get(session_id=self.session_id, kind="response", question_id="P2")
        self.assertEqual(response.data["interpreter"]["provider"], "fake")
        self.assertTrue(PilotWhatsAppOutbound.objects.filter(invite=self.invite, question_id="P3", state="accepted").exists())

    def test_deterministic_e5_remains_available_when_external_ai_is_not_selected(self):
        self.boot_invitation()
        self.answer("CONFIRMO", "IN-P0-FAIL")
        self.answer(FIXTURE_ANSWERS["P1"][0], "IN-P1-FAIL")
        answer = "Ha 3 dias, era uma dor fraca e agora estou muita dificuldade de engolir."
        with patch("preconsultas.whatsapp.conversational_ai.interpret_answer", return_value=None):
            self.answer(answer, "IN-P2-FAIL")
        state = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual(state.current_question, "P3")
        response = InterviewEvent.objects.get(session_id=self.session_id, kind="response", question_id="P2")
        self.assertEqual(response.data["source_text"], answer)
        self.assertEqual(response.data["fields"]["onset"], "3 dias")
        self.assertIn("era uma dor fraca e agora", response.data["fields"]["evolution"].casefold())
        self.assertTrue(PilotWhatsAppOutbound.objects.filter(invite=self.invite, question_id="P3").exists())

    def test_interpretation_reuses_prior_impact_after_uncertain_prompt(self):
        from .whatsapp_evolution import TransportError

        self.boot_invitation()
        self.answer("CONFIRMO", "IN-P0-I65")
        impact = "mal consigo dormir nem ficar em pé"
        self.answer(f"Dor fictícia, {impact}.", "IN-P1-I65")
        self.fake.send_text.side_effect = TransportError("provider_unavailable")
        self.answer(FIXTURE_ANSWERS["P2"][0], "IN-P2-I65")
        state = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual((state.current_question, state.question_state), ("P3", "not_presented"))
        self.fake.send_text.side_effect = None
        with patch("preconsultas.whatsapp.conversational_ai.interpret_answer", return_value=Interpretation(
            "sufficient", {"impact": impact}, None, "fake", "fake-model", 1,
            {"impact": [{"turn": "prior_1", "quote": impact}]},
        )) as model:
            self.answer("Como já contei.", "IN-P3-I65")
        model.assert_called_once()
        state.refresh_from_db()
        self.assertEqual(state.current_question, "P4")
        event = state.events.get(kind="response", question_id="P3")
        self.assertEqual(event.data["interpreter"]["anchors"][0]["source_event_id"],
                         state.events.get(kind="response", question_id="P1").pk)
        self.assertEqual(state.events.get(kind="prompt_interaction_observed", question_id="P3")
                         .channel_outbound.state, "uncertain")

    def test_medication_use_is_sufficient_without_optional_name_or_dose(self):
        self.boot_invitation()
        self.answer("CONFIRMO", "IN-P0-MED")
        for index in range(1, 5):
            self.answer(FIXTURE_ANSWERS[f"P{index}"][0], f"IN-P{index}-MED")
        use = "Tomo remédios controlados."
        self.answer(use, "IN-P5-PARTIAL-MED")
        state = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual(state.current_question, "P6")
        self.assertEqual(state.events.get(kind="response", question_id="P5").data["fields"],
                         {"medication_use": use})
        self.answer("N tenho.", "IN-P6-MED")
        state.refresh_from_db()
        self.assertEqual(state.current_question, "P7")
        self.assertEqual(state.events.get(kind="response", question_id="P6").data["fields"],
                         {"allergies": "N tenho."})

    def test_short_negative_and_unknown_remain_distinct(self):
        self.boot_invitation()
        self.answer("CONFIRMO", "IN-P0-NEG")
        for index in range(1, 5):
            self.answer(FIXTURE_ANSWERS[f"P{index}"][0], f"IN-P{index}-NEG")
        self.answer("Não.", "IN-P5-NEG")
        self.answer("Não sei.", "IN-P6-UNKNOWN")
        state = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual(state.current_question, "P7")
        self.assertEqual(state.events.get(kind="response", question_id="P5").data["fields"],
                         {"medication_use": "Não."})
        self.assertEqual(state.answers["P6"]["outcome"], "unknown")
        self.assertEqual(state.events.get(kind="response", question_id="P6").data["fields"], {})

    def test_natural_recap_correction_reopens_only_the_evidenced_stage(self):
        self.boot_invitation()
        self.answer("CONFIRMO", "IN-P0-NATURAL-CORRECTION")
        for index in range(1, 9):
            text, _fields = FIXTURE_ANSWERS[f"P{index}"]
            if index == 7:
                text = "Não vou enviar documentos."
            self.answer(text, f"IN-P{index}-NATURAL-CORRECTION")
        state = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual((state.state, state.current_question), ("awaiting_confirmation", "P9"), msg={
            "documents": state.documents,
            "media": list(PilotConversationMedia.objects.filter(incoming__invite=self.invite).values_list(
                "state", "failure_code", "semantic_work_items__state")),
            "answers": list(state.answers),
        })
        corrected_text = "Na verdade, começou há três dias, não há cinco."
        with patch("preconsultas.whatsapp.conversational_ai.interpret_recap_correction", return_value=RecapCorrection(
            "correction", "P2", {"onset": "há três dias"},
            {"onset": [{"turn": "current", "quote": "começou há três dias"}]}, "fake", "fake-model", 1,
        )) as model:
            self.answer(corrected_text, "IN-P9-NATURAL-CORRECTION")
        self.assertEqual(model.call_count, 1)
        state.refresh_from_db()
        self.assertEqual((state.state, state.current_question), ("awaiting_confirmation", "P9"), msg={
            "inbox": list(self.invite.replies.values_list("state", "normalized")),
            "events": list(state.events.values_list("kind", "question_id", "data")),
        })
        self.assertEqual(state.events.filter(kind="correction_requested", question_id="P2").count(), 1)
        corrected = state.events.filter(kind="response", question_id="P2").latest("pk")
        self.assertEqual(corrected.data["fields"], {"onset": "há três dias", "evolution": "permaneceu igual"})

    def test_reuses_existing_consultation_and_processes_fictional_p0_to_p9(self):
        self.assertEqual(Patient.objects.count(), self.patient_count)
        self.assertEqual(Consultation.objects.count(), self.consultation_count)
        self.boot_invitation()
        self.answer("CONFIRMO", "IN-P0")
        self.assertEqual(interview.progress(self.session_id, actor=self.reception_user).question_id, "P1")
        for index in range(1, 9):
            question = f"P{index}"
            text, _fields = FIXTURE_ANSWERS[question]
            if index == 7:
                media = self.event("", "IN-P7-MEDIA")
                media["data"]["message"] = {"documentMessage": {"mimetype": "application/pdf"}}
                self.assertEqual(self.post(media).json(), {"status": "recorded"})
                received_media = PilotWhatsAppIncoming.objects.get(
                    normalized__data__provider_message_id="IN-P7-MEDIA")
                self.assertEqual(received_media.state, "media_pending")
                media_record = PilotConversationMedia.objects.get(incoming=received_media)
                self.assertEqual(media_record.kind, "pdf")
                self.fake.download_media.return_value = b"invalid synthetic PDF"
                self.assertTrue(conversation_media.drain_media(media_client=self.fake))
                received_media.refresh_from_db()
                self.assertEqual(received_media.state, "media_failed")
            self.answer(text, f"IN-{question}")
        state = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual((state.state, state.current_question), ("awaiting_confirmation", "P9"))
        recap_version = state.recap_version
        recap_prompt = PilotWhatsAppOutbound.objects.filter(
            invite=self.invite, question_id="P9", state="accepted",
        ).latest("pk")
        self.assertIn("responda CONFIRMO.", recap_prompt.text)
        self.assertNotIn(recap_version, recap_prompt.text)

        # A confirmation timestamped before this recap was presented is stale,
        # even if the worker processes it after the current P9 prompt exists.
        stale = self.post(self.event("CONFIRMO", "IN-P9-STALE"))
        self.assertEqual(stale.status_code, 202)
        stale_reply = PilotWhatsAppIncoming.objects.get(
            normalized__data__provider_message_id="IN-P9-STALE",
        )
        # Simulate a provider-delayed event whose original timestamp predates
        # the currently presented recap while remaining valid at webhook time.
        stale_reply.occurred_at = recap_prompt.started_at - timedelta(seconds=2)
        stale_reply.save(update_fields=["occurred_at"])
        whatsapp.drain(self.fake)
        stale_reply.refresh_from_db()
        state.refresh_from_db()
        self.assertEqual(stale_reply.state, "stale")
        self.assertEqual((state.state, state.current_question), ("awaiting_confirmation", "P9"))

        self.answer("CONFIRMO", "IN-P9")
        state.refresh_from_db()
        self.assertEqual(state.state, "completed")
        confirmed = InterviewEvent.objects.get(session_id=self.session_id, kind="confirmed", question_id="P9")
        self.assertEqual(confirmed.data["recap_version"], recap_version)
        self.assertEqual(Patient.objects.count(), self.patient_count)
        self.assertEqual(Consultation.objects.count(), self.consultation_count)
        self.assertEqual(PilotWhatsAppIncoming.objects.filter(state="applied").count(), 10)
        channel_events = InterviewEvent.objects.filter(session_id=self.session_id, origin="whatsapp_evolution")
        incoming_events = channel_events.filter(channel_incoming__isnull=False)
        self.assertEqual(incoming_events.count(), 10)
        self.assertTrue(all(event.actor_id is None for event in incoming_events))
        self.assertTrue(channel_events.filter(kind="present", channel_outbound__isnull=False).exists())
        self.assertTrue(PilotWhatsAppOperationalEvent.objects.filter(
            consultation=self.case, kind="interview_completed").exists())

    def test_simple_p9_confirmation_uses_current_recap_after_uncertain_prompt_interaction(self):
        from .whatsapp_evolution import TransportError
        self.boot_invitation()
        self.answer("CONFIRMO", "IN-P0-P9-UNCERTAIN")
        for index in range(1, 8):
            self.answer(FIXTURE_ANSWERS[f"P{index}"][0], f"IN-P{index}-P9-UNCERTAIN")

        def send_text(_recipient, text):
            if text.startswith("Confira se este registro representa"):
                raise TransportError("provider_unavailable", category="provider_unavailable", stage="send")
            return "OUT-P9-UNCERTAIN"

        self.fake.send_text.side_effect = send_text
        self.answer(FIXTURE_ANSWERS["P8"][0], "IN-P8-P9-UNCERTAIN")
        state = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual((state.state, state.current_question, state.question_state),
                         ("awaiting_confirmation", "P9", "not_presented"))
        recap_prompt = PilotWhatsAppOutbound.objects.get(invite=self.invite, question_id="P9")
        self.assertEqual(recap_prompt.state, "uncertain")

        # Provider timestamps have only second precision. An inbound that
        # shares the send-attempt second but was received by our server before
        # the attempt must not prove that this recap was shown.
        stale = self.post(self.event("CONFIRMO", "IN-P9-SAME-SECOND-STALE"))
        self.assertEqual(stale.status_code, 202)
        stale_reply = PilotWhatsAppIncoming.objects.get(
            normalized__data__provider_message_id="IN-P9-SAME-SECOND-STALE",
        )
        stale_reply.occurred_at = recap_prompt.started_at.replace(microsecond=0)
        stale_reply.save(update_fields=["occurred_at"])
        PilotWhatsAppIncoming.objects.filter(pk=stale_reply.pk).update(
            recorded_at=recap_prompt.started_at - timedelta(microseconds=1),
        )
        whatsapp.drain(self.fake)
        stale_reply.refresh_from_db()
        self.assertEqual(stale_reply.state, "stale")

        self.answer("CONFIRMO", "IN-P9-UNCERTAIN")
        inbound = PilotWhatsAppIncoming.objects.get(
            normalized__data__provider_message_id="IN-P9-UNCERTAIN",
        )
        p9_events = list(InterviewEvent.objects.filter(
            session_id=self.session_id, question_id="P9",
        ).values_list("kind", flat=True))
        state.refresh_from_db()
        recap_prompt.refresh_from_db()
        self.assertEqual(state.state, "completed", msg=f"inbox={inbound.state}; events={p9_events}; prompt={recap_prompt.state}")
        self.assertEqual(recap_prompt.state, "uncertain")
        observed = InterviewEvent.objects.get(
            session_id=self.session_id, kind="prompt_interaction_observed", question_id="P9",
        )
        self.assertEqual(observed.data["provider_receipt"], "uncertain")
        self.assertEqual(observed.data["recap_version"], state.closure["confirmed_recap_version"])

    def test_duplicate_inbound_is_idempotent_and_operational_api_is_sanitized(self):
        self.boot_invitation()
        payload = self.event("CONFIRMO", "IN-1")
        self.assertEqual(self.post(payload).json(), {"status": "recorded"})
        self.assertEqual(self.post(payload).json(), {"status": "duplicate"})
        whatsapp.drain(self.fake)
        self.assertEqual(InterviewEvent.objects.filter(session_id=self.session_id, kind="accepted").count(), 1)
        self.client.force_login(self.reception_user)
        response = self.client.get(reverse("recepcao:whatsapp_status", args=[self.case.pk]))
        self.assertEqual(response.status_code, 200)
        encoded = response.content.decode()
        self.assertNotIn("source_text", encoded)
        self.assertNotIn("answers", encoded)
        self.assertNotIn("recipient", encoded)
        timeline = aurora_services.operational_timeline(
            self.case, clinics=self.reception_user.reception_profile.clinics.all(),
        )
        labels = {item["label"] for item in timeline}
        self.assertTrue({"Resposta recebida", "Resposta processada", "Próxima pergunta preparada",
                         "Mensagem aceita pelo provedor"} <= labels)
        self.client.force_login(self.admin_user)
        self.assertEqual(self.client.get(reverse("recepcao:whatsapp_status", args=[self.case.pk])).status_code, 404)

    def test_reception_start_requires_explicit_send_confirmation_and_creates_no_duplicate(self):
        self.assertEqual(Consultation.objects.count(), self.consultation_count)
        self.assertEqual(Patient.objects.count(), self.patient_count)
        self.assertEqual(whatsapp.start_from_consultation(
            self.case.pk, actor=self.reception_user, recipient=RECIPIENT, config=CONFIG,
            send_authorized=True,
        ), (self.session_id, self.invite_id))
        self.assertEqual(PilotWhatsAppInvite.objects.count(), 1)
        self.assertEqual(PilotWhatsAppOutbound.objects.count(), 0)

    def test_authenticated_reply_reconciles_uncertain_prompt_interaction_without_claiming_delivery(self):
        from .whatsapp_evolution import TransportError
        self.boot_invitation()
        self.fake.send_text.side_effect = [
            TransportError("provider_unavailable", category="provider_unavailable", stage="send"),
            "OUT-P2",
        ]
        self.answer("CONFIRMO", "IN-P0-UNCERTAIN-PROMPT")
        state = InterviewSession.objects.get(pk=self.session_id)
        prompt = PilotWhatsAppOutbound.objects.get(invite=self.invite, question_id="P1")
        self.assertEqual((prompt.state, prompt.failure_code), ("uncertain", "provider_unavailable"))
        self.assertEqual((state.current_question, state.question_state), ("P1", "not_presented"))
        prompt.started_at = timezone.now() - timedelta(minutes=1)
        prompt.save(update_fields=["started_at"])

        reply_text, _fields = FIXTURE_ANSWERS["P1"]
        self.answer(reply_text, "IN-P1-AFTER-UNCERTAIN")

        state.refresh_from_db()
        prompt.refresh_from_db()
        inbound = PilotWhatsAppIncoming.objects.get(normalized__data__provider_message_id="IN-P1-AFTER-UNCERTAIN")
        self.assertEqual(inbound.state, "applied")
        self.assertEqual((state.current_question, state.question_state), ("P2", "awaiting_answer"))
        self.assertEqual(prompt.state, "uncertain")
        self.assertFalse(PilotWhatsAppDeliveryAttempt.objects.filter(
            outbound=prompt, state="accepted",
        ).exists())
        evidence = InterviewEvent.objects.get(
            session_id=self.session_id, kind="prompt_interaction_observed",
        )
        self.assertEqual(evidence.channel_outbound_id, prompt.pk)
        self.assertEqual(evidence.channel_incoming_id, inbound.pk)
        self.assertEqual(evidence.data["provider_receipt"], "uncertain")
        self.assertTrue(PilotWhatsAppOperationalEvent.objects.filter(
            consultation=self.case, kind="outbound_response_observed",
        ).exists())
        attention = PilotWhatsAppOperationalEvent.objects.get(
            consultation=self.case, kind="delivery_attention", outbound=prompt,
        )
        observed = PilotWhatsAppOperationalEvent.objects.get(
            consultation=self.case, kind="outbound_response_observed", outbound=prompt,
        )
        self.assertEqual(attention.outbound_id, observed.outbound_id)
        timeline = aurora_services.operational_timeline(
            self.case, clinics=self.reception_user.reception_profile.clinics.all(),
        )
        self.assertNotIn("Envio requer atenção", {item["label"] for item in timeline})
        self.assertEqual(prompt.state, "uncertain")
        self.assertTrue(PilotWhatsAppOutbound.objects.filter(
            invite=self.invite, question_id="P2", state="accepted",
        ).exists())

    def test_later_authenticated_p0_reply_relabels_uncertain_invite_without_faking_receipt(self):
        attention = PilotWhatsAppOperationalEvent.objects.create(
            consultation=self.case, kind="delivery_attention", occurred_at=timezone.now() - timedelta(minutes=2),
        )
        PilotWhatsAppOperationalEvent.objects.create(
            consultation=self.case, kind="inbound_processed", occurred_at=timezone.now(),
        )
        timeline = aurora_services.operational_timeline(
            self.case, clinics=self.reception_user.reception_profile.clinics.all(),
        )
        labels = {item["label"] for item in timeline}
        self.assertIn("Envio incerto; resposta posterior recebida", labels)
        self.assertNotIn("Envio requer atenção", labels)
        attention.refresh_from_db()
        self.assertEqual(attention.kind, "delivery_attention")

    def test_uncertain_invite_requires_one_explicit_audited_recovery(self):
        from .whatsapp_evolution import TransportError
        self.fake.send_invite.side_effect = [
            TransportError("provider_http_error", 400, category="provider_http_error", stage="send"),
            "OUT-RECOVERY",
        ]
        whatsapp.drain(self.fake)
        invite = self.invite
        self.assertEqual(invite.state, "uncertain")
        first = PilotWhatsAppDeliveryAttempt.objects.get(invite=invite)
        self.assertEqual((first.attempt_number, first.status_code, first.stage, first.state),
                         (1, 400, "send", "uncertain"))
        whatsapp.drain(self.fake)
        self.assertEqual(self.fake.send_invite.call_count, 1)

        original_counts = (Consultation.objects.count(), Patient.objects.count(), InterviewSession.objects.count())
        self.client.force_login(self.reception_user)
        url = reverse("recepcao:whatsapp_recover", args=[self.case.pk])
        with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
            refused = self.client.post(url, json.dumps({"confirm_send": False}), content_type="application/json")
            self.assertEqual(refused.status_code, 400)
            queued = self.client.post(url, json.dumps({"confirm_send": True}), content_type="application/json")
        self.assertEqual(queued.status_code, 202, queued.content)
        invite.refresh_from_db()
        self.assertEqual((invite.pk, invite.session_id), (self.invite_id, self.session_id))
        self.assertEqual(invite.recipient, RECIPIENT)
        self.assertTrue(invite.recovery_used)
        self.assertEqual(invite.recovery_authorized_by_id, self.reception_user.pk)
        self.assertEqual((Consultation.objects.count(), Patient.objects.count(), InterviewSession.objects.count()),
                         original_counts)

        whatsapp.drain(self.fake)
        invite.refresh_from_db()
        attempts = list(PilotWhatsAppDeliveryAttempt.objects.filter(invite=invite).order_by("attempt_number"))
        self.assertEqual(invite.state, "accepted")
        self.assertEqual([item.state for item in attempts], ["uncertain", "accepted"])
        self.assertEqual(attempts[0].status_code, 400)
        self.assertTrue(attempts[1].is_recovery)
        self.assertEqual(attempts[1].authorized_by_id, self.reception_user.pk)
        with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
            repeated = self.client.post(url, json.dumps({"confirm_send": True}), content_type="application/json")
        self.assertEqual(repeated.status_code, 409)
        self.assertEqual(PilotWhatsAppDeliveryAttempt.objects.filter(invite=invite).count(), 2)

    def test_late_acceptance_for_uncertain_invite_is_applied_without_recovery_send(self):
        from .whatsapp_evolution import TransportError
        self.fake.send_invite.side_effect = TransportError(
            "provider_http_error", 400, category="provider_http_error", stage="send",
        )
        whatsapp.drain(self.fake)
        self.assertEqual(self.invite.state, "uncertain")
        self.assertEqual(self.post(self.event("CONFIRMO", "IN-LATE-UNCERTAIN")).status_code, 202)
        whatsapp.drain(self.fake)
        self.invite.refresh_from_db()
        self.assertEqual(self.invite.state, "accepted")
        self.assertEqual(interview.progress(self.session_id, actor=self.reception_user).question_id, "P1")
        self.assertFalse(self.invite.recovery_used)
        self.fake.send_invite.assert_called_once()

    def test_late_acceptance_waiting_before_recovery_dispatch_suppresses_new_send(self):
        from .whatsapp_evolution import TransportError
        self.fake.send_invite.side_effect = TransportError(
            "provider_http_error", 400, category="provider_http_error", stage="send",
        )
        whatsapp.drain(self.fake)
        self.client.force_login(self.reception_user)
        with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
            response = self.client.post(reverse("recepcao:whatsapp_recover", args=[self.case.pk]),
                                        json.dumps({"confirm_send": True}), content_type="application/json")
        self.assertEqual(response.status_code, 202)
        self.assertEqual(self.post(self.event("CONFIRMO", "IN-LATE-RECOVERY")).status_code, 202)
        whatsapp.drain(self.fake)
        self.invite.refresh_from_db()
        self.assertEqual(self.invite.state, "accepted")
        self.assertEqual(interview.progress(self.session_id, actor=self.reception_user).question_id, "P1")
        self.fake.send_invite.assert_called_once()

    def test_start_rejects_number_that_does_not_match_existing_patient_contact(self):
        from .whatsapp import ChannelError
        with self.assertRaises(ChannelError):
            whatsapp.start_from_consultation(
                self.case.pk, actor=self.reception_user, recipient="15550100002",
                config=CONFIG, send_authorized=True,
            )
        self.assertEqual(PilotWhatsAppInvite.objects.count(), 1)
        self.assertEqual(Consultation.objects.count(), self.consultation_count)

    def test_cancelled_appointment_cannot_start_invite_or_change_existing_interview(self):
        from .whatsapp import ChannelError
        session = InterviewSession.objects.get(pk=self.session_id)
        session.state = "in_progress"
        session.save(update_fields=["state"])
        self.case.appointment_status = Consultation.APPOINTMENT_CANCELLED
        self.case.save(update_fields=["appointment_status"])
        event_count = PilotWhatsAppOperationalEvent.objects.filter(consultation=self.case).count()

        with self.assertRaisesRegex(ChannelError, "appointment_cancelled"):
            whatsapp.start_from_consultation(
                self.case.pk, actor=self.reception_user, recipient=RECIPIENT,
                config=CONFIG, send_authorized=True,
            )

        session.refresh_from_db()
        self.assertEqual(session.state, "in_progress")
        self.assertEqual(PilotWhatsAppInvite.objects.count(), 1)
        self.assertEqual(PilotWhatsAppOperationalEvent.objects.filter(consultation=self.case).count(), event_count)

    def test_operational_start_requires_csrf(self):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.reception_user)
        from unittest.mock import patch
        with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
            response = csrf_client.post(
                reverse("recepcao:whatsapp_start", args=[self.case.pk]),
                data=json.dumps({"recipient": RECIPIENT, "confirm_send": True}),
                content_type="application/json",
            )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(PilotWhatsAppInvite.objects.count(), 1)

    def test_reception_from_another_clinic_cannot_read_or_start_this_session(self):
        other = get_user_model().objects.create_user(username="e9-outra-clinica")
        other_clinic = Clinic.objects.create(name="Clínica fictícia fora do escopo E9")
        ReceptionProfile.objects.create(user=other).clinics.add(other_clinic)
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse("recepcao:whatsapp_status", args=[self.case.pk])).status_code, 404)
        with self.assertRaises(PermissionDenied):
            whatsapp.start_from_consultation(
                self.case.pk, actor=other, recipient=RECIPIENT, config=CONFIG, send_authorized=True,
            )



    def test_generic_p0_text_is_not_accepted_without_invitation_code(self):
        self.boot_invitation()
        # A non-consent message from an unresolved synthetic sender is retained
        # privately for identity resolution, never applied to the session.
        self.assertEqual(self.post(self.event("sim, aceito", "IN-UNTAGGED")).json(), {"status": "quarantined"})
        self.assertEqual(PilotWhatsAppIncoming.objects.count(), 0)

    def test_insufficient_answer_uses_e5_clarification_without_advancing_early(self):
        self.boot_invitation()
        self.answer("CONFIRMO", "IN-P0")
        self.answer(FIXTURE_ANSWERS["P1"][0], "IN-P1")
        state = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual(state.current_question, "P2")
        self.answer("Começou ontem.", "IN-P2-PARTIAL")
        state.refresh_from_db()
        self.assertEqual(state.current_question, "P2")
        self.assertEqual(state.question_state, "awaiting_clarification")
        self.assertEqual(state.clarification_counts["P2"], 1)
        self.assertTrue(PilotWhatsAppOutbound.objects.filter(invite=self.invite, kind="clarification",
                                                             state="accepted").exists())
        self.answer("Evoluiu e piorou.", "IN-P2-CLARIFY")
        state.refresh_from_db()
        self.assertEqual(state.current_question, "P3")
        self.assertEqual(state.answers["P2"]["outcome"], "answered")

    def test_reply_before_outbound_receipt_is_retained_then_applied_after_presentation(self):
        self.boot_invitation()
        self.assertEqual(self.post(self.event("CONFIRMO", "IN-P0")).status_code, 202)
        p0 = PilotWhatsAppIncoming.objects.get(normalized__data__provider_message_id="IN-P0")
        whatsapp.apply_reply(p0.pk)
        self.assertTrue(PilotWhatsAppOutbound.objects.filter(invite=self.invite, state="pending").exists())

        results = []

        def provider_race(_recipient, _text):
            payload = self.event(FIXTURE_ANSWERS["P1"][0], "IN-P1-RACE",
                                 timestamp=timezone.now() + timedelta(seconds=2))
            results.append(whatsapp.receive_webhook(json.dumps(payload).encode(), CONFIG))
            return "OUT-RACE"

        self.fake.send_text.side_effect = provider_race
        whatsapp.drain(self.fake)
        self.assertEqual(results, ["recorded"])
        early = PilotWhatsAppIncoming.objects.get(normalized__data__provider_message_id="IN-P1-RACE")
        self.assertEqual(early.state, "pending")
        whatsapp.drain(self.fake)
        early.refresh_from_db()
        self.assertEqual(early.state, "applied")
        self.assertEqual(InterviewSession.objects.get(pk=self.session_id).current_question, "P2")

    def test_out_of_order_arrival_is_ignored_after_newer_answer_is_applied(self):
        from datetime import timedelta
        self.boot_invitation()
        self.answer("CONFIRMO", "IN-P0")
        base = timezone.now()
        older = self.post(self.event(FIXTURE_ANSWERS["P1"][0], "IN-OLD", timestamp=base))
        newer = self.post(self.event(FIXTURE_ANSWERS["P1"][0], "IN-NEW", timestamp=base + timedelta(seconds=30)))
        self.assertEqual((older.status_code, newer.status_code), (202, 202))
        old_row = PilotWhatsAppIncoming.objects.get(normalized__data__provider_message_id="IN-OLD")
        new_row = PilotWhatsAppIncoming.objects.get(normalized__data__provider_message_id="IN-NEW")
        whatsapp.apply_reply(new_row.pk)
        new_row.refresh_from_db()
        self.assertEqual(new_row.state, "pending")
        whatsapp.apply_reply(old_row.pk)
        old_row.refresh_from_db()
        self.assertEqual(old_row.state, "applied")
        self.assertEqual(InterviewEvent.objects.filter(session_id=self.session_id, question_id="P1",
                                                       kind="response").count(), 1)
        self.assertEqual(InterviewSession.objects.get(pk=self.session_id).current_question, "P2")

    def test_late_message_is_retained_as_inbox_only_after_completion(self):
        self.boot_invitation()
        self.answer("CONFIRMO", "IN-P0")
        for index in range(1, 9):
            self.answer(FIXTURE_ANSWERS[f"P{index}"][0], f"IN-{index}")
        state = InterviewSession.objects.get(pk=self.session_id)
        self.answer("CONFIRMO", "IN-P9")
        before = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual(before.state, "completed")
        self.assertEqual(self.post(self.event("Outra resposta tardia", "IN-LATE")).status_code, 202)
        late = PilotWhatsAppIncoming.objects.get(normalized__data__provider_message_id="IN-LATE")
        whatsapp.apply_reply(late.pk)
        late.refresh_from_db()
        after = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual(late.state, "recorded")
        self.assertEqual((after.state, after.revision, after.answers),
                         (before.state, before.revision, before.answers))

    def test_reception_operational_start_endpoint_requires_confirmation_and_scope(self):
        self.client.force_login(self.reception_user)
        url = reverse("recepcao:whatsapp_start", args=[self.case.pk])
        import unittest.mock
        with unittest.mock.patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
            response = self.client.post(url, data=json.dumps({"recipient": RECIPIENT}),
                                        content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(PilotWhatsAppInvite.objects.count(), 1)
        self.client.force_login(self.admin_user)
        with unittest.mock.patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
            response = self.client.post(url, data=json.dumps({"recipient": RECIPIENT, "confirm_send": True}),
                                        content_type="application/json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(PilotWhatsAppInvite.objects.count(), 1)
