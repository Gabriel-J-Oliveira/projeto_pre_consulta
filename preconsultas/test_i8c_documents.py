"""I8C WhatsApp image and PDF intake tests; all content is synthetic."""
from datetime import timedelta
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from PIL import Image, ImageDraw, ImageFont

from django.core.exceptions import PermissionDenied
from django.test import TestCase
from django.utils import timezone

from . import conversation_media, whatsapp
from .conversational_ai import Interpretation
from .models import (Consultation, InterviewSession, Patient, PilotConversationMedia,
                     PilotConversationMediaAttempt, PilotSemanticWork, PilotWhatsAppIncoming,
                     PilotWhatsAppOutbound)
from .test_i8b_audio import ControlledTranscriber, opus_ogg
from .test_pilot_documents import text_pdf
from .test_pilot_whatsapp_e9 import WhatsAppE9Fixture
from .whatsapp_evolution import TransportError


class I8CDocumentIntakeTests(WhatsAppE9Fixture, TestCase):
    def setUp(self):
        super().setUp()
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"PILOT_DOCUMENT_ROOT": str(self.folder)}))
        self.boot_invitation()
        self.answer("CONFIRMO", "IN-I8C-CONSENT")
        self.pdf = text_pdf(2)
        self.image = synthetic_image("PNG")
        self.jpeg = synthetic_image("JPEG")
        self.webp = synthetic_image("WEBP")
        self.fake.download_media = Mock()

    def test_four_images_and_close_intent_do_not_wait_for_ocr_or_semantic_work(self):
        """P7 closure advances while independent document work stays durable."""
        from . import interview
        from .test_interview import FIXTURE_ANSWERS

        for question_id in ("P1", "P2", "P3", "P4", "P5", "P6"):
            self.answer(FIXTURE_ANSWERS[question_id][0], f"I92-{question_id}")
        session = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual(session.current_question, "P7")

        media_rows = []
        received_at = timezone.now()
        for index in range(4):
            response, incoming, _ = self.receive_media(
                f"I92-PNG-{index + 1}", "image", timestamp=received_at + timedelta(seconds=index),
            )
            self.assertEqual(response.status_code, 202)
            media_rows.append(PilotConversationMedia.objects.get(incoming=incoming))
        self.assertTrue(all(row.state == "download_pending" for row in media_rows))
        receipt_notice = PilotWhatsAppOutbound.objects.filter(
            invite=self.invite, kind="status", question_id="P7", state="pending",
        ).latest("pk")
        self.assertIn("Recebi seu anexo", receipt_notice.text)
        self.assertIn("processamento ocorre em segundo plano", receipt_notice.text)

        closing_text = "Anexos enviados, são apenas esses."
        interpretation = Interpretation(
            "sufficient", {"documents_decision": "finished"}, None,
            "controlled", "i92-fixture", 1,
            {"documents_decision": [{"turn": "current", "quote": closing_text}]},
        )
        response = self.post(self.event(closing_text, "I92-CLOSE"))
        self.assertEqual(response.status_code, 202)
        closing = PilotWhatsAppIncoming.objects.get(
            normalized__data__provider_message_id="I92-CLOSE",
        )
        with patch("preconsultas.whatsapp.conversational_ai.interpret_answer", return_value=interpretation):
            whatsapp.drain(self.fake)

        closing.refresh_from_db()
        session.refresh_from_db()
        self.assertEqual(closing.state, "applied", msg={
            "reply": (closing.state, closing.semantic_attempts, closing.semantic_retry_at),
            "prior": list(PilotWhatsAppIncoming.objects.filter(invite=self.invite).order_by("pk").values_list(
                "pk", "state", "private_media__kind", "semantic_work__state")),
            "session": (session.current_question, session.question_state, session.documents),
        })
        self.assertEqual((session.current_question, session.question_state), ("P8", "awaiting_answer"))
        p8 = PilotWhatsAppOutbound.objects.filter(
            invite=self.invite, question_id="P8", state="accepted",
        ).latest("pk")
        self.assertIn("Recebi 4 anexos", p8.text)
        self.assertIn("processamento continua em segundo plano", p8.text)
        self.assertEqual(PilotConversationMedia.objects.filter(pk__in=[row.pk for row in media_rows],
                                                               state="download_pending").count(), 4)

        # A later P8 text is accepted while document workers are still active.
        self.answer(FIXTURE_ANSWERS["P8"][0], "I92-P8-DURING-OCR")
        session.refresh_from_db()
        self.assertEqual((session.current_question, session.question_state), ("P8", "awaiting_answer"))
        self.assertIn("P8", session.answers)
        self.assertFalse(PilotWhatsAppOutbound.objects.filter(
            invite=self.invite, question_id="P8", kind="question", state="pending",
        ).exists())

        # Model a slow OCR/restart, 429 semantic retry, and one partial failure.
        for index, media in enumerate(media_rows):
            incoming = media.incoming
            if index == 0:
                PilotConversationMedia.objects.filter(pk=media.pk).update(state="failed", failure_code="invalid_document")
                PilotWhatsAppIncoming.objects.filter(pk=incoming.pk).update(state="media_failed")
                continue
            PilotConversationMedia.objects.filter(pk=media.pk).update(state="succeeded")
            PilotWhatsAppIncoming.objects.filter(pk=incoming.pk).update(state="media_processed")
            PilotSemanticWork.objects.create(
                incoming=incoming, media=media, source_version=media.source_version,
                expected_revision=session.revision,
                state="processing" if index == 1 else "retrying",
                attempt_count=1, lease_until=timezone.now() - timedelta(seconds=1) if index == 1 else None,
                failure_code="" if index == 1 else "provider_rate_limited",
            )

        from .conversational_pipeline import recover_expired_leases
        self.assertEqual(recover_expired_leases(), 1)
        self.assertEqual(PilotSemanticWork.objects.filter(state="retrying").count(), 3)
        self.assertEqual(session.current_question, "P8")

        # Once each source is terminal, E3 reconciles the same session into P9.
        PilotSemanticWork.objects.filter(incoming__in=[row.incoming for row in media_rows[1:]]).update(
            state="no_fields", failure_code="",
        )
        resumed = interview.resume_after_document_processing(self.session_id, actor=self.reception_user)
        self.assertIsNotNone(resumed)
        session.refresh_from_db()
        self.assertEqual((session.state, session.current_question), ("awaiting_confirmation", "P9"))
        recap = PilotWhatsAppOutbound.objects.filter(
            invite=self.invite, question_id="P9", state="pending",
        ).latest("pk")
        self.assertIn("Documentos", recap.text)
        self.assertEqual(PilotWhatsAppIncoming.objects.filter(
            pk__in=[row.incoming_id for row in media_rows],
        ).count(), 4)

    def media_event(self, provider_id, media_kind, *, data=None, caption=None, timestamp=None,
                    filename=None, mime=None):
        if media_kind == "document":
            data = self.pdf if data is None else data
            descriptor = {"mimetype": mime or "application/pdf", "fileName": filename or "exame-ficticio.pdf",
                          "fileLength": len(data), "pageCount": 2, "caption": caption}
            message = {"documentMessage": descriptor}
        elif media_kind == "image":
            data = self.image if data is None else data
            descriptor = {"mimetype": mime or "image/png", "fileLength": len(data),
                          "width": 1200, "height": 400, "caption": caption}
            message = {"imageMessage": descriptor}
        elif media_kind == "audio":
            data = opus_ogg() if data is None else data
            descriptor = {"mimetype": mime or "audio/ogg; codecs=opus", "fileLength": len(data),
                          "seconds": 4, "ptt": True}
            message = {"audioMessage": descriptor}
        else:
            raise AssertionError("fixture modality is unsupported")
        return {
            "event": "messages.upsert", "instance": self.fake.config.instance,
            "data": {"key": {"id": provider_id, "fromMe": False,
                              "remoteJid": f"{self.invite.recipient}@s.whatsapp.net"},
                     "message": message,
                     "messageTimestamp": int((timestamp or timezone.now()).timestamp())},
        }, data

    def receive_media(self, provider_id, media_kind, **kwargs):
        payload, data = self.media_event(provider_id, media_kind, **kwargs)
        response = self.post(payload)
        incoming = PilotWhatsAppIncoming.objects.get(
            normalized__data__provider_message_id=provider_id,
        ) if response.status_code in {200, 202} else None
        return response, incoming, data

    def drain_document(self, media, content, *, pages=None, ocr_pages=()):
        self.fake.download_media.return_value = content
        self.assertTrue(conversation_media.drain_media(media_client=self.fake))
        media.refresh_from_db()
        self.assertEqual(media.state, "queued")
        result_pages = pages or [{"number": 1, "text": "Resultado de exame exclusivamente fictício.",
                                  "version": "a" * 64}]
        with patch("preconsultas.conversation_media.document_extraction.extract_pages",
                   return_value=(result_pages, list(ocr_pages))) as extract:
            self.assertTrue(conversation_media.drain_media(media_client=self.fake))
        extract.assert_called_once_with(content, media.mime_type, media.source_version)
        media.refresh_from_db()
        media.incoming.refresh_from_db()
        return media.attempts.get(capability="extract").result

    def test_pdf_is_received_idempotently_downloaded_privately_and_extracted_by_e7(self):
        response, incoming, content = self.receive_media(
            "I8C-PDF-001", "document", caption="Laudo fictício anexado.",
            filename="laudo-ficticio.pdf",
        )
        self.assertEqual(response.status_code, 202)
        media = PilotConversationMedia.objects.get(incoming=incoming)
        self.assertEqual((incoming.state, media.state, media.kind, media.mime_type),
                         ("media_pending", "download_pending", "pdf", "application/pdf"))
        self.assertTrue(media.encrypted_provider_message)
        self.assertNotIn("mediaKey", media.encrypted_provider_message)
        from .whatsapp_identity import decrypt_payload
        provider_message = decrypt_payload(media.encrypted_provider_message)
        self.assertEqual(provider_message["key"]["id"], "I8C-PDF-001")
        self.assertIn("documentMessage", provider_message["message"])
        self.assertLessEqual(media.provider_payload_expires_at - media.received_at,
                             timedelta(hours=24, seconds=2))
        channel_content = incoming.normalized["data"]["content"]
        self.assertEqual(channel_content["caption"], "Laudo fictício anexado.")
        self.assertEqual(channel_content["media"]["page_count"], 2)
        duplicate, same_incoming, _ = self.receive_media(
            "I8C-PDF-001", "document", caption="Laudo fictício anexado.",
            filename="laudo-ficticio.pdf",
        )
        self.assertEqual((duplicate.status_code, same_incoming.pk), (200, incoming.pk))
        self.assertEqual(PilotConversationMedia.objects.filter(incoming=incoming).count(), 1)
        self.fake.download_media.return_value = content
        result = self.drain_document(
            media, content,
            pages=[{"number": 1, "text": "DOCUMENTO FICTICIO PAGINA 1", "version": "a" * 64},
                   {"number": 2, "text": "DOCUMENTO FICTICIO PAGINA 2", "version": "b" * 64}],
        )
        self.assertEqual((media.state, media.incoming.state), ("succeeded", "media_processed"))
        media.refresh_from_db()
        self.assertEqual(media.encrypted_provider_message, "")
        self.assertIsNone(media.provider_payload_expires_at)
        self.assertEqual([page["number"] for page in result["result"]["data"]["pages"]], [1, 2])
        self.assertEqual(result["result"]["data"]["error_code"], None)
        stored = conversation_media.read_media_original(self.session_id, media.pk, actor=self.doctor_user)
        self.assertEqual(stored["content"], content)
        self.assertEqual((stored["filename"], stored["mime_type"]), ("laudo-ficticio.pdf", "application/pdf"))
        source = {"source_id": media.pk, "version": media.source_version, "kind": media.kind,
                  "media": {"reference": media.blob_ref, "mime_type": media.mime_type,
                            "filename": media.filename, "size_bytes": media.size_bytes}}
        self.assertEqual(conversation_media.resolve_ai_media(self.case.pk, source), content)
        with self.assertRaises(conversation_media.MediaInputError):
            conversation_media.resolve_ai_media(self.case.pk + 100_000, source)

    def test_old_media_without_original_provider_message_is_audited_and_releases_later_text(self):
        _, incoming, _ = self.receive_media("I8C-OLD-ENVELOPE", "audio")
        media = PilotConversationMedia.objects.get(incoming=incoming)
        # Simulate the old release, which retained only the provider message ID.
        PilotConversationMedia.objects.filter(pk=media.pk).update(
            encrypted_provider_message="", provider_payload_expires_at=None,
        )
        text_response = self.post(self.event("Consulta de rotina", "I8C-AFTER-OLD-AUDIO"))
        self.assertEqual(text_response.status_code, 202)
        whatsapp.drain(self.fake)
        later = PilotWhatsAppIncoming.objects.get(
            normalized__data__provider_message_id="I8C-AFTER-OLD-AUDIO",
        )
        self.assertEqual(later.state, "pending")

        self.assertFalse(conversation_media.drain_media(media_client=self.fake))
        media.refresh_from_db()
        incoming.refresh_from_db()
        attempt = media.attempts.get(capability="download")
        self.assertEqual((media.state, media.failure_code, incoming.state),
                         ("failed", "provider_message_unavailable", "media_failed"))
        self.assertEqual(attempt.result["error_code"], "provider_message_unavailable")
        self.assertFalse(self.fake.download_media.called)

        interpretation = Interpretation(
            "sufficient", {"reason": "Consulta de rotina"}, None, "controlled", "fixture-v1", 1,
            {"reason": [{"turn": "current", "quote": "Consulta de rotina"}]},
        )
        with patch("preconsultas.whatsapp.conversational_ai.interpret_answer", return_value=interpretation):
            whatsapp.drain(self.fake)
        later.refresh_from_db()
        session = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual((later.state, session.current_question), ("applied", "P2"))

    def test_expired_encrypted_provider_payload_is_cleared_without_deleting_media_audit(self):
        _, incoming, _ = self.receive_media("I8C-TTL-ENVELOPE", "audio")
        media = PilotConversationMedia.objects.get(incoming=incoming)
        PilotConversationMedia.objects.filter(pk=media.pk).update(
            provider_payload_expires_at=timezone.now() - timedelta(seconds=1),
        )
        self.assertEqual(conversation_media.expire_provider_media_payloads(), 1)
        media.refresh_from_db()
        self.assertEqual(media.encrypted_provider_message, "")
        self.assertEqual(media.incoming_id, incoming.pk)

    def test_reconcile_missing_provider_envelope_is_audited_and_idempotent(self):
        _, incoming, _ = self.receive_media("I8C-RECONCILE-ENVELOPE", "audio")
        media = PilotConversationMedia.objects.get(incoming=incoming)
        PilotConversationMediaAttempt.objects.create(
            media=media, number=1, capability="download", processor_id="evolution-api-media",
            processor_version="v2", request={"source_version": media.source_version},
            result={"status": "failed", "error_code": "provider_unavailable"},
            lease_until=timezone.now(), state="failed",
        )
        PilotConversationMedia.objects.filter(pk=media.pk).update(
            state="failed", failure_code="provider_unavailable",
            encrypted_provider_message="", provider_payload_expires_at=None,
        )
        PilotWhatsAppIncoming.objects.filter(pk=incoming.pk).update(state="media_failed")

        self.assertEqual(conversation_media.reconcile_missing_provider_messages(self.session_id), 1)
        self.assertEqual(conversation_media.reconcile_missing_provider_messages(self.session_id), 0)
        media.refresh_from_db()
        attempts = list(media.attempts.order_by("number").values_list("result__error_code", flat=True))
        self.assertEqual((media.failure_code, attempts),
                         ("provider_message_unavailable", ["provider_unavailable", "provider_message_unavailable"]))

    def test_image_and_jpeg_photo_reuse_e7_and_preserve_caption_and_dimensions(self):
        for provider_id, image, mime, caption in (
            ("I8C-PHOTO-PNG", self.image, "image/png", "Foto fictícia do documento."),
            ("I8C-PHOTO-JPEG", self.jpeg, "image/jpeg", "Fotografia fictícia do exame."),
            ("I8C-PHOTO-WEBP", self.webp, "image/webp", "Imagem fictícia em WebP."),
        ):
            with self.subTest(mime=mime):
                response, incoming, _ = self.receive_media(provider_id, "image", data=image, mime=mime,
                                                           caption=caption)
                self.assertEqual(response.status_code, 202)
                media = PilotConversationMedia.objects.get(incoming=incoming)
                self.assertEqual(media.metadata["caption"], caption)
                self.assertEqual((media.metadata["width"], media.metadata["height"]), (1200, 400))
                self.fake.download_media.return_value = image
                self.assertTrue(conversation_media.drain_media(media_client=self.fake))
                media.refresh_from_db()
                self.assertEqual((media.kind, media.mime_type, media.state), ("image", mime, "queued"))
                with patch("preconsultas.conversation_media.document_extraction.extract_pages",
                           return_value=([{"number": 1, "text": "TEXTO FICTICIO DE IMAGEM",
                                          "version": "c" * 64}], [1])) as extract:
                    self.assertTrue(conversation_media.drain_media(media_client=self.fake))
                extract.assert_called_once_with(image, mime, media.source_version)
                media.refresh_from_db()
                self.assertEqual((media.state, media.incoming.state), ("succeeded", "media_processed"))
                result = media.attempts.get(capability="extract").result["result"]["data"]
                self.assertEqual(result["pages"][0]["number"], 1)
                self.assertTrue(any("OCR local na página 1" in item for item in result["limitations"]))

    def test_scanned_pdf_keeps_page_level_ocr_provenance(self):
        response, incoming, content = self.receive_media("I8C-SCANNED-PDF", "document")
        self.assertEqual(response.status_code, 202)
        media = PilotConversationMedia.objects.get(incoming=incoming)
        result = self.drain_document(media, content,
                                     pages=[{"number": 1, "text": "TEXTO FICTICIO EXTRAIDO POR OCR",
                                             "version": "d" * 64}], ocr_pages=(1,))
        payload = result["result"]["data"]
        self.assertEqual(payload["pages"][0]["number"], 1)
        self.assertIn("OCR local na página 1.", payload["limitations"])

    def test_invalid_download_and_unreadable_document_keep_inbox_and_original_when_present(self):
        response, incoming, _ = self.receive_media("I8C-INVALID-PDF", "document")
        self.assertEqual(response.status_code, 202)
        media = PilotConversationMedia.objects.get(incoming=incoming)
        self.fake.download_media.return_value = b"not a PDF"
        self.assertTrue(conversation_media.drain_media(media_client=self.fake))
        media.refresh_from_db()
        incoming.refresh_from_db()
        self.assertEqual((media.state, media.failure_code, incoming.state),
                         ("failed", "invalid_document", "media_failed"))
        self.assertTrue(PilotWhatsAppIncoming.objects.filter(pk=incoming.pk).exists())

        response, unreadable_incoming, content = self.receive_media(
            "I8C-UNREADABLE-PDF", "document", timestamp=timezone.now() + timedelta(seconds=1),
        )
        self.assertEqual(response.status_code, 202)
        unreadable = PilotConversationMedia.objects.get(incoming=unreadable_incoming)
        self.fake.download_media.return_value = content
        self.assertTrue(conversation_media.drain_media(media_client=self.fake))
        from .document_extraction import DocumentError
        from .pilot_documents import _result
        with patch("preconsultas.conversation_media.document_extraction.extract_pages",
                   side_effect=DocumentError("processing_failed", "Conteúdo fictício ilegível.")):
            self.assertTrue(conversation_media.drain_media(media_client=self.fake))
        unreadable.refresh_from_db()
        unreadable.incoming.refresh_from_db()
        self.assertEqual((unreadable.state, unreadable.failure_code, unreadable.incoming.state),
                         ("failed", "processing_failed", "media_failed"))
        self.assertTrue(conversation_media.private_media_store.blob_path(unreadable.blob_ref).exists())
        self.assertEqual(unreadable.attempts.get(capability="extract").result["result"]["data"]["status"],
                         "failed")

    def test_oversize_declared_file_is_rejected_without_download(self):
        response, incoming, _ = self.receive_media(
            "I8C-OVERSIZE-PDF", "document", data=self.pdf,
        )
        self.assertEqual(response.status_code, 202)
        # The authenticated provider descriptor is independently bounded by I8A's 10 MiB policy.
        payload, _ = self.media_event("I8C-OVERSIZE-PDF-2", "document", data=self.pdf)
        payload["data"]["message"]["documentMessage"]["fileLength"] = 11 * 1024 * 1024
        response = self.post(payload)
        self.assertEqual(response.status_code, 202)
        rejected = PilotConversationMedia.objects.get(
            incoming__normalized__data__provider_message_id="I8C-OVERSIZE-PDF-2",
        )
        self.assertEqual((rejected.state, rejected.failure_code), ("rejected", "unsupported_media"))
        self.assertFalse(self.fake.download_media.called)

    def test_evolution_download_outage_retries_then_preserves_failed_inbox_event(self):
        response, incoming, _ = self.receive_media("I8C-DOWNLOAD-OUTAGE", "document")
        self.assertEqual(response.status_code, 202)
        media = PilotConversationMedia.objects.get(incoming=incoming)
        self.fake.download_media.side_effect = TransportError("provider_unavailable")
        for expected_state in ("download_pending", "download_pending", "failed"):
            PilotConversationMedia.objects.filter(pk=media.pk).update(available_at=timezone.now())
            self.assertTrue(conversation_media.drain_media(media_client=self.fake))
            media.refresh_from_db()
            self.assertEqual(media.state, expected_state)
        incoming.refresh_from_db()
        self.assertEqual((incoming.state, media.failure_code), ("media_failed", "provider_unavailable"))
        self.assertEqual(media.attempts.filter(capability="download").count(), 3)
        self.assertTrue(PilotWhatsAppIncoming.objects.filter(pk=incoming.pk).exists())

    def test_expired_final_worker_lease_marks_terminal_failure_and_releases_order(self):
        _, incoming, _ = self.receive_media("I8C-EXPIRED-LEASE", "document")
        media = PilotConversationMedia.objects.get(incoming=incoming)
        PilotConversationMedia.objects.filter(pk=media.pk).update(state="downloading")
        request = {"contract_version": "document.v1", "operation": "process.request",
                   "request_id": "i8c-expired-lease", "session_id": self.session_id,
                   "expected_revision": InterviewSession.objects.get(pk=self.session_id).revision,
                   "data": {}}
        for number in (1, 2):
            PilotConversationMediaAttempt.objects.create(
                media=media, number=number, capability="download", processor_id="evolution-api-media",
                processor_version="v2", request=request, result={"status": "failed"},
                result_version="a" * 64, state="retrying", lease_until=timezone.now() - timedelta(seconds=1),
            )
        last = PilotConversationMediaAttempt.objects.create(
            media=media, number=3, capability="download", processor_id="evolution-api-media",
            processor_version="v2", request=request, lease_until=timezone.now() - timedelta(seconds=1),
        )
        self.assertTrue(conversation_media.drain_media(media_client=self.fake))
        media.refresh_from_db()
        incoming.refresh_from_db()
        last.refresh_from_db()
        self.assertEqual((media.state, media.failure_code, incoming.state, last.state),
                         ("failed", "transient_failure", "media_failed", "failed"))

    def test_image_pdf_audio_and_text_events_remain_ordered_and_isolated(self):
        when = timezone.now()
        messages = (
            ("I8C-ORDER-PDF", "document", self.pdf),
            ("I8C-ORDER-IMAGE", "image", self.image),
            ("I8C-ORDER-AUDIO", "audio", opus_ogg()),
        )
        media_rows = []
        for index, (provider_id, kind, content) in enumerate(messages):
            response, incoming, _ = self.receive_media(provider_id, kind, data=content,
                                                       timestamp=when + timedelta(seconds=index))
            self.assertEqual(response.status_code, 202)
            media_rows.append(PilotConversationMedia.objects.get(incoming=incoming))
        text_response = self.post(self.event("Relato fictício em texto.", "I8C-ORDER-TEXT",
                                             timestamp=when + timedelta(seconds=3)))
        self.assertEqual(text_response.status_code, 202)
        whatsapp.drain(self.fake)
        text_incoming = PilotWhatsAppIncoming.objects.get(
            normalized__data__provider_message_id="I8C-ORDER-TEXT",
        )
        self.assertEqual(text_incoming.state, "pending")

        self.fake.download_media.side_effect = [self.pdf, self.image, opus_ogg()]
        interpretation = Interpretation(
            "sufficient", {"reason": "Relato fictício em texto."}, None,
            "controlled", "fixture-v1", 20,
            {"reason": [{"turn": "current", "quote": "Relato fictício em texto."}]},
        )
        with patch("preconsultas.conversation_media.document_extraction.extract_pages",
                   return_value=([{"number": 1, "text": "Conteúdo fictício extraído.",
                                  "version": "f" * 64}], [])):
            for _ in range(6):
                conversation_media.drain_media(media_client=self.fake, transcriber=ControlledTranscriber())
        self.assertEqual(list(PilotConversationMedia.objects.order_by("incoming_id").values_list("state", flat=True)),
                         ["succeeded", "succeeded", "succeeded"])
        with patch("preconsultas.whatsapp.conversational_ai.interpret_answer", return_value=interpretation):
            whatsapp.drain(self.fake)
        text_incoming.refresh_from_db()
        self.assertEqual(text_incoming.state, "applied")
        session = InterviewSession.objects.get(pk=self.session_id)
        self.assertEqual(session.current_question, "P2")

        other_patient = Patient.objects.create(name="Pessoa fictícia isolada I8C")
        other_case = Consultation.objects.create(
            slug="consulta-isolada-i8c", clinic=self.case.clinic, doctor=self.case.doctor,
            patient=other_patient, scheduled_for=timezone.now(), status=Consultation.STATUS_NOT_STARTED,
        )
        from . import interview
        other = interview.create_session(other_case.pk, actor=self.reception_user)
        with self.assertRaises(PermissionDenied):
            conversation_media.read_media_original(other.session_id, media_rows[0].pk, actor=self.doctor_user)

    def test_cancel_during_document_processing_preserves_original_and_blocks_result(self):
        response, incoming, content = self.receive_media("I8C-CANCEL-PDF", "document")
        self.assertEqual(response.status_code, 202)
        media = PilotConversationMedia.objects.get(incoming=incoming)
        self.fake.download_media.return_value = content
        self.assertTrue(conversation_media.drain_media(media_client=self.fake))

        def cancel_then_return(*_args):
            session = InterviewSession.objects.get(pk=self.session_id)
            whatsapp.cancel_interview_session(
                session.pk, actor=self.reception_user, expected_revision=session.revision,
                reason="Cancelamento fictício durante extração I8C.",
            )
            return ([{"number": 1, "text": "Texto que não deve ser aplicado.", "version": "e" * 64}], [])

        with patch("preconsultas.conversation_media.document_extraction.extract_pages", side_effect=cancel_then_return):
            self.assertTrue(conversation_media.drain_media(media_client=self.fake))
        media.refresh_from_db()
        media.incoming.refresh_from_db()
        self.assertEqual((media.state, media.incoming.state), ("failed", "stale"))
        self.assertEqual(media.attempts.get(capability="extract").result["result"]["data"]["status"], "failed")
        self.assertTrue(conversation_media.private_media_store.blob_path(media.blob_ref).exists())


def synthetic_image(format_name):
    image = Image.new("RGB", (640, 240), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((12, 12, 628, 228), outline="black", width=3)
    draw.text((32, 96), "EXAME FICTICIO", font=ImageFont.load_default(size=32), fill="black")
    result = BytesIO()
    image.save(result, format=format_name)
    return result.getvalue()

