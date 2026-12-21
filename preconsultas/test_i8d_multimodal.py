"""I8D end-to-end multimodal interview tests; all content is fictitious."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from django.test import TestCase
from django.utils import timezone

from . import conversation_media, interview, whatsapp
from .conversational_ai import Interpretation
from .consent import record_simulated_consent
from .models import (ConsentEvidence, Consultation, InterviewEvent, InterviewSession,
                     PilotConversationMedia)
from .state_engine import transition
from .test_i8b_audio import opus_ogg
from .test_i8c_documents import synthetic_image
from .test_pilot_documents import text_pdf
from .test_pilot_whatsapp_e9 import WhatsAppE9Fixture


class SemanticFixtureProvider:
    name = "controlled-multimodal"
    supports_multimodal = True
    last_metrics = {"prompt_tokens": 90, "completion_tokens": 45}

    def __init__(self):
        self.calls = []

    def complete(self, *, system, user, schema):
        self.calls.append(user)
        question = user["question_id"]
        answer = user["answer"]
        keys = {
            "P1": {"reason": answer},
            "P2": {"onset": answer, "evolution": answer},
            "P3": {"impact": answer},
            "P4": {"history": answer},
            "P5": {"medication_use": answer},
            "P6": {"allergies": answer},
            "P8": {"additional_information": answer},
        }.get(question, {})
        result = {
            "classification": "sufficient" if keys else "partial",
            "extracted": [{"key": key, "value": value,
                           "evidence": [{"turn": "current", "quote": value}]}
                          for key, value in keys.items()],
            "clarification": None, "clarification_field": None,
        }
        return json.dumps(result, ensure_ascii=False), "controlled-v1"


class I8DMultimodalTests(WhatsAppE9Fixture, TestCase):
    def setUp(self):
        super().setUp()
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"PILOT_DOCUMENT_ROOT": str(folder)}))
        self.boot_invitation()
        self.answer("CONFIRMO", "I8D-P0")
        self.fake.download_media = Mock()
        self.provider = SemanticFixtureProvider()

    def _media_event(self, provider_id, kind, *, data, filename, mime, timestamp):
        descriptor = {"mimetype": mime, "fileLength": len(data), "fileName": filename,
                      "seconds": 3, "ptt": kind == "audio", "caption": "Conteúdo fictício."}
        if kind == "audio":
            message = {"audioMessage": descriptor}
        elif kind == "image":
            descriptor.update(width=640, height=480)
            message = {"imageMessage": descriptor}
        else:
            descriptor["pageCount"] = 1
            message = {"documentMessage": descriptor}
        return {"event": "messages.upsert", "instance": self.fake.config.instance,
                "data": {"key": {"id": provider_id, "fromMe": False,
                                  "remoteJid": f"{self.invite.recipient}@s.whatsapp.net"},
                         "message": message,
                         "messageTimestamp": int(timestamp.timestamp())}}

    def _receive_media(self, provider_id, kind, data, filename, mime, offset):
        payload = self._media_event(provider_id, kind, data=data, filename=filename, mime=mime,
                                    timestamp=timezone.now())
        response = self.post(payload)
        self.assertEqual(response.status_code, 202)
        return PilotConversationMedia.objects.get(incoming__normalized__data__provider_message_id=provider_id)

    def _process_audio(self, media):
        self.fake.download_media.return_value = opus_ogg()
        self.assertTrue(conversation_media.drain_media(media_client=self.fake))
        self.assertTrue(conversation_media.drain_media(media_client=self.fake,
                                                       transcriber=_Transcript("A dor começou há cinco dias e piorou ontem."),
                                                       semantic_provider=self.provider))
        whatsapp.drain(self.fake)

    def _process_document(self, media, content, extracted_text):
        self.fake.download_media.return_value = content
        self.assertTrue(conversation_media.drain_media(media_client=self.fake))
        with patch("preconsultas.conversation_media.document_extraction.extract_pages",
                   return_value=([{"number": 1, "text": extracted_text, "version": "f" * 64}], [1])):
            self.assertTrue(conversation_media.drain_media(media_client=self.fake,
                                                           semantic_provider=self.provider))
        whatsapp.drain(self.fake)

    def _semantic_text_reply(self, text, provider_id):
        def interpret(question, answer, **kwargs):
            # The request handed to the ordinary provider adapter must carry
            # source provenance from earlier audio/document turns.
            self.previous_answers_seen = kwargs.get("previous_answers", [])
            question_id = question["question_id"]
            fields = {"P1": {"reason": answer},
                      "P5": {"medication_use": answer},
                      "P6": {"allergies": answer}, "P8": {"additional_information": answer}}.get(
                          question_id, {})
            return Interpretation("sufficient", fields, None, "controlled-multimodal", "fixture-v1", 12,
                                  {key: [{"turn": "current", "quote": answer}] for key in fields})

        with patch("preconsultas.whatsapp.conversational_ai.interpret_answer", side_effect=interpret):
            self.answer(text, provider_id)

    def test_text_audio_photo_pdf_text_recap_and_publication_keep_sources(self):
        self._semantic_text_reply("Motivo fictício para a consulta.", "I8D-P1")
        state = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual(state.current_question, "P2", list(state.events.order_by("pk").values_list("kind", "data")))

        audio = self._receive_media("I8D-AUDIO", "audio", opus_ogg(), "relato.ogg", "audio/ogg", 10)
        self._process_audio(audio)
        audio.refresh_from_db()
        self.assertEqual(audio.state, "succeeded")
        self.assertEqual(InterviewSession.objects.get(pk=self.session_id).current_question, "P3")

        image_bytes = synthetic_image("PNG")
        image = self._receive_media("I8D-PHOTO", "image", image_bytes, "exame.png", "image/png", 20)
        self._process_document(image, image_bytes, "Relato fictício: dificuldade para subir escadas.")
        image.refresh_from_db()
        self.assertEqual(image.state, "succeeded")
        self.assertEqual(InterviewSession.objects.get(pk=self.session_id).current_question, "P4")

        pdf_bytes = text_pdf(1)
        pdf = self._receive_media("I8D-PDF", "pdf", pdf_bytes, "historico-ficticio.pdf", "application/pdf", 30)
        self._process_document(pdf, pdf_bytes, "Informação fictícia de histórico de saúde.")
        self.assertEqual(InterviewSession.objects.get(pk=self.session_id).current_question, "P5")
        self.assertEqual(interview.semantic_memory(InterviewSession.objects.get(pk=self.session_id))["onset"]["source_kind"],
                         "patient_audio_transcript")
        self.assertEqual(interview.semantic_memory(InterviewSession.objects.get(pk=self.session_id))["impact"]["source_kind"],
                         "patient_document")
        self.assertEqual(len(self.provider.calls), 3)
        self.assertTrue(all(call.get("consultation_id") == self.case.pk and call.get("sources")
                            for call in self.provider.calls[1:]))

        self._semantic_text_reply("Uso losartana diariamente.", "I8D-P5")
        state = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual(state.current_question, "P6", (list(state.events.order_by("pk").values_list("kind", "question_id", "data")),
                         getattr(self, "previous_answers_seen", None),
                         list(self.invite.replies.order_by("pk").values_list("state", "semantic_attempts"))))
        self.assertTrue(any(item.get("origin") in {"patient_audio_transcript", "patient_document"}
                            for item in self.previous_answers_seen))
        self._semantic_text_reply("Não tenho alergias conhecidas.", "I8D-P6")
        self.answer("Não vou enviar documentos.", "I8D-P7")
        self._semantic_text_reply("Sem mais informações.", "I8D-P8")
        state = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual(state.current_question, "P9")
        recap = state.events.filter(kind="multimodal_evidence").count()
        self.assertEqual(recap, 3)
        self.assertIn("Transcrição do áudio enviado", interview._patient_recap_text(state))
        self.assertIn("Conteúdo extraído do documento enviado", interview._patient_recap_text(state))
        self.answer("CONFIRMO", "I8D-P9")
        state.refresh_from_db()
        self.assertEqual(state.state, "completed")

        from . import pilot_publication
        candidate = pilot_publication.build_candidate(
            state.pk, actor=self.doctor_user, expected_revision=state.revision,
        )
        state.refresh_from_db()
        candidate.refresh_from_db()
        self.assertEqual([item["kind"] for item in candidate.content["conversation_media"]],
                         ["audio", "image", "pdf"])
        self.assertTrue(any(ref["kind"] == "conversation_media" for ref in candidate.evidence))
        self.assertTrue(any(event.kind == "multimodal_evidence" for event in state.events.all()))
        self.assertEqual(PilotConversationMedia.objects.filter(incoming__invite__session=state).count(), 3)
        # P0-P9 completion and clinical publication are distinct. Advance the
        # synthetic operational consultation using the existing consent and
        # state-transition services before the doctor's explicit publication.
        transition(self.case.pk, Consultation.STATUS_AWAITING_CONSENT, actor=self.reception_user)
        record_simulated_consent(
            self.case.pk, term_version="i8d-fictitious-v1",
            manifestation=ConsentEvidence.ACCEPTED, actor=self.reception_user,
        )
        transition(self.case.pk, Consultation.STATUS_IN_PROGRESS, actor=self.reception_user,
                   consent_version="i8d-fictitious-v1")
        transition(self.case.pk, Consultation.STATUS_AWAITING_PATIENT, actor=self.reception_user)
        transition(self.case.pk, Consultation.STATUS_COMPLETED, actor=self.reception_user)
        # Exercise the real explicit E8 publication boundary, not only candidate
        # assembly, and verify the immutable snapshot retains the same provenance.
        publication = pilot_publication.publish_candidate(
            state.pk, candidate.pk, actor=self.doctor_user, expected_revision=state.revision,
            acknowledged_documents=[],
        )
        self.assertEqual(publication.state, "current")
        self.assertEqual([item["kind"] for item in publication.content_snapshot["conversation_media"]],
                         ["audio", "image", "pdf"])
        self.assertEqual(
            {item["media_id"] for item in publication.content_snapshot["conversation_media"]},
            {audio.pk, image.pk, pdf.pk},
        )
        self.assertEqual(
            {ref["source_id"] for ref in publication.evidence_snapshot if ref["kind"] == "conversation_media"},
            {audio.pk, image.pk, pdf.pk},
        )

    def test_openai_responses_receives_only_scoped_image_pdf_sources(self):
        from .conversational_ai import OpenAIResponsesProvider

        image_data = synthetic_image("PNG")
        image = self._receive_media("I8D-NATIVE-IMAGE", "image", image_data, "ficticio.png", "image/png", 10)
        self._process_document(image, image_data, "Laudo fictício de joelho.")
        image.refresh_from_db()
        pdf_data = text_pdf(1)
        pdf = self._receive_media("I8D-NATIVE-PDF", "pdf", pdf_data, "ficticio.pdf", "application/pdf", 20)
        self._process_document(pdf, pdf_data, "Exame fictício em PDF.")
        pdf.refresh_from_db()
        response = OpenAIResponsesProvider(
            "https://api.openai.com/v1", "test-model", "test-key",
            media_resolver=lambda consultation_id, source: (
                pdf_data if source["kind"] == "pdf" else image_data
            ),
        )
        payload_user = {"question_id": "P2", "answer": "Relato fictício.", "consultation_id": self.case.pk,
                        "sources": [conversation_media.ai_v1_media_source(image),
                                    conversation_media.ai_v1_media_source(pdf)]}
        shaped = response._responses_input(payload_user)
        self.assertEqual(shaped[0]["content"][1]["type"], "input_image")
        self.assertEqual(shaped[0]["content"][2]["type"], "input_file")
        self.assertEqual(shaped[0]["content"][2]["filename"], "evidence-2.pdf")
        self.assertNotIn("consultation_id", shaped[0]["content"][0]["text"])
        self.assertNotIn("source_id", shaped[0]["content"][0]["text"])
        self.assertNotIn("ficticio.png", shaped[0]["content"][0]["text"])
        self.assertNotIn("ficticio.pdf", shaped[0]["content"][0]["text"])
        self.assertIn("test-model", response.model)

    def test_medical_workspace_serves_original_media_only_to_assigned_doctor(self):
        from django.urls import reverse

        audio_bytes = opus_ogg()
        media = self._receive_media("I8D-WORKSPACE-AUDIO", "audio", audio_bytes,
                                    "relato.ogg", "audio/ogg", 10)
        self._process_audio(media)
        from . import medical_workspace
        projection = medical_workspace.consultation_workspace(self.case.slug, actor=self.doctor_user)
        audio_turn = next(item for item in projection["timeline"] if item.get("kind") == "audio")
        self.assertEqual(audio_turn["original_url"], reverse(
            "preconsultas:medical_conversation_media", args=[self.session_id, media.pk],
        ))
        self.client.force_login(self.doctor_user)
        response = self.client.get(audio_turn["original_url"])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), audio_bytes)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.client.force_login(self.reception_user)
        self.assertEqual(self.client.get(audio_turn["original_url"]).status_code, 404)


class _Transcript:
    processor_id = "synthetic-i8d-transcriber"
    processor_version = "fixture-v1"

    def __init__(self, text):
        self.text = text

    def transcribe(self, request, audio):
        return {"contract_version": "transcription.v1", "operation": "transcribe.result",
                "request_id": request["request_id"], "session_id": request["session_id"],
                "expected_revision": request["expected_revision"], "context_id": request["context_id"],
                "source_id": request["source"]["source_id"], "source_version": request["source"]["version"],
                "status": "succeeded", "transcript": self.text,
                "segments": [{"index": 0, "text": self.text}],
                "error_code": None}
