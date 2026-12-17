"""Fictional-data authorization and rendering tests for Aurora medical I3."""
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.test import TestCase
from django.urls import reverse

from . import interview, medical_workspace
from .models import (
    Clinic, Doctor, InterviewSession, InterviewEvent, PilotPublicationCandidate,
    PilotWhatsAppDeliveryAttempt, PilotWhatsAppInvite, PilotWhatsAppOutbound,
    PilotWhatsAppOperationalEvent,
)
from .test_interview import DemoActors, FIXTURE_ANSWERS
from .interview_progress import project_interview_progress
from .aurora_services import serialize_appointment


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
        self.assertContains(response, "Campos estruturados a partir das respostas e documentos")
        self.assertEqual(PilotPublicationCandidate.objects.count(), 0)

    def test_facts_link_to_their_own_committed_response(self):
        self.solve()
        self.solve()
        response = self.client.get(self.url())
        facts = response.context["structured_facts"]
        self.assertEqual({fact["question_id"] for fact in facts}, {"P1", "P2"})
        for fact in facts:
            self.assertEqual(fact["source_text"], FIXTURE_ANSWERS[fact["question_id"]][0])
            self.assertIsNotNone(fact["source_at"])
        self.assertContains(response, "Ver fonte")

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
        self.assertContains(response, "1 de 8 concluídas")
        self.assertContains(response, "Etapa atual P2")
        self.assertContains(response, "12,5% concluído")

    def test_ready_legacy_consultation_without_session_enters_astra_empty_workspace(self):
        ready_case = type(self.case).objects.create(
            slug="demo-pronta-sem-entrevista",
            patient=self.case.patient,
            doctor=self.case.doctor,
            clinic=self.case.clinic,
            scheduled_for=self.case.scheduled_for,
            status=self.case.STATUS_READY,
            legacy_demo=True,
        )

        dashboard = self.client.get(reverse("preconsultas:dashboard"))
        workspace_url = reverse("preconsultas:medical_workspace", args=[ready_case.slug])
        self.assertContains(dashboard, workspace_url)

        workspace = self.client.get(workspace_url)
        self.assertEqual(workspace.status_code, 200)
        self.assertContains(workspace, "Pré-consulta ainda não iniciada")
        self.assertContains(workspace, "Aguardando aceite do paciente")
        self.assertContains(workspace, "Nenhuma resposta, mensagem ou documento é exibido")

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
        self.assertContains(response, "Resumo preliminar")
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
        self.assertEqual(second_data["progress"], 12.5)
        self.assertEqual(second_data["current_stage"], "P2")
        self.assertEqual((second_data["completed_count"], second_data["pending_count"]), (1, 7))

    def test_service_rechecks_doctor_clinic_membership(self):
        self.assertEqual(medical_workspace.consultation_workspace(
            self.case.slug, actor=self.doctor_user,
        )["consultation"].pk, self.case.pk)
        self.doctor.clinics.remove(self.clinic)
        with self.assertRaises(PermissionDenied):
            medical_workspace.consultation_workspace(self.case.slug, actor=self.doctor_user)

    def test_progress_separates_current_stage_from_resolved_answers_for_all_projections(self):
        self.solve()
        state = InterviewSession.objects.get(pk=self.current.session_id)
        progress = project_interview_progress(state)
        self.assertEqual(progress["current_stage"], "P2")
        self.assertEqual(progress["completed_stages"], ["P1"])
        self.assertEqual(progress["pending_stages"], [f"P{i}" for i in range(2, 9)])
        self.assertEqual(progress["percent"], 12.5)
        serialized = serialize_appointment(self.case)
        self.assertEqual((serialized["current_stage"], serialized["completed_stages"],
                          serialized["pending_stages"], serialized["progress"]),
                         ("P2", 1, 7, 12.5))

    def test_timeline_includes_each_unvalidated_partial_and_ambiguous_attempt_without_consolidating_it(self):
        self.solve()
        self.operate("present")
        first_text = "Não consigo precisar se começou antes ou depois, talvez."
        result = interview.evaluate_response(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
            question_id="P2", source_text=first_text,
        )
        self.current = result.progress
        timeline = medical_workspace.consultation_workspace(self.case.slug, actor=self.doctor_user)["timeline"]
        patient_items = [item for item in timeline if item["direction"] == "patient"]
        self.assertIn(first_text, [item["text"] for item in patient_items])
        pending = next(item for item in patient_items if item["text"] == first_text)
        self.assertFalse(pending["validated"])
        self.assertEqual(pending["source"], "Resposta ainda não interpretada")
        self.assertNotIn("Como evoluiu", {item["label"] for item in patient_items})
        rows = {row["question_id"]: row for row in
                medical_workspace.consultation_workspace(self.case.slug, actor=self.doctor_user)["questions"]}
        self.assertEqual(rows["P2"]["outcome"], "pending")
        self.assertEqual(rows["P2"]["fields"], [])

        self.clarify("accepted")
        second_text = "Talvez, não consigo dizer."
        result = interview.evaluate_response(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
            question_id="P2", source_text=second_text,
        )
        self.current = result.progress
        timeline = medical_workspace.consultation_workspace(self.case.slug, actor=self.doctor_user)["timeline"]
        attempts = [item for item in timeline if item["direction"] == "patient"]
        self.assertIn(first_text, [item["text"] for item in attempts])
        self.assertIn(second_text, [item["text"] for item in attempts])

        self.clarify("accepted")
        partial_text = "Começou ontem."
        result = interview.evaluate_response(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
            question_id="P2", source_text=partial_text,
        )
        self.current = result.progress
        timeline = medical_workspace.consultation_workspace(self.case.slug, actor=self.doctor_user)["timeline"]
        attempts = [item for item in timeline if item["direction"] == "patient"]
        self.assertIn(partial_text, [item["text"] for item in attempts])
        partial = next(item for item in attempts if item["text"] == partial_text)
        self.assertFalse(partial["validated"])
        self.assertEqual(partial["source"], "Resposta parcial")
        self.assertEqual(partial["proposed_fields"], [{"label": "Quando começou", "value": "ontem"}])
        rows = {row["question_id"]: row for row in
                medical_workspace.consultation_workspace(self.case.slug, actor=self.doctor_user)["questions"]}
        self.assertEqual(rows["P2"]["outcome"], "pending")
        self.assertEqual(rows["P2"]["fields"], [])
        self.assertTrue(all(item["at"] <= later["at"] for item, later in zip(timeline, timeline[1:])))

    def test_timeline_deduplicates_only_evaluation_linked_to_applied_response(self):
        evaluated_revision = self.current.revision + 1
        evaluated = InterviewEvent.objects.create(
            session_id=self.current.session_id, revision=evaluated_revision, kind="response_evaluated",
            question_id="P2", data={"source_text": "Começou ontem.", "classification": "partial",
                                     "fields": {"onset": "ontem"}},
        )
        InterviewEvent.objects.create(
            session_id=self.current.session_id, revision=evaluated_revision + 1, kind="response", question_id="P2",
            data={"source_text": "Começou ontem.", "outcome": "answered", "fields": {"onset": "ontem"},
                  "previous_reference": {"source_id": evaluated.pk}},
        )
        timeline = medical_workspace.consultation_workspace(self.case.slug, actor=self.doctor_user)["timeline"]
        patient_items = [item for item in timeline if item["direction"] == "patient"]
        self.assertEqual([item["text"] for item in patient_items].count("Começou ontem."), 1)
        self.assertTrue(next(item for item in patient_items if item["text"] == "Começou ontem.")["validated"])

    def test_timeline_marks_authenticated_interaction_after_uncertain_outbound_without_claiming_delivery(self):
        self.operate("present")
        invite = PilotWhatsAppInvite.objects.create(
            session_id=self.current.session_id, operator=self.reception_user, instance="demo-e4",
            recipient="15555550100", reply_code="ABCDEF123456", expected_revision=self.current.revision,
        )
        outbound = PilotWhatsAppOutbound.objects.create(
            invite=invite, idempotency_key="medical-workspace-test-outbound", revision=self.current.revision,
            question_id="P1", kind="question", text="Pergunta fictícia de teste.", state="uncertain",
        )
        PilotWhatsAppOperationalEvent.objects.create(
            consultation=self.case, outbound=outbound, kind="outbound_response_observed",
        )
        PilotWhatsAppDeliveryAttempt.objects.create(
            outbound=outbound, attempt_number=1, state="uncertain", stage="send",
        )
        timeline = medical_workspace.consultation_workspace(self.case.slug, actor=self.doctor_user)["timeline"]
        message = next(item for item in timeline if item.get("interaction_observed"))
        self.assertEqual(message["source"], "Resultado de envio incerto; interação posterior autenticada observada")
        self.assertNotIn("entregue", message["source"].casefold())
        self.assertEqual(message["attempts"][0]["label"], "Resultado incerto")

    def test_progress_does_not_count_current_question_or_unaccepted_answer(self):
        progress = project_interview_progress(InterviewSession.objects.get(pk=self.current.session_id))
        self.assertEqual((progress["completed_count"], progress["current_stage"], progress["percent"]),
                         (0, "P1", 0))
        waiting_case = type(self.case).objects.create(
            slug="aguardando-progresso-i31", patient=self.case.patient, doctor=self.doctor,
            clinic=self.clinic, scheduled_for=self.case.scheduled_for, status=self.case.status,
        )
        waiting_session = interview.create_session(waiting_case.pk, actor=self.reception_user)
        waiting_projection = project_interview_progress(
            InterviewSession.objects.get(pk=waiting_session.session_id),
        )
        self.assertEqual(waiting_projection["percent"], 0)
        self.assertIsNone(waiting_projection["current_stage"])
