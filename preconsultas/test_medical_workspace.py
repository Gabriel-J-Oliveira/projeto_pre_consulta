"""Fictional-data authorization and rendering tests for Aurora medical I3."""
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.test import TestCase
from django.urls import reverse

from . import interview, medical_workspace
from .models import Clinic, Doctor, InterviewSession, PilotPublicationCandidate
from .test_interview import DemoActors, FIXTURE_ANSWERS


class MedicalWorkspaceTests(DemoActors, TestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.doctor_user)
        self.start()

    def url(self):
        return reverse("preconsultas:medical_workspace", args=[self.case.slug])

    def test_assigned_doctor_sees_live_preliminary_interview_and_provenance(self):
        self.solve()
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Resumo preliminar")
        self.assertContains(response, "Preliminar")
        self.assertContains(response, FIXTURE_ANSWERS["P1"][0])
        self.assertContains(response, "Motivo fictício")
        self.assertContains(response, "Resposta registrada na entrevista")
        self.assertContains(response, "Esta entrevista ainda está em andamento")
        self.assertNotContains(response, "Informações ainda ausentes")
        self.assertContains(response, "Estruturado")
        self.assertEqual(PilotPublicationCandidate.objects.count(), 0)

    def test_unasked_future_questions_are_not_presented_as_missing_answers(self):
        self.solve()  # P1 is answered; P2-P9 have not been asked yet.
        workspace = medical_workspace.consultation_workspace(self.case.slug, actor=self.doctor_user)
        self.assertEqual(workspace["missing_items"], [])

    def test_doctor_dashboard_links_to_workspace_and_shows_interview_progress(self):
        self.solve()
        response = self.client.get(reverse("preconsultas:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("preconsultas:medical_workspace", args=[self.case.slug]))
        self.assertContains(response, "Entrevista em andamento")
        self.assertContains(response, "12%")

    def test_only_explicitly_partial_answer_lists_missing_fields(self):
        self.solve()  # P1
        self.operate("present")
        for _ in range(2):
            self.clarify("reserve")
            self.clarify("accepted")
        self.clarify("decision")
        self.respond("Começou há três dias.", outcome="partial", fields={"onset": "há três dias"})
        workspace = medical_workspace.consultation_workspace(self.case.slug, actor=self.doctor_user)
        self.assertTrue(workspace["missing_items"])
        self.assertTrue(all("P3" not in item and "P9" not in item for item in workspace["missing_items"]))
        self.assertTrue(any("evolução" in item.casefold() for item in workspace["missing_items"]))

    def test_p9_does_not_publish_automatically_and_e8_link_is_available(self):
        for number in range(1, 9):
            if self.current.question_id != f"P{number}":
                self.fail(f"Esperava P{number} na fixture fictícia")
            self.solve()
        self.operate("present")
        self.respond("Confirmo o encerramento.", recap_version=self.current.recap_version)
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "O P9 não publica nem libera o conteúdo automaticamente")
        self.assertContains(response, reverse("preconsultas:pilot_publication", args=[self.current.session_id]))
        self.assertEqual(PilotPublicationCandidate.objects.count(), 0)

    def test_unaccepted_interview_does_not_render_clinical_content(self):
        self.client.logout()
        waiting_case = type(self.case).objects.create(
            slug="aguardando-aceite-i3", patient=self.case.patient, doctor=self.doctor,
            clinic=self.clinic, scheduled_for=self.case.scheduled_for,
            status=self.case.status,
        )
        session = interview.create_session(waiting_case.pk, actor=self.reception_user)
        response = self.client.get(reverse("preconsultas:medical_workspace", args=[waiting_case.slug]))
        self.assertEqual(response.status_code, 302)
        self.client.force_login(self.doctor_user)
        response = self.client.get(reverse("preconsultas:medical_workspace", args=[waiting_case.slug]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Aguardando aceite do paciente")
        self.assertNotContains(response, "Motivo fictício")
        self.assertEqual(InterviewSession.objects.get(pk=session.session_id).answers, {})

    def test_other_doctor_and_reception_cannot_open_clinical_workspace(self):
        external_clinic = Clinic.objects.create(name="Clínica externa fictícia")
        other_user = get_user_model().objects.create_user(username="medico-i3-externo")
        other_doctor = Doctor.objects.create(name="Médico externo fictício", user=other_user)
        other_doctor.clinics.add(external_clinic)
        self.client.force_login(other_user)
        self.assertEqual(self.client.get(self.url()).status_code, 403)
        self.client.force_login(self.reception_user)
        self.assertEqual(self.client.get(self.url()).status_code, 403)

    def test_anonymous_doctor_route_redirects_to_login(self):
        self.client.logout()
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.url)

    def test_status_poll_is_private_sanitized_and_tracks_new_answer(self):
        route = reverse("preconsultas:medical_workspace_status", args=[self.case.slug])
        first = self.client.get(route)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first["Cache-Control"], "no-store, private")
        first_data = first.json()
        self.assertNotIn("answers", first_data)
        self.assertNotIn("text", first_data)
        self.solve()
        second_data = self.client.get(route).json()
        self.assertNotEqual(first_data["version"], second_data["version"])
        self.assertEqual(second_data["progress"], 12)

    def test_service_rechecks_doctor_clinic_membership(self):
        self.assertEqual(medical_workspace.consultation_workspace(
            self.case.slug, actor=self.doctor_user,
        )["consultation"].pk, self.case.pk)
        self.doctor.clinics.remove(self.clinic)
        with self.assertRaises(PermissionDenied):
            medical_workspace.consultation_workspace(self.case.slug, actor=self.doctor_user)
