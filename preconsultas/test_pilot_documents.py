"""E7 scenarios. All document bytes are produced from fictitious text."""
from base64 import b64decode
from datetime import timedelta
from importlib.util import find_spec
from io import BytesIO
import os
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory
from unittest.mock import patch
from unittest import skipUnless

from django.core.exceptions import PermissionDenied
from django.test import TestCase

from . import interview, pilot_documents as documents
from .document_extraction import DocumentError, media_type
from .models import InterviewSession, PilotDocument, PilotDocumentVersion
from .test_interview import DemoActors

FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")

# One blank page protected with the test password "senha-ficticia".
PROTECTED_PDF = b64decode(
    "JVBERi0xLjMKJeLjz9MKMSAwIG9iago8PAovUHJvZHVjZXIgPDU0ZjNkZTdjOTc+Cj4+CmVuZG9iagoyIDAgb2JqCjw8Ci9UeXBlIC9Q"
    "YWdlcwovQ291bnQgMQovS2lkcyBbIDQgMCBSIF0KPj4KZW5kb2JqCjMgMCBvYmoKPDwKL1R5cGUgL0NhdGFsb2cKL1BhZ2VzIDIgMCBS"
    "Cj4+CmVuZG9iago0IDAgb2JqCjw8Ci9UeXBlIC9QYWdlCi9SZXNvdXJjZXMgPDwKPj4KL01lZGlhQm94IFsgMC4wIDAuMCA4MCA4MCBd"
    "Ci9QYXJlbnQgMiAwIFIKPj4KZW5kb2JqCjUgMCBvYmoKPDwKL1YgMQovUiAyCi9MZW5ndGggNDAKL1AgNDI5NDk2NzI5MgovRmlsdGVy"
    "IC9TdGFuZGFyZAovTyA8YTRiNzMzNTUyZGU0YmU0NGU1YzNlZDZkMTYxN2I1ZTgzYjRiMTM4MDBkMzk5ODIxMmNmNjM4ZjEzYzNkYjEw"
    "Zj4KL1UgPDBmOGQ1MzEzYmQ0YmZlZDM5ZmVhMGFjZmY1ZDAyOTgzOTJiMDM1NjFmNDdkYTI4Yjc4MTAzNDEwYWVlM2UzYjY+Cj4+CmVu"
    "ZG9iagp4cmVmCjAgNgowMDAwMDAwMDAwIDY1NTM1IGYgCjAwMDAwMDAwMTUgMDAwMDAgbiAKMDAwMDAwMDA1OSAwMDAwMCBuIAowMDAw"
    "MDAwMTE4IDAwMDAwIG4gCjAwMDAwMDAxNjcgMDAwMDAgbiAKMDAwMDAwMDI1OSAwMDAwMCBuIAp0cmFpbGVyCjw8Ci9TaXplIDYKL1Jv"
    "b3QgMyAwIFIKL0luZm8gMSAwIFIKL0lEIFsgPGM3ZjEwZTNiMzljZjQ5YjNhOTVlNWE0NDdhYTcyYzAyPiA8YzdmMTBlM2IzOWNmNDli"
    "M2E5NWU1YTQ0N2FhNzJjMDI+IF0KL0VuY3J5cHQgNSAwIFIKPj4Kc3RhcnR4cmVmCjQ3MwolJUVPRgo="
)


def text_pdf(page_count=1):
    """Build a minimal, multi-page PDF without a PDF writer dependency."""
    kids = " ".join(f"{4 + index * 2} 0 R" for index in range(page_count))
    items = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {page_count} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for index in range(page_count):
        stream = f"BT /F1 22 Tf 30 150 Td (DOCUMENTO FICTICIO PAGINA {index + 1}) Tj ET".encode()
        items.extend([
            (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 200] "
             f"/Resources << /Font << /F1 3 0 R >> >> /Contents {5 + index * 2} 0 R >>").encode(),
            f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream",
        ])
    output = b"%PDF-1.4\n"
    offsets = []
    for number, item in enumerate(items, 1):
        offsets.append(len(output))
        output += f"{number} 0 obj\n".encode() + item + b"\nendobj\n"
    xref = len(output)
    output += f"xref\n0 {len(items) + 1}\n0000000000 65535 f \n".encode()
    output += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    return output + f"trailer\n<< /Root 1 0 R /Size {len(items) + 1} >>\nstartxref\n{xref}\n%%EOF\n".encode()


def raster(format_name, *, blank=False):
    from PIL import Image, ImageDraw, ImageFont

    canvas = Image.new("RGB", (1200, 400), "white")
    if not blank:
        font = ImageFont.truetype(FONT, 66)
        ImageDraw.Draw(canvas).text((60, 130), "DOCUMENTO FICTÍCIO", fill="black", font=font)
    stream = BytesIO()
    canvas.save(stream, format=format_name)
    return stream.getvalue()


class DocumentFixtures(DemoActors):
    def setUp(self):
        super().setUp()
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"PILOT_DOCUMENT_ROOT": str(self.folder)}))
        self.start()
        for _ in range(6):
            self.solve()
        self.operate("present")
        self.assertEqual(self.current.question_id, "P7")

    def refresh(self):
        self.current = interview.progress(self.current.session_id, actor=self.doctor_user)

    def register(self, data=None, filename="ficticio.pdf", mime="application/pdf", document_id=None):
        result = documents.register_document(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
            upload=BytesIO(text_pdf() if data is None else data), filename=filename, declared_type=mime,
            document_id=document_id,
        )
        self.refresh()
        return result["document_id"]

    def read(self, pk, actor=None):
        return documents.read_document(self.current.session_id, pk, actor=actor or self.doctor_user)


class PilotDocumentTests(DocumentFixtures, TestCase):
    def test_mime_mismatch_oversize_and_unauthorized_are_rejected_before_queueing(self):
        with self.assertRaisesRegex(DocumentError, "Tipo declarado"):
            self.register(mime="image/png")
        with self.assertRaisesRegex(DocumentError, "10 MiB"):
            media_type(b"0" * (10 * 1024 * 1024 + 1))
        with self.assertRaises(PermissionDenied):
            documents.register_document(
                self.current.session_id, actor=self.reception_user, expected_revision=self.current.revision,
                upload=BytesIO(text_pdf()), filename="ficticio.pdf", declared_type="application/pdf",
            )
        self.assertFalse(PilotDocument.objects.exists())
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_replacement_discards_old_attempt_as_current_and_reuses_identical_version(self):
        pk = self.register()
        old = PilotDocument.objects.get(pk=pk).current_version
        claimed = documents._claim(old.pk)
        with patch.object(documents, "extract_pages", return_value=(
            [{"number": 1, "text": "DOCUMENTO FICTICIO", "version": "a" * 64}], [],
        )):
            result, transient = documents._extract(claimed.request)
        self.register(text_pdf(2), document_id=pk)
        revision = self.current.revision
        self.register(text_pdf(2), document_id=pk)
        self.assertEqual(self.current.revision, revision)
        documents._complete(old.pk, claimed.pk, result, transient)
        claimed.refresh_from_db()
        self.assertEqual(claimed.state, "superseded")
        self.assertEqual(self.read(pk)["status"], "queued")
        self.assertIsNone(self.read(pk)["result"])
        self.assertEqual(PilotDocumentVersion.objects.filter(document_id=pk).count(), 2)
        self.assertEqual(len(list(self.folder.iterdir())), 2)

    def test_transient_failure_retries_at_most_twice_and_preserves_results(self):
        pk = self.register()
        version = PilotDocument.objects.get(pk=pk).current_version
        error = DocumentError("provider_unavailable", "Extrator em teste indisponível.", transient=True)
        with patch.object(documents, "extract_pages", side_effect=error):
            for expected in ("queued", "queued", "failed"):
                documents.drain()
                self.assertEqual(self.read(pk)["status"], expected)
                PilotDocumentVersion.objects.filter(pk=version.pk).update(available_at=documents.timezone.now())
        self.assertEqual(list(version.attempts.order_by("number").values_list("state", flat=True)),
                         ["retrying", "retrying", "applied"])
        documents.drain()
        self.assertEqual(version.attempts.count(), 3)

    def test_interrupted_attempt_is_retried_and_a_late_result_cannot_apply(self):
        pk = self.register()
        version = PilotDocument.objects.get(pk=pk).current_version
        attempt = documents._claim(version.pk)
        self.assertIsNone(documents._claim(version.pk))
        attempt.lease_until = documents.timezone.now() - timedelta(seconds=1)
        attempt.save(update_fields=["lease_until"])
        documents.drain()
        with patch.object(documents, "extract_pages", return_value=(
            [{"number": 1, "text": "DOCUMENTO FICTICIO", "version": "a" * 64}], [],
        )):
            result, transient = documents._extract(attempt.request)
        documents._complete(version.pk, attempt.pk, result, transient)
        attempt.refresh_from_db()
        self.assertEqual(attempt.state, "retrying")
        self.assertEqual(attempt.result["data"]["error_code"], "transient_failure")
        self.assertEqual(self.read(pk)["status"], "queued")
        self.assertTrue(version.attempts.filter(number=1).exists())
        self.assertEqual(PilotDocumentVersion.objects.filter(document_id=pk).count(), 1)

    def test_blob_changes_and_revoked_access_never_extract(self):
        first = self.register()
        version = PilotDocument.objects.get(pk=first).current_version
        (self.folder / version.blob_ref).write_bytes(text_pdf(2))
        with patch.object(documents, "extract_pages") as extractor:
            documents.drain()
            self.assertEqual(self.read(first)["result"]["data"]["error_code"], "invalid_provenance")
            self.refresh()
            second = self.register()
            self.doctor.clinics.clear()
            documents.drain()
        extractor.assert_not_called()
        with self.assertRaises(PermissionDenied):
            self.read(second)
        latest = PilotDocument.objects.get(pk=second).current_version.attempts.get()
        self.assertEqual(latest.result["data"]["error_code"], "unauthorized")


@skipUnless(FONT.is_file() and find_spec("PIL")
            and all(which(name) for name in ("pdfinfo", "pdftotext", "pdftoppm", "tesseract", "prlimit")),
            "requer ferramentas do contêiner E7")
class PilotDocumentExtractionTests(DocumentFixtures, TestCase):
    def test_text_pdf_and_raster_formats_preserve_page_provenance(self):
        answers_before = self.snapshot()["answers"]
        fixtures = (
            (text_pdf(2), "textual.pdf", "application/pdf", 2, False),
            (raster("PDF"), "digitalizado.pdf", "application/pdf", 1, True),
            (raster("JPEG"), "ficticio.jpg", "image/jpeg", 1, True),
            (raster("PNG"), "ficticio.png", "image/png", 1, True),
        )
        for data, filename, mime, pages, ocr in fixtures:
            with self.subTest(filename=filename):
                pk = self.register(data, filename, mime)
                documents.drain()
                self.refresh()
                status = self.read(pk)
                self.assertEqual(status["status"], "succeeded")
                self.assertEqual(status["result"]["data"]["document_id"], pk)
                result = status["result"]["data"]
                self.assertEqual(result["version"], status["version"])
                self.assertEqual([page["number"] for page in result["pages"]], list(range(1, pages + 1)))
                self.assertTrue(all("DOCUMENTO" in page["text"] for page in result["pages"]))
                self.assertEqual(bool(result["limitations"]), ocr)
                self.assertTrue(status["result_version"])
                self.assertEqual(self.snapshot()["answers"], answers_before)
        with self.assertRaises(PermissionDenied):
            self.read(pk, actor=self.reception_user)

    def test_invalid_protected_oversize_and_blank_files_have_no_accepted_pages(self):
        for data, name, mime, code, explanation in (
            (b"%PDF-1.4\nincompleto", "invalido.pdf", "application/pdf", "malformed_document", "ler"),
            (PROTECTED_PDF, "protegido.pdf", "application/pdf", "malformed_document", "senha"),
            (text_pdf(51), "paginas.pdf", "application/pdf", "size_limit", "50 páginas"),
            (raster("PNG", blank=True), "vazio.png", "image/png", "processing_failed", "legível"),
        ):
            with self.subTest(filename=name):
                pk = self.register(data, name, mime)
                documents.drain()
                self.refresh()
                result = self.read(pk)["result"]["data"]
                self.assertEqual(result["error_code"], code)
                self.assertIn(explanation, result["limitations"][0])
                self.assertEqual(result["pages"], [])

    def test_actual_result_after_close_does_not_change_confirmed_snapshot(self):
        pk = self.register()
        self.respond("Terminei de enviar.", fields={"documents_decision": "finished"})
        self.solve()
        self.operate("present")
        self.respond("Confirmo o encerramento.", recap_version=self.current.recap_version)
        before = self.snapshot()
        revision = self.current.revision
        documents.drain()
        self.refresh()
        self.assertEqual(self.current.state, "completed")
        self.assertEqual(self.current.revision, revision)
        self.assertEqual(self.read(pk)["status"], "succeeded")
        self.assertEqual(self.snapshot(), before)
        session = InterviewSession.objects.get(pk=self.current.session_id)
        self.assertIsNone(session.events.get(kind="document_processed").revision)
