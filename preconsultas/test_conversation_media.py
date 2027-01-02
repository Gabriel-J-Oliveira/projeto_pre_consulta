"""Controlled multimodal media tests; no provider or WhatsApp call is made."""
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.exceptions import PermissionDenied
from django.test import TestCase

from . import conversation_media
from .models import InterviewEvent, PilotConversationMedia, PilotConversationMediaAttempt, PilotWhatsAppIncoming
from .private_media_store import read_blob
from .test_pilot_whatsapp_e9 import WhatsAppE9Fixture
from . import transcription_contract


class ControlledTranscriber:
    processor_id = "controlled-transcriber"
    processor_version = "fixture-v1"

    def transcribe(self, request, audio):
        return {
            "contract_version": "transcription.v1", "operation": "transcribe.result",
            "request_id": request["request_id"], "session_id": request["session_id"],
            "expected_revision": request["expected_revision"], "context_id": request["context_id"],
            "source_id": request["source"]["source_id"],
            "source_version": request["source"]["version"], "status": "succeeded",
            "transcript": "Relato fictício de dor no joelho.",
            "segments": [{"index": 0, "text": "Relato fictício de dor no joelho."}], "error_code": None,
        }


class ConversationMediaTests(WhatsAppE9Fixture, TestCase):
    def setUp(self):
        super().setUp()
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"PILOT_DOCUMENT_ROOT": str(self.folder)}))
        self.boot_invitation()
        self.answer("CONFIRMO", "IN-MEDIA-CONSENT")

    def make_incoming(self, provider_id):
        return PilotWhatsAppIncoming.objects.create(
            invite=self.invite, identity=hashlib.sha256(provider_id.encode()).hexdigest(),
            event_version=hashlib.sha256((provider_id + "-event").encode()).hexdigest(),
            normalized={"kind": "media"}, state="pending",
        )

    def receive(self, *, data=None, mime="audio/mpeg", name="ficticio.mp3", incoming=None):
        incoming = incoming or self.make_incoming(f"MEDIA-{PilotWhatsAppIncoming.objects.count() + 1}")
        return incoming, conversation_media.receive_media(
            incoming.pk, content=data if data is not None else b"ID3" + b"\x00" * 64,
            filename=name, declared_mime=mime,
        )

    def test_audio_is_private_idempotent_and_transcription_is_provenance_bound(self):
        incoming, first = self.receive()
        duplicate = conversation_media.receive_media(
            incoming.pk, content=b"ID3" + b"\x00" * 64, filename="ficticio.mp3", declared_mime="audio/mpeg",
        )
        self.assertEqual(first.media_id, duplicate.media_id)
        self.assertTrue(duplicate.duplicate)
        media = PilotConversationMedia.objects.get(pk=first.media_id)
        self.assertEqual(read_blob(media.blob_ref, size_bytes=media.size_bytes, sha256=media.sha256),
                         b"ID3" + b"\x00" * 64)
        self.assertEqual(media.incoming.invite.session_id, self.session_id)
        self.assertEqual(media.sha256, hashlib.sha256(b"ID3" + b"\x00" * 64).hexdigest())
        self.assertFalse(conversation_media.process_media(media.pk))  # No transcriber configured.
        self.assertEqual(media.attempts.count(), 0)

        self.assertTrue(conversation_media.process_media(media.pk, transcriber=ControlledTranscriber()))
        media.refresh_from_db()
        self.assertEqual(media.state, "succeeded")
        attempt = media.attempts.get(number=1)
        self.assertEqual(attempt.capability, "transcribe")
        result = attempt.result["result"]
        self.assertEqual(result["source_version"], media.source_version)
        self.assertEqual(result["transcript"], "Relato fictício de dor no joelho.")
        self.assertEqual(transcription_contract.validate_response(result, attempt.request), result)

        visible = conversation_media.read_media_result(
            self.session_id, media.pk, actor=self.doctor_user,
        )
        self.assertEqual(visible["attempts"][0]["result_version"], attempt.result_version)
        with self.assertRaises(PermissionDenied):
            conversation_media.read_media_result(self.session_id, media.pk, actor=self.reception_user)
        with self.assertRaises(PermissionDenied):
            conversation_media.read_media_original(self.session_id, media.pk, actor=self.reception_user)

    def test_media_reference_fits_existing_provider_neutral_ai_v1_contract(self):
        from .ai_contract import fingerprint as ai_fingerprint, validate_request, validate_response
        from .ai_provider import FakeAIProvider

        _, receipt = self.receive()
        media = PilotConversationMedia.objects.get(pk=receipt.media_id)
        consent = InterviewEvent.objects.get(session_id=self.session_id, question_id="P0", kind="accepted")
        request = {"contract_version": "ai.v1", "operation": "extract_structured",
                   "consultation_id": media.incoming.invite.session.consultation_id,
                   "consent": {"id": consent.pk, "version": "p0-confirmed"},
                   "sources": [conversation_media.ai_v1_media_source(media)], "context_id": ""}
        request["context_id"] = ai_fingerprint({key: value for key, value in request.items()
                                                if key != "context_id"})
        validate_request(request)
        response = FakeAIProvider().extract_structured(request)
        self.assertEqual(validate_response(response, request), response)

    def test_pdf_reuses_e7_extractor_and_document_contract(self):
        incoming = self.make_incoming("MEDIA-PDF-1")
        from .test_pilot_documents import text_pdf
        receipt = conversation_media.receive_media(
            incoming.pk, content=text_pdf(), filename="ficticio.pdf", declared_mime="application/pdf",
        )
        with patch("preconsultas.document_extraction.extract_pages", return_value=(
                [{"number": 1, "text": "Documento fictício", "version": "a" * 64}], [])):
            self.assertTrue(conversation_media.process_media(receipt.media_id))
        attempt = PilotConversationMediaAttempt.objects.get(media_id=receipt.media_id)
        result = attempt.result["result"]
        self.assertEqual(result["contract_version"], "document.v1")
        self.assertEqual(result["operation"], "process.result")
        self.assertEqual(result["data"]["status"], "succeeded")
        self.assertEqual(result["data"]["pages"][0]["text"], "Documento fictício")

    def test_documents_are_independent_but_audio_remains_ordered(self):
        first_incoming, first = self.receive()
        second_incoming = self.make_incoming("MEDIA-PDF-ORDERED")
        from .test_pilot_documents import text_pdf
        second = conversation_media.receive_media(
            second_incoming.pk, content=text_pdf(), filename="ficticio.pdf", declared_mime="application/pdf",
        )
        self.assertLess(first_incoming.pk, second_incoming.pk)
        # A later document is independent evidence and must not wait for OCR or
        # transcription of an earlier audio turn.
        with patch("preconsultas.document_extraction.extract_pages", return_value=(
                [{"number": 1, "text": "Documento fictício", "version": "b" * 64}], [])):
            self.assertTrue(conversation_media.process_media(second.media_id))
        # Conversely, two audio turns preserve their semantic order.
        later_incoming = self.make_incoming("MEDIA-AUDIO-LATER")
        later = conversation_media.receive_media(
            later_incoming.pk, content=b"ID3" + b"\x01" * 64,
            filename="ficticio-posterior.mp3", declared_mime="audio/mpeg",
        )
        PilotWhatsAppIncoming.objects.filter(pk__in=(first_incoming.pk, later_incoming.pk)).update(
            state="media_pending",
        )
        self.assertFalse(conversation_media.process_media(later.media_id, transcriber=ControlledTranscriber()))
        self.assertTrue(conversation_media.process_media(first.media_id, transcriber=ControlledTranscriber()))
        PilotWhatsAppIncoming.objects.filter(pk=first_incoming.pk).update(state="media_processed")
        self.assertTrue(conversation_media.process_media(later.media_id, transcriber=ControlledTranscriber()))

    def test_rejects_mime_mismatch_and_same_event_with_different_bytes(self):
        incoming = self.make_incoming("MEDIA-CONFLICT")
        conversation_media.receive_media(
            incoming.pk, content=b"ID3" + b"\x00" * 16, filename="ficticio.mp3", declared_mime="audio/mpeg",
        )
        with self.assertRaises(conversation_media.MediaInputError):
            conversation_media.receive_media(
                incoming.pk, content=b"ID3" + b"\x01" * 16, filename="ficticio.mp3", declared_mime="audio/mpeg",
            )
        with self.assertRaises(conversation_media.MediaInputError):
            self.receive(data=b"ID3" + b"\x00" * 32, mime="image/png")

    def test_media_requires_an_accepted_active_session(self):
        # Before a valid P0 acceptance, E4 has not created an eligible session input.
        session_id, invite_id = self.session_id, self.invite_id
        PilotWhatsAppIncoming.objects.filter(invite_id=invite_id).update(state="applied")
        from .models import PilotWhatsAppInvite
        PilotWhatsAppInvite.objects.filter(pk=invite_id).update(active=False)
        incoming = self.make_incoming("MEDIA-INACTIVE")
        with self.assertRaises(PermissionDenied):
            conversation_media.receive_media(
                incoming.pk, content=b"ID3" + b"\x00" * 32,
                filename="ficticio.mp3", declared_mime="audio/mpeg",
            )
        self.assertEqual((session_id, invite_id), (self.session_id, self.invite_id))

