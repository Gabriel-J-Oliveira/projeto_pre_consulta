"""I9.1 durability regressions. All messages and clinical content are fictitious."""
import os
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import conversational_pipeline, conversation_media, whatsapp
from .conversational_ai import InterpretationError
from .models import (InterviewEvent, InterviewSession, PilotConversationMedia,
                     PilotSemanticWork, PilotWhatsAppOperationalEvent)
from .test_i8b_audio import ControlledTranscriber, opus_ogg
from .test_i8d_multimodal import SemanticFixtureProvider
from .test_pilot_whatsapp_e9 import WhatsAppE9Fixture


class I91DurablePipelineTests(WhatsAppE9Fixture, TestCase):
    def setUp(self):
        super().setUp()
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"PILOT_DOCUMENT_ROOT": str(folder)}))
        self.boot_invitation()
        self.answer("CONFIRMO", "I91-P0")
        self.fake.download_media = Mock(return_value=opus_ogg())

    def _audio(self, event_id="I91-AUDIO"):
        payload = {
            "event": "messages.upsert", "instance": self.fake.config.instance,
            "data": {
                "key": {"id": event_id, "fromMe": False,
                        "remoteJid": f"{self.invite.recipient}@s.whatsapp.net"},
                "message": {"audioMessage": {"mimetype": "audio/ogg; codecs=opus",
                                               "fileLength": len(opus_ogg()), "seconds": 7, "ptt": True}},
                "messageTimestamp": int(timezone.now().timestamp()),
            },
        }
        self.assertEqual(self.post(payload).status_code, 202)
        return PilotConversationMedia.objects.get(
            incoming__normalized__data__provider_message_id=event_id,
        )

    def test_rate_limit_and_exhausted_quota_are_distinct_without_retaining_body(self):
        from .conversational_ai import _http_failure_code, _safe_http_error_code

        quota = HTTPError("https://provider.invalid", 429, "failure", {},
                          BytesIO(b'{"error":{"code":"insufficient_quota","message":"private"}}'))
        rate = HTTPError("https://provider.invalid", 429, "failure", {},
                         BytesIO(b'{"error":{"code":"rate_limit_exceeded","message":"private"}}'))
        self.assertEqual(_http_failure_code(429, _safe_http_error_code(quota)), "provider_quota_exhausted")
        self.assertEqual(_http_failure_code(429, _safe_http_error_code(rate)), "provider_rate_limited")
        self.assertNotIn("private", repr((_safe_http_error_code(quota), _safe_http_error_code(rate))))

    def test_text_429_is_durable_and_respects_retry_after(self):
        with patch("preconsultas.whatsapp.conversational_ai.interpret_answer",
                   side_effect=InterpretationError("provider_rate_limited", retry_after=12)):
            self.answer("Relato fictício de dor.", "I91-TEXT-429")
        reply = self.invite.replies.get(normalized__data__provider_message_id="I91-TEXT-429")
        work = PilotSemanticWork.objects.get(incoming=reply)
        attempt = work.attempts.get()
        self.assertEqual((reply.state, work.state, attempt.state), ("pending", "retrying", "retrying"))
        self.assertEqual(attempt.failure_code, "provider_rate_limited")
        self.assertGreaterEqual((attempt.retry_at - timezone.now()).total_seconds(), 10)
        self.assertEqual(InterviewSession.objects.get(pk=self.session_id).current_question, "P1")

    def test_authentication_failure_is_terminal_and_not_a_patient_clarification(self):
        with patch("preconsultas.whatsapp.conversational_ai.interpret_answer",
                   side_effect=InterpretationError("provider_auth_rejected")):
            self.answer("Relato fictício suficiente.", "I91-AUTH-FAIL")
        reply = self.invite.replies.get(normalized__data__provider_message_id="I91-AUTH-FAIL")
        work = PilotSemanticWork.objects.get(incoming=reply)
        self.assertEqual((reply.state, work.state, work.failure_code),
                         ("pending", "needs_attention", "provider_auth_rejected"))
        self.assertFalse(self.invite.outbound_messages.filter(state="pending").exists())

    def test_completed_transcription_is_not_repeated_when_semantics_is_rate_limited(self):
        media = self._audio()
        with patch("preconsultas.ai_session_gate.external_provider_selected", return_value=False):
            self.assertTrue(conversation_media.drain_media(media_client=self.fake,
                                                           transcriber=ControlledTranscriber()))
            with patch("preconsultas.interview.interpret_multimodal_source",
                       side_effect=InterpretationError("provider_rate_limited", retry_after=9)):
                self.assertTrue(conversation_media.drain_media(
                    media_client=self.fake, transcriber=ControlledTranscriber(),
                ))
        media.refresh_from_db()
        work = PilotSemanticWork.objects.get(incoming=media.incoming)
        self.assertEqual(media.state, "succeeded")
        self.assertEqual(media.attempts.filter(capability="transcribe", state="applied").count(), 1)
        self.assertEqual((work.state, work.attempts.get().failure_code),
                         ("retrying", "provider_rate_limited"))

    def test_expired_semantic_lease_is_recovered_after_worker_restart(self):
        reply = self.invite.replies.create(
            identity="i91-recovery-test", event_version="v1", normalized={"data": {"content": {"text": "X"}}},
        )
        work = conversational_pipeline.ensure_work(reply.pk)
        claimed = conversational_pipeline.claim(work.pk)
        self.assertIsNotNone(claimed)
        PilotSemanticWork.objects.filter(pk=work.pk).update(lease_until=timezone.now())
        self.assertEqual(conversational_pipeline.recover_expired_leases(), 1)
        work.refresh_from_db()
        attempt = work.attempts.get()
        self.assertEqual((work.state, attempt.state, attempt.failure_code),
                         ("retrying", "retrying", "worker_interrupted"))

    def test_retry_exhaustion_creates_operational_attention_state(self):
        reply = self.invite.replies.create(
            identity="i91-retry-exhaustion", event_version="v1",
            normalized={"data": {"content": {"text": "Resposta fictícia"}}},
        )
        work = conversational_pipeline.ensure_work(reply.pk)
        PilotSemanticWork.objects.filter(pk=work.pk).update(attempt_count=conversational_pipeline.MAX_ATTEMPTS)
        self.assertIsNone(conversational_pipeline.claim(work.pk))
        work.refresh_from_db()
        self.assertEqual((work.state, work.failure_code), ("needs_attention", "retries_exhausted"))
        self.assertEqual(PilotWhatsAppOperationalEvent.objects.filter(
            consultation_id=InterviewSession.objects.get(pk=self.session_id).consultation_id,
            kind="semantic_attention",
        ).count(), 1)

    def test_authorized_medical_operator_can_recover_semantics_without_media_reingest(self):
        media = self._audio("I91-MANUAL-RECOVERY")
        with patch("preconsultas.ai_session_gate.external_provider_selected", return_value=False):
            conversation_media.drain_media(media_client=self.fake, transcriber=ControlledTranscriber())
            with patch("preconsultas.interview.interpret_multimodal_source",
                       side_effect=InterpretationError("provider_auth_rejected")):
                conversation_media.drain_media(media_client=self.fake, transcriber=ControlledTranscriber())
        work = PilotSemanticWork.objects.get(incoming=media.incoming)
        self.assertEqual(work.state, "needs_attention")
        self.client.force_login(self.doctor_user)
        response = self.client.post(reverse("preconsultas:semantic_work_recover", args=[work.pk]))
        self.assertEqual(response.status_code, 302)
        work.refresh_from_db()
        self.assertEqual(work.state, "queued")
        self.assertTrue(InterviewEvent.objects.filter(
            session_id=self.session_id, kind="semantic_recovery_requested",
        ).exists())
        self.assertEqual(media.attempts.filter(capability="transcribe").count(), 1)
        claim = conversational_pipeline.claim(work.pk)
        self.assertEqual((claim[1].number, claim[0].attempt_count), (2, 1))

    def test_e3_and_outbox_roll_back_together_on_outbox_failure(self):
        media = self._audio("I91-ATOMIC-AUDIO")
        provider = SemanticFixtureProvider()
        with patch("preconsultas.ai_session_gate.external_provider_selected", return_value=False):
            conversation_media.drain_media(media_client=self.fake, transcriber=ControlledTranscriber())
            with patch("preconsultas.whatsapp._queue_outbound", side_effect=RuntimeError("synthetic failure")):
                conversation_media.drain_media(
                    media_client=self.fake, transcriber=ControlledTranscriber(), semantic_provider=provider,
                )
        state = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual(state.current_question, "P1")
        self.assertFalse(state.events.filter(kind="multimodal_interpretation").exists())
        self.assertFalse(self.invite.outbound_messages.filter(question_id="P2", state="pending").exists())
        work = PilotSemanticWork.objects.get(incoming=media.incoming)
        self.assertEqual(work.state, "retrying")

    def test_audio_success_applies_once_and_commits_next_outbox_intent(self):
        media = self._audio("I91-ATOMIC-SUCCESS")
        provider = SemanticFixtureProvider()
        with patch("preconsultas.ai_session_gate.external_provider_selected", return_value=False):
            conversation_media.drain_media(media_client=self.fake, transcriber=ControlledTranscriber())
            self.assertTrue(conversation_media.drain_media(
                media_client=self.fake, transcriber=ControlledTranscriber(), semantic_provider=provider,
            ))
            # A duplicate poll sees the terminal semantic work and cannot create
            # another E3 response or outbox message.
            conversation_media.drain_media(
                media_client=self.fake, transcriber=ControlledTranscriber(), semantic_provider=provider,
            )
        state = InterviewSession.objects.get(pk=self.session_id)
        work = PilotSemanticWork.objects.get(incoming=media.incoming)
        self.assertEqual((state.current_question, work.state), ("P2", "applied"))
        self.assertEqual(state.events.filter(kind="multimodal_interpretation").count(), 1)
        self.assertEqual(self.invite.outbound_messages.filter(question_id="P2", kind="question").count(), 1)
        self.assertEqual(media.attempts.filter(capability="transcribe").count(), 1)
        self.assertEqual(PilotWhatsAppOperationalEvent.objects.filter(
            consultation_id=InterviewSession.objects.get(pk=self.session_id).consultation_id,
            kind="semantic_processing",
        ).count(), 1)

    def test_audio_semantic_barrier_keeps_later_text_ordered(self):
        media = self._audio("I91-ORDER-AUDIO")
        self.assertEqual(self.post(self.event("Consulta fictícia.", "I91-ORDER-TEXT")).status_code, 202)
        later = self.invite.replies.get(normalized__data__provider_message_id="I91-ORDER-TEXT")
        with patch("preconsultas.ai_session_gate.external_provider_selected", return_value=False):
            conversation_media.drain_media(media_client=self.fake, transcriber=ControlledTranscriber())
            conversation_media.drain_media(media_client=self.fake, transcriber=ControlledTranscriber())
        # The semantic worker can complete or explicitly park the earlier audio;
        # later text never overtakes an active/retryable semantic lease.
        later.refresh_from_db()
        self.assertIn(later.state, {"pending", "applied"})
        if PilotSemanticWork.objects.filter(incoming=media.incoming, state__in=("queued", "processing", "retrying", "needs_attention")).exists():
            self.assertEqual(later.state, "pending")

