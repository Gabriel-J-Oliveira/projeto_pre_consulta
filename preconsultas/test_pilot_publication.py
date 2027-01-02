"""E8 publication and medical-review acceptance tests; fictitious data only."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import os
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import close_old_connections
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from . import interview, pilot_documents, pilot_publication
from .consent import record_simulated_consent
from .models import (
    ConsentEvidence, Consultation, MedicalCorrection, PilotDocument, PilotPublication,
    PilotPublicationCandidate, PilotPublicationEvent,
)
from .state_engine import transition
from .test_interview import DemoActors, FIXTURE_ANSWERS
from .test_pilot_documents import text_pdf
from .document_extraction import DocumentError


class PublicationFixtures(DemoActors):
    def setUp(self):
        super().setUp()
        self.folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"PILOT_DOCUMENT_ROOT": self.folder}))
        self.start()

    def finish_interview(self):
        for number in range(1, 9):
            if self.current.question_id != f"P{number}":
                raise AssertionError(f"Esperava P{number}, recebeu {self.current.question_id}")
            self.operate("present")
            text, fields = FIXTURE_ANSWERS[f"P{number}"]
            if number == 7 and not PilotDocument.objects.filter(session_id=self.current.session_id).exists():
                fields = {"documents_decision": "none"}
            self.respond(text, fields=fields)
        self.operate("present")
        self.respond("Confirmo o encerramento.", recap_version=self.current.recap_version)
        self.finish_operational_consultation()

    def finish_operational_consultation(self):
        transition(self.case.pk, Consultation.STATUS_AWAITING_CONSENT, actor=self.reception_user)
        record_simulated_consent(self.case.pk, term_version="e8-fictitious-v1",
                                 manifestation=ConsentEvidence.ACCEPTED, actor=self.reception_user)
        transition(self.case.pk, Consultation.STATUS_IN_PROGRESS, actor=self.reception_user,
                   consent_version="e8-fictitious-v1")
        transition(self.case.pk, Consultation.STATUS_AWAITING_PATIENT, actor=self.reception_user)
        transition(self.case.pk, Consultation.STATUS_COMPLETED, actor=self.reception_user)

    def new_candidate(self):
        self.finish_interview()
        return pilot_publication.build_candidate(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
        )

    def publish(self, candidate, acknowledged=None):
        return pilot_publication.publish_candidate(
            self.current.session_id, candidate.pk, actor=self.doctor_user,
            expected_revision=self.current.revision, acknowledged_documents=acknowledged or [],
        )

    def add_pending_document_then_close(self):
        for number in range(1, 7):
            self.operate("present")
            text, fields = FIXTURE_ANSWERS[f"P{number}"]
            self.respond(text, fields=fields)
        self.operate("present")
        registered = pilot_documents.register_document(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
            upload=BytesIO(text_pdf()), filename="documento-ficticio.pdf", declared_type="application/pdf",
        )
        self.current = interview.progress(self.current.session_id, actor=self.doctor_user)
        doc = PilotDocument.objects.get(pk=registered["document_id"])
        version = doc.current_version
        attempt = pilot_documents._claim(version.pk)
        failed = pilot_documents._result(
            attempt.request, error=DocumentError("processing_failed", "Falha fictícia de extração."),
        )
        pilot_documents._complete(version.pk, attempt.pk, failed, False)
        self.current = interview.progress(self.current.session_id, actor=self.doctor_user)
        self.respond("Envio fictício concluído.", fields={"documents_decision": "finished"})
        self.operate("present")
        text, fields = FIXTURE_ANSWERS["P8"]
        self.respond(text, fields=fields)
        self.operate("present")
        self.respond("Confirmo o encerramento.", recap_version=self.current.recap_version)
        self.finish_operational_consultation()
        return version, attempt

    def complete_late_document(self, version):
        # A terminally failed source may be published only after explicit
        # acknowledgement. Later evidence is modeled as a separately versioned
        # replacement, which must invalidate the prior publication.
        new_version, new_attempt = self.start_late_document(version)
        result = pilot_documents._result(new_attempt.request, pages=[{
            "number": 1, "text": "EVIDÊNCIA DOCUMENTAL FICTÍCIA DIVERGENTE", "version": new_version.version,
        }])
        pilot_documents._complete(new_version.pk, new_attempt.pk, result, False)

    def start_late_document(self, version):
        replacement = pilot_documents.register_document(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
            upload=BytesIO(text_pdf(3)), filename="documento-ficticio-atualizado.pdf",
            declared_type="application/pdf", document_id=version.document_id,
        )
        from .models import PilotDocumentVersion
        new_version = PilotDocumentVersion.objects.get(document_id=version.document_id,
                                                       version=replacement["version"])
        new_attempt = pilot_documents._claim(new_version.pk)
        return new_version, new_attempt


class PilotPublicationTests(PublicationFixtures, TestCase):
    def test_publication_page_uses_clinical_labels_and_hides_technical_fingerprints(self):
        candidate = self.new_candidate()
        publication = self.publish(candidate)
        self.client.force_login(self.doctor_user)
        response = self.client.get(reverse("preconsultas:pilot_publication", args=[self.current.session_id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Motivo da consulta")
        self.assertContains(response, "Início e evolução")
        self.assertContains(response, "Versão vigente")
        self.assertEqual(response.content.count("Motivo fictício para a consulta.".encode()), 1)
        self.assertNotContains(response, candidate.version)
        self.assertNotContains(response, candidate.context_id)
        self.assertNotContains(response, "evento ")
        self.assertNotContains(response, "P1 · reason")

    def test_pub01_p9_alone_does_not_publish_and_gates_are_revalidated(self):
        self.finish_interview()
        with self.assertRaises(pilot_publication.PilotPublicationError):
            pilot_publication.read_publication(self.current.session_id, actor=self.doctor_user)
        self.client.force_login(self.doctor_user)
        self.assertEqual(self.client.get(reverse("preconsultas:detail", args=[self.case.slug])).status_code, 403)
        with self.assertRaises(pilot_publication.PilotPublicationError):
            pilot_publication.publish_candidate(
                self.current.session_id, 1, actor=self.doctor_user, expected_revision=self.current.revision,
                acknowledged_documents=[],
            )
        self.assertEqual(PilotPublication.objects.count(), 0)
        candidate = pilot_publication.build_candidate(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
        )
        self.assertEqual(PilotPublication.objects.count(), 0)
        publication = self.publish(candidate)
        self.assertEqual(publication.state, PilotPublication.CURRENT)
        self.case.refresh_from_db()
        self.assertEqual(self.case.status, Consultation.STATUS_READY)
        self.assertEqual(pilot_publication.read_publication(
            self.current.session_id, actor=self.doctor_user,
        )["publication"].pk, publication.pk)
        # The pre-AI ClinicalPublication path remains a separate gate.
        self.assertEqual(self.client.get(reverse("preconsultas:detail", args=[self.case.slug])).status_code, 403)

    def test_pub02_partial_requires_exact_current_document_acknowledgement(self):
        _version, attempt = self.add_pending_document_then_close()
        candidate = pilot_publication.build_candidate(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
        )
        gaps = candidate.gaps["failed_documents"]
        self.assertEqual(len(gaps), 1)
        with self.assertRaises(pilot_publication.PilotPublicationError):
            self.publish(candidate, [])
        publication = self.publish(candidate, gaps)
        self.assertTrue(publication.partial)
        self.assertEqual(publication.acknowledged_documents, gaps)

    def test_pub02_acknowledged_failed_document_remains_partial(self):
        _version, _attempt = self.add_pending_document_then_close()
        candidate = pilot_publication.build_candidate(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
        )
        self.assertEqual(candidate.gaps["failed_documents"][0]["status"], "failed")
        with self.assertRaises(pilot_publication.PilotPublicationError):
            self.publish(candidate, [])
        publication = self.publish(candidate, candidate.gaps["failed_documents"])
        self.assertTrue(publication.partial)

    def test_pub03_late_material_evidence_invalidates_and_requires_explicit_republication(self):
        version, _attempt = self.add_pending_document_then_close()
        candidate = pilot_publication.build_candidate(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
        )
        publication = self.publish(candidate, candidate.gaps["failed_documents"])
        self.complete_late_document(version)
        publication.refresh_from_db()
        self.assertEqual(publication.state, PilotPublication.REVALIDATION)
        with self.assertRaises(pilot_publication.PilotPublicationError):
            pilot_publication.read_publication(self.current.session_id, actor=self.doctor_user)
        workspace = pilot_publication.publication_workspace(self.current.session_id, actor=self.doctor_user)
        self.assertIsNone(workspace["publication"])
        self.assertTrue(PilotPublicationEvent.objects.filter(action="evidence_changed").exists())
        self.assertEqual(PilotPublicationEvent.objects.filter(action="evidence_changed").latest("pk").data[
            "data"]["change_type"], "added")
        self.assertEqual(self.current.state, "completed")
        newer = pilot_publication.build_candidate(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
        )
        republished = self.publish(newer)
        self.assertEqual(republished.revision, 2)

    def test_stale_read_and_review_commit_evidence_invalidation_before_rejecting(self):
        version, _attempt = self.add_pending_document_then_close()
        candidate = pilot_publication.build_candidate(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
        )
        publication = self.publish(candidate, candidate.gaps["failed_documents"])

        # Simulate an E7 result persisted by an older worker that did not call the E8 hook.
        attempt.refresh_from_db()
        attempt.state = "applied"
        attempt.result_version = "legacy-result-v1"
        attempt.result = {"data": {"pages": [{"number": 1, "text": "Resultado tardio fictício"}],
                                   "limitations": []}}
        attempt.save(update_fields=["state", "result_version", "result"])
        version.state = "succeeded"
        version.save(update_fields=["state"])

        with self.assertRaises(pilot_publication.PilotPublicationError):
            pilot_publication.read_publication(self.current.session_id, actor=self.doctor_user)
        publication.refresh_from_db()
        self.assertEqual(publication.state, PilotPublication.REVALIDATION)

        # Create another current version and verify a stale review action commits the same invalidation.
        candidate = pilot_publication.build_candidate(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
        )
        publication = self.publish(candidate)
        review = pilot_publication.review_action(
            self.current.session_id, publication.pk, actor=self.doctor_user,
            expected_revision=self.current.revision, publication_revision=publication.revision,
            expected_review_revision=0, action="start",
        )
        version.state = "failed"
        version.save(update_fields=["state"])
        with self.assertRaises(pilot_publication.PilotPublicationError):
            pilot_publication.review_action(
                self.current.session_id, publication.pk, actor=self.doctor_user,
                expected_revision=self.current.revision, publication_revision=publication.revision,
                expected_review_revision=review.revision, action="complete",
                acknowledged_documents=publication.acknowledged_documents,
            )
        publication.refresh_from_db()
        self.assertEqual(publication.state, PilotPublication.REVALIDATION)

    def test_pub04_republication_does_not_reverse_ready_operational_status(self):
        version, attempt = self.add_pending_document_then_close()
        candidate = pilot_publication.build_candidate(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
        )
        self.publish(candidate, candidate.gaps["failed_documents"])
        self.complete_late_document(version)
        newer = pilot_publication.build_candidate(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
        )
        self.publish(newer)
        self.case.refresh_from_db()
        self.assertEqual(self.case.status, Consultation.STATUS_READY)
        self.assertFalse(self.case.operational_events.filter(
            origin="pilot_publication", previous_status=Consultation.STATUS_READY,
            next_status=Consultation.STATUS_COMPLETED,
        ).exists())

    def test_pub05_review_is_bound_to_exact_publication_revision(self):
        version, _attempt = self.add_pending_document_then_close()
        first = pilot_publication.build_candidate(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
        )
        publication1 = self.publish(first, first.gaps["failed_documents"])
        review1 = pilot_publication.review_action(
            self.current.session_id, publication1.pk, actor=self.doctor_user,
            expected_revision=self.current.revision, publication_revision=publication1.revision,
            expected_review_revision=0, action="start",
        )
        review1 = pilot_publication.review_action(
            self.current.session_id, publication1.pk, actor=self.doctor_user,
            expected_revision=self.current.revision, publication_revision=publication1.revision,
            expected_review_revision=review1.revision, action="complete",
            acknowledged_documents=publication1.acknowledged_documents,
        )
        self.assertEqual(review1.state, "completed")
        # A late completion invalidates V1; V2 receives a fresh pending review.
        self.complete_late_document(version)
        second = pilot_publication.build_candidate(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
        )
        publication2 = self.publish(second)
        self.assertEqual(publication2.medical_review.state, "pending")
        self.assertNotEqual(publication1.medical_review.pk, publication2.medical_review.pk)
        with self.assertRaises(pilot_publication.PilotPublicationError):
            pilot_publication.review_action(
                self.current.session_id, publication1.pk, actor=self.doctor_user,
                expected_revision=self.current.revision, publication_revision=publication1.revision,
                expected_review_revision=review1.revision, action="complete",
            )

    def test_pub06_correction_is_append_only_and_does_not_change_published_source(self):
        candidate = self.new_candidate()
        publication = self.publish(candidate)
        review = pilot_publication.review_action(
            self.current.session_id, publication.pk, actor=self.doctor_user,
            expected_revision=self.current.revision, publication_revision=publication.revision,
            expected_review_revision=0, action="start",
        )
        answer = next(item for item in publication.content_snapshot["answers"] if item["question_id"] == "P1")
        original = answer["text"]
        review = pilot_publication.review_action(
            self.current.session_id, publication.pk, actor=self.doctor_user,
            expected_revision=self.current.revision, publication_revision=publication.revision,
            expected_review_revision=review.revision, action="correct",
            item_key="answer:P1", replacement="Correção fictícia do médico.", reason="Ajuste demonstrativo.",
        )
        self.assertEqual(MedicalCorrection.objects.get(review=review).previous_value, original)
        self.assertTrue(MedicalCorrection.objects.get(review=review).evidence_references)
        read = pilot_publication.read_publication(self.current.session_id, actor=self.doctor_user)
        self.assertEqual(next(item for item in read["publication"].content_snapshot["answers"]
                              if item["question_id"] == "P1")["text"], original)
        self.assertEqual(read["corrections"][0].replacement, "Correção fictícia do médico.")
        self.client.force_login(self.doctor_user)
        workspace = self.client.get(reverse("preconsultas:medical_workspace", args=[self.case.slug]))
        self.assertEqual(workspace.status_code, 200)
        self.assertContains(workspace, "Atividade da revisão")
        self.assertContains(workspace, "Revisão médica iniciada")
        self.assertContains(workspace, "Correções médicas registradas")
        self.assertContains(workspace, "Correção fictícia do médico.")
        self.assertContains(workspace, "Ajuste demonstrativo.")

    def test_withdrawal_removes_current_read_and_preserves_auditable_history(self):
        candidate = self.new_candidate()
        publication = self.publish(candidate)
        withdrawn = pilot_publication.withdraw_publication(
            self.current.session_id, publication.pk, actor=self.doctor_user,
            expected_revision=self.current.revision, expected_publication_revision=publication.revision,
            reason="Retirada fictícia para teste.",
        )
        self.assertEqual(withdrawn.state, PilotPublication.WITHDRAWN)
        self.assertEqual(PilotPublication.objects.count(), 1)
        with self.assertRaises(pilot_publication.PilotPublicationError):
            pilot_publication.read_publication(self.current.session_id, actor=self.doctor_user)
        self.assertEqual(len(pilot_publication.history_metadata(self.current.session_id, actor=self.doctor_user)), 1)

    def test_doc07_keeps_report_and_document_as_distinct_sources_for_comparison(self):
        version, _attempt = self.add_pending_document_then_close()
        self.complete_late_document(version)
        candidate = pilot_publication.build_candidate(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
        )
        self.assertEqual(candidate.content["answers"][0]["text"], "Sim, aceito.")
        document = candidate.content["documents"][0]
        self.assertIn("EVIDÊNCIA DOCUMENTAL FICTÍCIA DIVERGENTE", document["pages"][0]["text"])
        self.assertEqual(candidate.content["comparisons"][0]["assessment"], "requires_medical_comparison")

    def test_auth01_reception_cannot_read_or_mutate_clinical_publication(self):
        candidate = self.new_candidate()
        with self.assertRaises(PermissionDenied):
            pilot_publication.read_publication(self.current.session_id, actor=self.reception_user)
        with self.assertRaises(PermissionDenied):
            pilot_publication.publish_candidate(self.current.session_id, candidate.pk, actor=self.reception_user,
                                                expected_revision=self.current.revision,
                                                acknowledged_documents=[])

    def test_auth02_staff_superuser_without_doctor_link_has_no_clinical_access(self):
        candidate = self.new_candidate()
        with self.assertRaises(PermissionDenied):
            pilot_publication.build_candidate(self.current.session_id, actor=self.admin_user,
                                              expected_revision=self.current.revision)
        self.assertEqual(PilotPublicationCandidate.objects.filter(pk=candidate.pk).count(), 1)

    def test_auth03_inactive_doctor_is_denied_at_action_time(self):
        candidate = self.new_candidate()
        self.doctor_user.is_active = False
        self.doctor_user.save(update_fields=["is_active"])
        with self.assertRaises(PermissionDenied):
            pilot_publication.publish_candidate(self.current.session_id, candidate.pk,
                                                actor=self.doctor_user,
                                                expected_revision=self.current.revision,
                                                acknowledged_documents=[])
        self.assertEqual(PilotPublication.objects.count(), 0)

    def test_auth03_revoked_clinic_link_is_rechecked_before_mutation(self):
        candidate = self.new_candidate()
        self.doctor.clinics.remove(self.clinic)
        with self.assertRaises(PermissionDenied):
            pilot_publication.publish_candidate(
                self.current.session_id, candidate.pk, actor=self.doctor_user,
                expected_revision=self.current.revision, acknowledged_documents=[],
            )
        self.assertEqual(PilotPublication.objects.count(), 0)

    def test_detail_route_is_login_protected_csrf_post_only_and_scoped(self):
        self.finish_interview()
        url = reverse("preconsultas:pilot_publication", args=[self.current.session_id])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.reception_user)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.doctor_user)
        page = self.client.get(url)
        self.assertEqual(page.status_code, 200)
        action = reverse("preconsultas:pilot_publication_action", args=[self.current.session_id, "build"])
        self.assertEqual(self.client.get(action).status_code, 405)
        self.client.logout()
        csrf_client = self.client_class(enforce_csrf_checks=True)
        csrf_client.force_login(self.doctor_user)
        self.assertEqual(csrf_client.post(action, {"expected_revision": self.current.revision}).status_code, 403)
        page = csrf_client.get(url)
        import re
        token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.content.decode()).group(1)
        response = csrf_client.post(action, {"expected_revision": self.current.revision,
                                             "csrfmiddlewaretoken": token})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(PilotPublicationCandidate.objects.filter(session_id=self.current.session_id).count(), 1)


@skipUnlessDBFeature("has_select_for_update")
class PilotPublicationConcurrencyTests(PublicationFixtures, TransactionTestCase):
    reset_sequences = True

    def _race(self, function, barrier):
        close_old_connections()
        try:
            barrier.wait(timeout=10)
            return function()
        except Exception as error:
            return error
        finally:
            close_old_connections()

    def test_pub08_two_concurrent_publications_produce_one_current_version(self):
        candidate = self.new_candidate()
        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(self._race, lambda: pilot_publication.publish_candidate(
                self.current.session_id, candidate.pk,
                actor=get_user_model().objects.get(pk=self.doctor_user.pk),
                expected_revision=self.current.revision, acknowledged_documents=[]), barrier)
                for _ in range(2)]
        results = [future.result(timeout=30) for future in futures]
        self.assertEqual(PilotPublication.objects.filter(session_id=self.current.session_id,
                                                         state=PilotPublication.CURRENT).count(), 1)
        self.assertEqual(sum(not isinstance(result, Exception) for result in results), 1)

    def test_pub07_late_document_result_racing_publication_never_leaves_obsolete_current_readable(self):
        version, attempt = self.add_pending_document_then_close()
        replacement, replacement_attempt = self.start_late_document(version)
        candidate = pilot_publication.build_candidate(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
        )
        barrier = Barrier(2)

        def publish():
            actor = get_user_model().objects.get(pk=self.doctor_user.pk)
            return pilot_publication.publish_candidate(
                self.current.session_id, candidate.pk, actor=actor,
                expected_revision=self.current.revision,
                acknowledged_documents=(candidate.gaps["pending_documents"]
                                        + candidate.gaps["failed_documents"]),
            )

        def finish_document():
            result = pilot_documents._result(replacement_attempt.request, pages=[{
                "number": 1, "text": "RESULTADO FICTÍCIO TARDIO", "version": replacement.version,
            }])
            return pilot_documents._complete(replacement.pk, replacement_attempt.pk, result, False)

        with ThreadPoolExecutor(max_workers=2) as pool:
            left = pool.submit(self._race, publish, barrier)
            right = pool.submit(self._race, finish_document, barrier)
            results = [left.result(timeout=30), right.result(timeout=30)]
        self.assertTrue(any(not isinstance(result, Exception) for result in results))
        self.assertFalse(PilotPublication.objects.filter(
            session_id=self.current.session_id, state=PilotPublication.CURRENT,
        ).exists())
        with self.assertRaises((PermissionDenied, pilot_publication.PilotPublicationError)):
            pilot_publication.read_publication(self.current.session_id, actor=self.doctor_user)

    def test_pub07_late_document_result_racing_review_completion_never_keeps_v1_current(self):
        version, attempt = self.add_pending_document_then_close()
        replacement, replacement_attempt = self.start_late_document(version)
        candidate = pilot_publication.build_candidate(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
        )
        publication = pilot_publication.publish_candidate(
            self.current.session_id, candidate.pk, actor=self.doctor_user,
            expected_revision=self.current.revision,
            acknowledged_documents=(candidate.gaps["pending_documents"]
                                    + candidate.gaps["failed_documents"]),
        )
        review = pilot_publication.review_action(
            self.current.session_id, publication.pk, actor=self.doctor_user,
            expected_revision=self.current.revision, publication_revision=publication.revision,
            expected_review_revision=0, action="start",
        )
        barrier = Barrier(2)

        def complete_review():
            actor = get_user_model().objects.get(pk=self.doctor_user.pk)
            return pilot_publication.review_action(
                self.current.session_id, publication.pk, actor=actor,
                expected_revision=self.current.revision, publication_revision=publication.revision,
                expected_review_revision=review.revision, action="complete",
                acknowledged_documents=publication.acknowledged_documents,
            )

        def finish_document():
            result = pilot_documents._result(replacement_attempt.request, pages=[{
                "number": 1, "text": "RESULTADO FICTÍCIO TARDIO", "version": replacement.version,
            }])
            return pilot_documents._complete(replacement.pk, replacement_attempt.pk, result, False)

        with ThreadPoolExecutor(max_workers=2) as pool:
            left = pool.submit(self._race, complete_review, barrier)
            right = pool.submit(self._race, finish_document, barrier)
            results = [left.result(timeout=30), right.result(timeout=30)]
        self.assertTrue(any(not isinstance(result, Exception) for result in results))
        publication.refresh_from_db()
        self.assertNotEqual(publication.state, PilotPublication.CURRENT)
        self.assertFalse(PilotPublication.objects.filter(
            session_id=self.current.session_id, state=PilotPublication.CURRENT,
        ).exists())
        with self.assertRaises((PermissionDenied, pilot_publication.PilotPublicationError)):
            pilot_publication.read_publication(self.current.session_id, actor=self.doctor_user)
