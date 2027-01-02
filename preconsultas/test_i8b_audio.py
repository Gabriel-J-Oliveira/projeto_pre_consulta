"""I8B inbound WhatsApp audio tests. All payloads and transcripts are synthetic."""
import base64
from datetime import timedelta
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from django.test import SimpleTestCase, TestCase, TransactionTestCase
from django.utils import timezone

from . import conversation_media, whatsapp
from .audio_transcription import MultipartTranscriber, configured_transcriber
from .conversation_media import MediaProcessingError
from .models import Consultation, InterviewSession, Patient, PilotConversationMedia, PilotWhatsAppIncoming
from .test_pilot_whatsapp_e9 import WhatsAppE9Fixture
from .conversational_ai import Interpretation
from .whatsapp_evolution import EvolutionClient, EvolutionConfig, TransportError


def opus_ogg():
    # Minimal deterministic container signature used only to exercise sniffing.
    return b"OggS" + b"\x00" * 20 + b"OpusHead" + b"\x00" * 64


class EvolutionMediaWorkerConfigTests(TestCase):
    def test_media_config_needs_api_access_but_not_webhook_secret(self):
        with patch.dict(os.environ, {
            "PILOT_WA_ENABLED": "1",
            "PILOT_WA_INSTANCE": "preconsulta-piloto-e4",
            "PILOT_WA_API_KEY": "a" * 64,
        }, clear=True):
            config = EvolutionConfig.load_for_media()
        self.assertEqual(config.instance, "preconsulta-piloto-e4")
        self.assertEqual(config.api_key, "a" * 64)
        self.assertEqual(config.webhook_secret, "")

    def test_media_worker_uses_the_scoped_evolution_config(self):
        config = EvolutionConfig("preconsulta-piloto-e4", "a" * 64, "")
        with patch.dict(os.environ, {"CELERY_BROKER_URL": "memory://"}, clear=False):
            from infra.e2 import worker

            with (patch("preconsultas.conversation_media.reconcile_semantic_work"),
                  patch("preconsultas.models.PilotConversationMedia.objects.filter") as media_filter,
                  patch("preconsultas.models.PilotSemanticWork.objects.filter") as work_filter,
                  patch("infra.e2.worker.app.send_task") as send_task):
                media_filter.return_value.exists.return_value = True
                work_filter.return_value.filter.return_value.exists.return_value = False
                worker.drain_conversation_media()
        self.assertEqual(send_task.call_count, 4)
        self.assertTrue(all(call.kwargs.get("queue") == "pilot_documents" for call in send_task.call_args_list))

        with (patch("preconsultas.whatsapp_evolution.EvolutionConfig.load_for_media", return_value=config),
              patch("preconsultas.whatsapp_evolution.EvolutionClient") as client_type,
              patch("preconsultas.audio_transcription.configured_transcriber", return_value=None),
              patch("preconsultas.conversation_media.drain_media") as drain):
            worker.drain_conversation_media_once()
        drain.assert_called_once_with(media_client=client_type.return_value, transcriber=None)

    def test_e4_compose_gives_document_worker_scoped_channel_and_transcription_config(self):
        compose = Path(__file__).resolve().parents[1] / "compose.e4.yaml"
        source = compose.read_text(encoding="utf-8")
        media_anchor = source.split("x-wa-media:", 1)[1].split("services:", 1)[0]
        service = source.split("  document-worker:", 1)[1].split("  evolution:", 1)[0]
        self.assertIn("networks: [app, channel]", service)
        self.assertIn("PILOT_WA_API_KEY:", media_anchor)
        self.assertIn("PRECONSULTA_TRANSCRIPTION_API_KEY:", service)
        self.assertNotIn("PILOT_WA_WEBHOOK_SECRET:", media_anchor)
        self.assertNotIn("PILOT_WA_WEBHOOK_SECRET:", service)
        for variable in ("PRECONSULTA_AI_SESSION_GATE_ENABLED", "PRECONSULTA_AI_API_KEY"):
            self.assertIn(variable, service)
        self.assertIn('PRECONSULTA_CONVERSATIONAL_AI_ENABLED: "true"', service)
        self.assertIn("PRECONSULTA_CONVERSATIONAL_AI_PROVIDER: openai_compatible", service)
        self.assertIn('PRECONSULTA_AI_ALLOW_EXTERNAL_DATA: "true"', service)
        self.assertIn('PRECONSULTA_AI_SESSION_GATE_ENABLED: "true"', service)
        self.assertIn("PRECONSULTA_DEPLOYMENT_ENV: homologation", service)
        self.assertIn("PRECONSULTA_AI_BASE_URL: https://api.groq.com/openai/v1", service)
        self.assertIn("PRECONSULTA_AI_MODEL: qwen/qwen3.8-27b", service)
        self.assertNotIn("PRECONSULTA_DEPLOYMENT_ENV: ${", service)
        self.assertNotIn("PRECONSULTA_AI_MODEL: ${", service)
        # Contact/policy values remain sourced from the permission-restricted
        # compose-i66-private overlay, never from this versioned file.
        self.assertNotIn("PRECONSULTA_AI_DEMO_POLICY_OPERATOR:", service)
        self.assertNotIn("PRECONSULTA_AI_DEMO_APPROVED_CONTACTS:", service)
        release_override = Path(__file__).resolve().parents[1] / "infra/e2/compose-i8e-media-worker.yaml"
        override_source = release_override.read_text(encoding="utf-8")
        for name in ("web", "worker", "document-worker"):
            self.assertIn(f"  {name}:\n", override_source)
        self.assertNotIn("  evolution:\n", override_source)


class I8BAudioTests(WhatsAppE9Fixture, TestCase):
    def setUp(self):
        super().setUp()
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"PILOT_DOCUMENT_ROOT": str(self.folder)}))
        self.boot_invitation()
        self.answer("CONFIRMO", "IN-I8B-CONSENT")
        self.fake.download_media = Mock(return_value=opus_ogg())

    def audio_event(self, provider_id, timestamp=None, *, data=None):
        content = opus_ogg() if data is None else data
        return {
            "event": "messages.upsert", "instance": self.fake.config.instance,
            "data": {
                "key": {"id": provider_id, "fromMe": False,
                        "remoteJid": f"{self.invite.recipient}@s.whatsapp.net"},
                "message": {"audioMessage": {"mimetype": "audio/ogg; codecs=opus",
                                               "fileLength": len(content), "seconds": 4, "ptt": True}},
                "messageTimestamp": int((timestamp or timezone.now()).timestamp()),
            },
        }

    def receive_audio(self, provider_id, **kwargs):
        return self.post(self.audio_event(provider_id, **kwargs))

    def test_authenticated_webhook_downloads_private_ogg_and_records_transcription_once(self):
        when = timezone.now()
        response = self.receive_audio("I8B-AUDIO-001", timestamp=when)
        self.assertEqual(response.status_code, 202)
        incoming = PilotWhatsAppIncoming.objects.get(normalized__data__provider_message_id="I8B-AUDIO-001")
        media = PilotConversationMedia.objects.get(incoming=incoming)
        self.assertEqual((incoming.state, media.state, media.kind), ("media_pending", "download_pending", "audio"))
        duplicate = self.receive_audio("I8B-AUDIO-001", timestamp=when)
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(PilotConversationMedia.objects.filter(incoming=incoming).count(), 1)

        self.assertTrue(conversation_media.drain_media(media_client=self.fake, transcriber=ControlledTranscriber()))
        media.refresh_from_db()
        self.assertEqual(media.state, "queued")
        self.assertEqual(media.mime_type, "audio/ogg")
        self.assertEqual(media.size_bytes, len(opus_ogg()))
        self.assertTrue(conversation_media.drain_media(media_client=self.fake, transcriber=ControlledTranscriber()))
        media.refresh_from_db()
        incoming.refresh_from_db()
        self.assertEqual((media.state, incoming.state), ("succeeded", "media_processed"))
        transcript = media.attempts.get(capability="transcribe").result["result"]
        self.assertEqual(transcript["contract_version"], "transcription.v1")
        self.assertEqual(transcript["transcript"], "Relato fictício enviado por áudio.")
        self.assertEqual(media.attempts.count(), 2)  # download + transcription, one of each
        self.assertEqual(self.fake.download_media.call_count, 1)

    def test_text_before_audio_and_text_after_audio_keep_inbound_order(self):
        when = timezone.now()
        self.assertEqual(self.receive_audio("I8B-ORDER-AUDIO", timestamp=when).status_code, 202)
        self.assertEqual(self.post(self.event("Dor fictícia no joelho.", "I8B-ORDER-TEXT",
                                              timestamp=when + timedelta(seconds=1))).status_code, 202)
        later = PilotWhatsAppIncoming.objects.get(normalized__data__provider_message_id="I8B-ORDER-TEXT")
        whatsapp.drain(self.fake)
        later.refresh_from_db()
        self.assertEqual(later.state, "pending")  # audio is an earlier unresolved barrier

        media = PilotConversationMedia.objects.get(incoming__normalized__data__provider_message_id="I8B-ORDER-AUDIO")
        self.assertTrue(conversation_media.drain_media(media_client=self.fake, transcriber=ControlledTranscriber()))
        self.assertTrue(conversation_media.drain_media(media_client=self.fake, transcriber=ControlledTranscriber()))
        interpretation = Interpretation(
            "sufficient", {"reason": "Dor fictícia no joelho."}, None,
            "controlled", "fixture-v1", 20,
            {"reason": [{"turn": "current", "quote": "Dor fictícia no joelho."}]},
        )
        with patch("preconsultas.whatsapp.conversational_ai.interpret_answer", return_value=interpretation):
            whatsapp.drain(self.fake)
        later.refresh_from_db()
        self.assertEqual(later.state, "applied")
        state = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual(state.current_question, "P2", (later.state, later.semantic_attempts,
                         later.semantic_retry_at, state.question_state,
                         list(state.events.order_by("pk").values_list("question_id", "kind", "data"))))

    def test_audio_waits_for_earlier_text_and_multiple_audio_messages_are_ordered(self):
        when = timezone.now()
        earlier_text = self.post(self.event("Dor fictícia no joelho.", "I8B-EARLIER-TEXT", timestamp=when))
        self.assertEqual(earlier_text.status_code, 202)
        self.assertEqual(self.receive_audio("I8B-LATER-AUDIO", timestamp=when + timedelta(seconds=1)).status_code, 202)
        later_media = PilotConversationMedia.objects.get(
            incoming__normalized__data__provider_message_id="I8B-LATER-AUDIO",
        )
        self.assertFalse(conversation_media.drain_media(media_client=self.fake,
                                                        transcriber=ControlledTranscriber()))
        self.assertEqual(later_media.state, "download_pending")

        interpretation = Interpretation(
            "sufficient", {"reason": "Dor fictícia no joelho."}, None, "controlled", "fixture-v1", 20,
            {"reason": [{"turn": "current", "quote": "Dor fictícia no joelho."}]},
        )
        with patch("preconsultas.whatsapp.conversational_ai.interpret_answer", return_value=interpretation):
            whatsapp.drain(self.fake)
        self.assertTrue(conversation_media.drain_media(media_client=self.fake,
                                                       transcriber=ControlledTranscriber()), msg={
            "text": list(PilotWhatsAppIncoming.objects.filter(invite=self.invite).order_by("pk").values_list(
                "pk", "state", "semantic_work__state")),
            "media": list(PilotConversationMedia.objects.filter(incoming__invite=self.invite).values_list(
                "state", "failure_code", "incoming__state")),
        })
        self.assertTrue(conversation_media.drain_media(media_client=self.fake,
                                                       transcriber=ControlledTranscriber()))
        self.assertEqual(later_media.__class__.objects.get(pk=later_media.pk).state, "succeeded")

        # Queue two audio events before the worker runs. It downloads and
        # transcribes the first before it starts the second, by message order.
        first = self.receive_audio("I8B-FIRST-AUDIO", timestamp=when + timedelta(seconds=2))
        second = self.receive_audio("I8B-SECOND-AUDIO", timestamp=when + timedelta(seconds=3))
        self.assertEqual((first.status_code, second.status_code), (202, 202))
        first_media = PilotConversationMedia.objects.get(
            incoming__normalized__data__provider_message_id="I8B-FIRST-AUDIO",
        )
        second_media = PilotConversationMedia.objects.get(
            incoming__normalized__data__provider_message_id="I8B-SECOND-AUDIO",
        )
        self.assertTrue(conversation_media.drain_media(media_client=self.fake,
                                                       transcriber=ControlledTranscriber()))
        self.assertEqual(first_media.__class__.objects.get(pk=first_media.pk).state, "queued")
        self.assertEqual(second_media.__class__.objects.get(pk=second_media.pk).state, "download_pending")
        self.assertTrue(conversation_media.drain_media(media_client=self.fake,
                                                       transcriber=ControlledTranscriber()))
        self.assertEqual(first_media.__class__.objects.get(pk=first_media.pk).state, "succeeded")
        self.assertEqual(second_media.__class__.objects.get(pk=second_media.pk).state, "download_pending")
        self.assertTrue(conversation_media.drain_media(media_client=self.fake,
                                                       transcriber=ControlledTranscriber()))
        self.assertTrue(conversation_media.drain_media(media_client=self.fake,
                                                       transcriber=ControlledTranscriber()))
        self.assertEqual(second_media.__class__.objects.get(pk=second_media.pk).state, "succeeded")

    def test_invalid_audio_and_download_failure_preserve_authenticated_inbox(self):
        invalid_bytes = b"not an audio file"
        self.assertEqual(self.receive_audio("I8B-INVALID-AUDIO", data=invalid_bytes).status_code, 202)
        invalid = PilotWhatsAppIncoming.objects.get(normalized__data__provider_message_id="I8B-INVALID-AUDIO")
        invalid_media = PilotConversationMedia.objects.get(incoming=invalid)
        self.fake.download_media.return_value = invalid_bytes
        self.assertTrue(conversation_media.drain_media(media_client=self.fake, transcriber=ControlledTranscriber()))
        invalid.refresh_from_db()
        invalid_media.refresh_from_db()
        self.assertEqual((invalid.state, invalid_media.state, invalid_media.failure_code),
                         ("media_failed", "failed", "invalid_audio"))
        self.assertTrue(PilotWhatsAppIncoming.objects.filter(pk=invalid.pk).exists())

        # A fresh event records the failure without deleting or misclassifying it as text.
        self.fake.download_media.return_value = opus_ogg()
        self.assertEqual(self.receive_audio("I8B-UNAVAILABLE", timestamp=timezone.now() + timedelta(seconds=1)).status_code,
                         202)
        unavailable = PilotWhatsAppIncoming.objects.get(normalized__data__provider_message_id="I8B-UNAVAILABLE")
        unavailable_media = PilotConversationMedia.objects.get(incoming=unavailable)
        self.fake.download_media.side_effect = TransportError("provider_unavailable")
        self.assertTrue(conversation_media.drain_media(media_client=self.fake, transcriber=ControlledTranscriber()))
        unavailable.refresh_from_db()
        unavailable_media.refresh_from_db()
        self.assertEqual((unavailable.state, unavailable_media.state), ("media_pending", "download_pending"))
        self.assertEqual(unavailable_media.attempts.latest("number").result["error_code"], "provider_unavailable")
        for _ in range(2):
            PilotConversationMedia.objects.filter(pk=unavailable_media.pk).update(available_at=timezone.now())
            self.assertTrue(conversation_media.drain_media(media_client=self.fake,
                                                           transcriber=ControlledTranscriber()))
        unavailable.refresh_from_db()
        unavailable_media.refresh_from_db()
        self.assertEqual((unavailable.state, unavailable_media.state, unavailable_media.failure_code),
                         ("media_failed", "failed", "provider_unavailable"))
        self.assertEqual(unavailable_media.attempts.filter(capability="download").count(), 3)

    def test_cancellation_during_transcription_discards_result_but_preserves_media_history(self):
        self.assertEqual(self.receive_audio("I8B-CANCEL-AUDIO").status_code, 202)
        media = PilotConversationMedia.objects.get(
            incoming__normalized__data__provider_message_id="I8B-CANCEL-AUDIO",
        )
        self.assertTrue(conversation_media.drain_media(media_client=self.fake, transcriber=ControlledTranscriber()))

        class CancellingTranscriber(ControlledTranscriber):
            def transcribe(inner, request, audio):
                session = InterviewSession.objects.get(pk=request["session_id"])
                whatsapp.cancel_interview_session(
                    session.pk, actor=self.reception_user, expected_revision=session.revision,
                    reason="Teste sintético de cancelamento durante transcrição.",
                )
                return ControlledTranscriber().transcribe(request, audio)

        self.assertTrue(conversation_media.drain_media(media_client=self.fake,
                                                       transcriber=CancellingTranscriber()))
        media.refresh_from_db()
        self.assertEqual(media.state, "failed")
        attempt = media.attempts.get(capability="transcribe")
        self.assertEqual(attempt.result["result"]["error_code"], "interview_inactive")
        self.assertTrue(Path(media.blob_ref and conversation_media.private_media_store.blob_path(media.blob_ref)).exists())

    def test_external_provider_requires_session_gate_and_never_calls_provider_without_it(self):
        self.assertEqual(self.receive_audio("I8B-EXTERNAL-GATE").status_code, 202)
        media = PilotConversationMedia.objects.get(
            incoming__normalized__data__provider_message_id="I8B-EXTERNAL-GATE",
        )
        self.assertTrue(conversation_media.drain_media(media_client=self.fake, transcriber=ControlledTranscriber()))

        class ExternalTranscriber(ControlledTranscriber):
            requires_external_gate = True

            def transcribe(inner, request, audio):
                raise AssertionError("no external provider call without the session gate")

        self.assertTrue(conversation_media.drain_media(media_client=self.fake, transcriber=ExternalTranscriber()))
        media.refresh_from_db()
        self.assertEqual((media.state, media.failure_code), ("failed", "external_data_not_authorized"))
        self.assertEqual(media.attempts.filter(capability="transcribe").count(), 1)
        self.assertEqual(media.attempts.get(capability="transcribe").result["result"]["error_code"],
                         "external_data_not_authorized")

    def test_incomprehensible_audio_keeps_original_and_records_sanitized_failure(self):
        self.assertEqual(self.receive_audio("I8B-UNCLEAR-AUDIO").status_code, 202)
        media = PilotConversationMedia.objects.get(
            incoming__normalized__data__provider_message_id="I8B-UNCLEAR-AUDIO",
        )
        self.assertTrue(conversation_media.drain_media(media_client=self.fake, transcriber=ControlledTranscriber()))

        class EmptyTranscriber(ControlledTranscriber):
            def transcribe(inner, request, audio):
                return {
                    "contract_version": "transcription.v1", "operation": "transcribe.result",
                    "request_id": request["request_id"], "session_id": request["session_id"],
                    "expected_revision": request["expected_revision"], "context_id": request["context_id"],
                    "source_id": request["source"]["source_id"],
                    "source_version": request["source"]["version"], "status": "failed",
                    "transcript": None, "segments": [], "error_code": "transcription_failed",
                }

        self.assertTrue(conversation_media.drain_media(media_client=self.fake, transcriber=EmptyTranscriber()))
        media.refresh_from_db()
        self.assertEqual((media.state, media.failure_code), ("failed", "transcription_failed"))
        self.assertTrue(conversation_media.private_media_store.blob_path(media.blob_ref).exists())
        result = media.attempts.get(capability="transcribe").result["result"]
        self.assertEqual((result["transcript"], result["segments"], result["error_code"]),
                         (None, [], "transcription_failed"))

    def test_audio_isolated_between_interviews(self):
        self.assertEqual(self.receive_audio("I8B-PRIVATE-AUDIO").status_code, 202)
        media = PilotConversationMedia.objects.get(
            incoming__normalized__data__provider_message_id="I8B-PRIVATE-AUDIO",
        )
        other_patient = Patient.objects.create(name="Pessoa fictícia isolada I8B")
        other_case = Consultation.objects.create(
            slug="consulta-isolada-i8b", clinic=self.case.clinic, doctor=self.case.doctor,
            patient=other_patient, scheduled_for=timezone.now(), status=Consultation.STATUS_NOT_STARTED,
        )
        from . import interview
        other_session = interview.create_session(other_case.pk, actor=self.reception_user)
        from django.core.exceptions import PermissionDenied
        with self.assertRaises(PermissionDenied):
            conversation_media.read_media_result(other_session.session_id, media.pk, actor=self.doctor_user)


class ControlledTranscriber:
    processor_id = "synthetic-transcription"
    processor_version = "fixture-v1"

    def transcribe(self, request, audio):
        return {
            "contract_version": "transcription.v1", "operation": "transcribe.result",
            "request_id": request["request_id"], "session_id": request["session_id"],
            "expected_revision": request["expected_revision"], "context_id": request["context_id"],
            "source_id": request["source"]["source_id"], "source_version": request["source"]["version"],
            "status": "succeeded", "transcript": "Relato fictício enviado por áudio.",
            "segments": [{"index": 0, "text": "Relato fictício enviado por áudio."}], "error_code": None,
        }


class I8BAudioTransactionTests(WhatsAppE9Fixture, TransactionTestCase):
    """Exercise media claiming in autocommit mode, as the PostgreSQL worker does."""

    def test_queued_audio_can_be_claimed_and_transcribed_outside_testcase_transaction(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"PILOT_DOCUMENT_ROOT": str(folder)}))
        self.boot_invitation()
        self.answer("CONFIRMO", "IN-I8B-TRANSACTION-CONSENT")
        self.fake.download_media = Mock(return_value=opus_ogg())

        payload = {
            "event": "messages.upsert", "instance": self.fake.config.instance,
            "data": {
                "key": {"id": "IN-I8B-TRANSACTION-AUDIO", "fromMe": False,
                        "remoteJid": f"{self.invite.recipient}@s.whatsapp.net"},
                "message": {"audioMessage": {"mimetype": "audio/ogg; codecs=opus",
                                               "fileLength": len(opus_ogg()), "seconds": 4, "ptt": True}},
                "messageTimestamp": int(timezone.now().timestamp()),
            },
        }
        response = self.post(payload)
        self.assertEqual(response.status_code, 202)
        incoming = PilotWhatsAppIncoming.objects.get(
            normalized__data__provider_message_id="IN-I8B-TRANSACTION-AUDIO",
        )
        media = PilotConversationMedia.objects.get(incoming=incoming)
        self.assertTrue(conversation_media.drain_media(
            media_client=self.fake, transcriber=ControlledTranscriber(),
        ))
        self.assertEqual(PilotConversationMedia.objects.get(pk=media.pk).state, "queued")

        # TransactionTestCase intentionally leaves the DB connection in
        # autocommit; PostgreSQL rejects select_for_update without _claim's
        # own atomic boundary.
        self.assertTrue(conversation_media.drain_media(
            media_client=self.fake, transcriber=ControlledTranscriber(),
        ))
        media.refresh_from_db()
        incoming.refresh_from_db()
        self.assertEqual((media.state, incoming.state), ("succeeded", "media_processed"))
        self.assertEqual(media.attempts.filter(capability="transcribe", state="applied").count(), 1)


class TranscriptionAdapterTests(TestCase):
    def test_openai_compatible_adapter_sends_multipart_and_validates_transcription_v1(self):
        from .transcription_contract import make_request
        source_version = "a" * 64
        request = make_request(
            request_id="transcribe-1-1", session_id=1, expected_revision=2, consent_event_id="12",
            source={"source_id": 1, "version": source_version, "kind": "audio",
                    "media": {"reference": "blob-1", "mime_type": "audio/ogg", "filename": "voice.ogg",
                              "size_bytes": len(opus_ogg()), "sha256": "b" * 64},
                    "origin": "channel.v1", "event_id": "event-1"},
        )
        adapter = MultipartTranscriber("https://api.openai.com/v1", "gpt-transcribe", "synthetic-key")
        opener = Mock()
        opener.open.return_value = BytesIO('{"text":"Transcrição fictícia."}'.encode("utf-8"))
        with patch("preconsultas.audio_transcription.build_opener", return_value=opener):
            result = adapter.transcribe(request, opus_ogg())
        http_request = opener.open.call_args.args[0]
        self.assertEqual(http_request.full_url, "https://api.openai.com/v1/audio/transcriptions")
        self.assertEqual(http_request.get_method(), "POST")
        self.assertIn(b'name="model"', http_request.data)
        self.assertIn(b'gpt-transcribe', http_request.data)
        self.assertIn(b'name="response_format"\r\n\r\njson\r\n', http_request.data)
        self.assertNotIn(b'name="response_format"\r\n\r\n\r\njson', http_request.data)
        self.assertIn(b'filename="voice.ogg"', http_request.data)
        self.assertIn(opus_ogg(), http_request.data)
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["transcript"], "Transcrição fictícia.")
        self.assertNotIn("synthetic-key", json.dumps(result))
        opener.open.return_value = BytesIO(json.dumps({"text": "a" * 4500}).encode("utf-8"))
        with patch("preconsultas.audio_transcription.build_opener", return_value=opener):
            long_result = adapter.transcribe(request, opus_ogg())
        self.assertEqual("".join(segment["text"] for segment in long_result["segments"]), "a" * 4500)
        self.assertEqual(len(long_result["segments"]), 3)
        opener.open.return_value = BytesIO(b'{"text":""}')
        with patch("preconsultas.audio_transcription.build_opener", return_value=opener):
            empty_result = adapter.transcribe(request, opus_ogg())
        self.assertEqual((empty_result["status"], empty_result["error_code"]),
                         ("failed", "transcription_failed"))

    def test_provider_rate_limit_is_retryable_but_invalid_request_is_terminal(self):
        from .transcription_contract import make_request
        request = make_request(
            request_id="transcribe-1-1", session_id=1, expected_revision=2, consent_event_id="12",
            source={"source_id": 1, "version": "a" * 64, "kind": "audio",
                    "media": {"reference": "blob-1", "mime_type": "audio/ogg", "filename": "voice.ogg",
                              "size_bytes": len(opus_ogg()), "sha256": "b" * 64},
                    "origin": "channel.v1", "event_id": "event-1"},
        )
        adapter = MultipartTranscriber("https://api.openai.com/v1", "gpt-transcribe", "synthetic-key")
        for status, expected in ((429, True), (503, True), (400, False)):
            opener = Mock()
            opener.open.side_effect = HTTPError("https://api.openai.com/v1/audio/transcriptions", status,
                                                 "synthetic", {}, BytesIO(b"provider detail not retained"))
            with patch("preconsultas.audio_transcription.build_opener", return_value=opener):
                with self.assertRaises(MediaProcessingError) as caught:
                    adapter.transcribe(request, opus_ogg())
            self.assertEqual(caught.exception.transient, expected)
            self.assertNotIn("provider detail", str(caught.exception))

    @patch.dict(os.environ, {}, clear=True)
    def test_external_transcriber_is_disabled_without_explicit_environment_and_key(self):
        self.assertIsNone(configured_transcriber())

    def test_evolution_download_media_decodes_provider_base64_without_logging_content(self):
        from .test_pilot_whatsapp import CONFIG
        client = EvolutionClient(CONFIG)
        client._request = Mock(return_value={"base64": base64.b64encode(opus_ogg()).decode("ascii")})
        provider_message = {"key": {"id": "PROVIDER-MESSAGE-1", "fromMe": False},
                            "message": {"audioMessage": {"mediaKey": "synthetic-only"}},
                            "messageTimestamp": 1}
        self.assertEqual(client.download_media(provider_message), opus_ogg())
        self.assertEqual(client._request.call_args.args[0], f"/chat/getBase64FromMediaMessage/{CONFIG.instance}")
        self.assertEqual(client._request.call_args.args[1]["message"], provider_message)
        client._request.return_value = {"base64": "invalid!!!"}
        with self.assertRaises(TransportError) as caught:
            client.download_media(provider_message)
        self.assertEqual(caught.exception.code, "invalid_media_response")

    def test_evolution_media_error_is_classified_without_retaining_provider_text(self):
        from .whatsapp_evolution import _provider_error_category

        self.assertEqual(_provider_error_category(
            400, b'{"status":400,"error":"Bad Request","response":{"message":["Message not found in database"]}}',
        ), "provider_message_not_found")
        self.assertEqual(_provider_error_category(
            400, b'{"status":400,"error":"Bad Request","response":{"message":["Cannot read properties of undefined"]}}',
        ), "provider_message_shape_error")

    def test_document_worker_gets_media_ai_gate_config_but_not_webhook_secret(self):
        from pathlib import Path

        source = Path("compose.e4.yaml").read_text(encoding="utf-8")
        service = source.split("  document-worker:", 1)[1].split("  evolution:", 1)[0]
        self.assertIn('PRECONSULTA_AI_SESSION_GATE_ENABLED: "true"', service)
        self.assertIn("PRECONSULTA_CONVERSATIONAL_AI_PROVIDER: openai_compatible", service)
        self.assertIn("PRECONSULTA_DEPLOYMENT_ENV: homologation", service)
        self.assertIn("PRECONSULTA_AI_MODEL: qwen/qwen3.8-27b", service)
        self.assertNotIn("PRECONSULTA_AI_DEMO_POLICY_OPERATOR:", service)
        self.assertNotIn("PILOT_WA_WEBHOOK_SECRET", service)
