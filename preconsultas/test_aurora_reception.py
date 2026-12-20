import json
from datetime import timedelta
from unittest.mock import call, patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from . import interview
from .models import (
    Clinic, Consultation, Doctor, OperationalEvent, Patient, PatientClinic,
    AuroraAppointmentSubmission, InterviewEvent, InterviewSession,
    PilotConversationalAISessionGateEvent, PilotWhatsAppOutbound,
    PilotWhatsAppIncoming, PilotWhatsAppTestContactAuthorization, PilotWhatsAppInvite,
    ReceptionActivity, ReceptionProfile, SourceItem,
)


class AuroraReceptionApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.clinic = Clinic.objects.create(name="Unidade Aurora Fictícia")
        cls.other_clinic = Clinic.objects.create(name="Unidade Externa Fictícia")
        cls.doctor = Doctor.objects.create(name="Dra. Helena Fictícia", display_registration="CRM fictício")
        cls.doctor.clinics.add(cls.clinic)
        cls.other_doctor = Doctor.objects.create(name="Dr. Pedro Fictício", display_registration="CRM fictício 2")
        cls.other_doctor.clinics.add(cls.other_clinic)
        cls.reception_user = user_model.objects.create_user("recepcao-aurora-test")
        cls.profile = ReceptionProfile.objects.create(user=cls.reception_user)
        cls.profile.clinics.add(cls.clinic)
        cls.doctor_user = user_model.objects.create_user("medico-aurora-test")
        cls.doctor.user = cls.doctor_user
        cls.doctor.save(update_fields=["user"])
        cls.admin_user = user_model.objects.create_user("admin-aurora-test", is_staff=True, is_superuser=True)
        cls.patient = Patient.objects.create(name="Paciente Aurora Fictício", phone="5511999000101")
        PatientClinic.objects.create(patient=cls.patient, clinic=cls.clinic, created_by=cls.reception_user)
        cls.external_patient = Patient.objects.create(name="Paciente Restrito Fictício", phone="5511999000102")
        PatientClinic.objects.create(patient=cls.external_patient, clinic=cls.other_clinic)
        cls.consultation = Consultation.objects.create(
            slug="aurora-fixture-consulta", patient=cls.patient, clinic=cls.clinic, doctor=cls.doctor,
            scheduled_for=timezone.now() + timedelta(days=3), status=Consultation.STATUS_NOT_STARTED,
        )
        cls.external_consultation = Consultation.objects.create(
            slug="aurora-fixture-externa", patient=cls.external_patient, clinic=cls.other_clinic,
            doctor=cls.other_doctor, scheduled_for=timezone.now() + timedelta(days=4),
            status=Consultation.STATUS_NOT_STARTED,
        )
        SourceItem.objects.create(
            consultation=cls.consultation, source_key="aurora-clinical-fixture", kind=SourceItem.KIND_MESSAGE,
            author=SourceItem.AUTHOR_PATIENT, sent_at=timezone.now(), body="Conteúdo clínico fictício reservado.",
        )

    def setUp(self):
        self.client.force_login(self.reception_user)

    def post_json(self, route, payload, args=None):
        if route == "recepcao:aurora_appointment_save" and not payload.get("id"):
            payload.setdefault("idempotency_key", str(uuid4()))
        return self.client.post(reverse(route, args=args or []), data=json.dumps(payload),
                                content_type="application/json")

    def test_reception_screen_and_api_require_login(self):
        self.client.logout()
        response = self.client.get(reverse("recepcao:aurora"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.url)
        response = self.client.get(reverse("aurora-home"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.url)
        response = self.client.get(reverse("recepcao:aurora_patients"))
        self.assertEqual(response.status_code, 302)

    def test_only_reception_profile_can_open_reception_workspace(self):
        self.client.force_login(self.doctor_user)
        self.assertEqual(self.client.get(reverse("recepcao:aurora")).status_code, 403)
        self.client.force_login(self.admin_user)
        self.assertEqual(self.client.get(reverse("recepcao:aurora")).status_code, 403)

    def test_aurora_page_uses_original_astra_shell_and_live_adapter(self):
        response = self.client.get(reverse("aurora-home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Central da recepção")
        # Navigation and operational rows are supplied by the live Astra adapter.
        self.assertContains(response, 'id="schedule"')
        self.assertContains(response, 'id="aurora-live"')
        self.assertContains(response, "aurora_astra_reception.js")
        self.assertContains(response, 'data-api="/recepcao/api/"')
        self.assertNotContains(response, "Dados fictícios · Agendamentos simulados")
        self.assertEqual(self.client.get(reverse("recepcao:aurora")).status_code, 302)
        self.assertEqual(self.client.get("/recepcao/").status_code, 302)
        self.assertEqual(self.client.get("/recepcao/pre-consultas/").status_code, 302)

    def test_groq_contact_policy_ui_is_operator_only_homologation_and_append_only(self):
        from .models import (PilotConversationalAIDemoContactPolicyEvent,
                             PilotWhatsAppTestContactAuthorization, PilotWhatsAppInvite)
        from .whatsapp_evolution import EvolutionConfig

        session = InterviewSession.objects.create(
            consultation=self.consultation, script={}, state="awaiting_acceptance",
            current_question="P0", question_state="awaiting_response",
        )
        instance = "fictional-aurora-policy"
        PilotWhatsAppInvite.objects.create(
            session=session, operator=self.reception_user, instance=instance,
            recipient=self.patient.phone, reply_code="POLICYTEST01", expected_revision=session.revision,
            state="pending",
        )
        PilotWhatsAppTestContactAuthorization.objects.create(
            consultation=self.consultation, patient=self.patient, clinic=self.clinic,
            instance=instance, authorized_by=self.reception_user, participant_authorized=True,
        )
        flags = {"PRECONSULTA_DEPLOYMENT_ENV": "homologation",
                 "PRECONSULTA_AI_DEMO_CONTACT_POLICY_UI_ENABLED": "true",
                 "PRECONSULTA_AI_DEMO_POLICY_OPERATOR": self.admin_user.get_username()}
        with patch.dict("os.environ", flags), patch.object(
                EvolutionConfig, "load", return_value=EvolutionConfig(instance, "a" * 64, "b" * 64)):
            self.client.force_login(self.admin_user)
            page = self.client.get(reverse("aurora-ai-demo-contact-policy"))
            self.assertEqual(page.status_code, 200)
            self.assertContains(page, "Contatos fictícios para demonstração")
            listed = self.client.get(reverse("recepcao:aurora_ai_demo_contact_policy"))
            self.assertEqual(listed.status_code, 200)
            self.assertEqual(len(listed.json()["eligible"]), 1)
            self.assertNotContains(listed, self.patient.phone)
            saved = self.client.post(reverse("recepcao:aurora_ai_demo_contact_policy_save"),
                                     data=json.dumps({
                                         "patient_id": self.patient.pk, "clinic_id": self.clinic.pk,
                                         "enabled": True, "reason": "Cadastro fictício controlado para o teste.",
                                         "fictitious_data_confirmed": True,
                                     }), content_type="application/json")
            self.assertEqual(saved.status_code, 200, saved.content)
            event = PilotConversationalAIDemoContactPolicyEvent.objects.get()
            self.assertTrue(event.enabled)
            self.assertTrue(event.fictitious_data_confirmed)
            self.assertEqual(event.operator_id, self.admin_user.pk)
            self.assertNotIn(self.patient.phone, event.contact_fingerprint)
            self.assertEqual(self.client.get(reverse("aurora-home")).status_code, 302)

            self.client.force_login(self.reception_user)
            self.assertEqual(self.client.get(reverse("aurora-ai-demo-contact-policy")).status_code, 403)
            self.assertEqual(self.client.get(reverse("recepcao:aurora_ai_demo_contact_policy")).status_code, 404)
        with patch.dict("os.environ", {**flags, "PRECONSULTA_DEPLOYMENT_ENV": "production"}):
            self.client.force_login(self.admin_user)
            self.assertEqual(self.client.get(reverse("aurora-ai-demo-contact-policy")).status_code, 403)

    def test_test_automation_checkbox_is_rendered_only_in_explicit_homologation(self):
        with patch.dict("os.environ", {"PILOT_WA_TEST_AUTOMATION_ENABLED": "true",
                                        "PRECONSULTA_DEPLOYMENT_ENV": "homologation"}):
            enabled = self.client.get(reverse("aurora-home"))
        self.assertContains(enabled, 'data-wa-test-automation="true"')
        with patch.dict("os.environ", {"PILOT_WA_TEST_AUTOMATION_ENABLED": "true",
                                        "PRECONSULTA_DEPLOYMENT_ENV": "production"}):
            disabled = self.client.get(reverse("aurora-home"))
        self.assertContains(disabled, 'data-wa-test-automation="false"')

    def test_clinic_scope_filters_patients_and_appointments(self):
        patients = self.client.get(reverse("recepcao:aurora_patients")).json()["patients"]
        self.assertEqual([row["id"] for row in patients], [self.patient.pk])
        appointments = self.client.get(reverse("recepcao:aurora_appointments")).json()["appointments"]
        self.assertEqual([row["id"] for row in appointments], [self.consultation.pk])
        denied = self.client.get(reverse("recepcao:aurora_patient_detail", args=[self.external_patient.pk]))
        self.assertEqual(denied.status_code, 404)

    def test_appointment_requires_doctor_link_to_that_same_clinic(self):
        self.profile.clinics.add(self.other_clinic)
        mismatched = Consultation.objects.create(
            slug="aurora-fixture-medico-clinica-divergente", patient=self.patient,
            clinic=self.clinic, doctor=self.other_doctor,
            scheduled_for=timezone.now() + timedelta(days=5),
            status=Consultation.STATUS_NOT_STARTED,
        )
        response = self.client.get(reverse("recepcao:aurora_appointments"))
        ids = {row["id"] for row in response.json()["appointments"]}
        self.assertIn(self.consultation.pk, ids)
        self.assertNotIn(mismatched.pk, ids)

    def test_reference_endpoint_returns_only_clinics_and_compatible_doctors(self):
        data = self.client.get(reverse("recepcao:aurora_reference"))
        self.assertEqual(data.status_code, 200)
        payload = data.json()
        self.assertEqual([row["id"] for row in payload["clinics"]], [self.clinic.pk])
        self.assertEqual([row["id"] for row in payload["doctors"]], [self.doctor.pk])
        self.assertEqual(payload["doctors"][0]["clinic_ids"], [self.clinic.pk])

    def test_patient_directory_can_create_and_edit_without_consultation(self):
        response = self.post_json("recepcao:aurora_patient_save", {
            "name": "Pessoa Nova Fictícia", "phone": "(11) 99900-0103", "clinic_id": self.clinic.pk,
        })
        self.assertEqual(response.status_code, 201, response.content)
        patient_id = response.json()["patient"]["id"]
        self.assertTrue(Patient.objects.filter(pk=patient_id).exists())
        self.assertFalse(Consultation.objects.filter(patient_id=patient_id).exists())
        self.assertTrue(PatientClinic.objects.filter(patient_id=patient_id, clinic=self.clinic).exists())
        self.assertEqual(Patient.objects.get(pk=patient_id).phone, "5511999000103")
        edit = self.post_json("recepcao:aurora_patient_save", {
            "id": patient_id, "name": "Pessoa Atualizada Fictícia", "phone": "5511999000104",
            "clinic_id": self.clinic.pk,
        })
        self.assertEqual(edit.status_code, 200, edit.content)
        patient = Patient.objects.get(pk=patient_id)
        self.assertEqual(patient.name, "Pessoa Atualizada Fictícia")
        self.assertFalse(Consultation.objects.filter(patient=patient).exists())

    def test_duplicate_requires_explicit_reuse_or_new_record(self):
        payload = {"name": "  PACIENTE  AURORA FICTÍCIO ", "phone": "+55 (11) 99900-0101",
                   "clinic_id": self.clinic.pk}
        missing_choice = self.post_json("recepcao:aurora_patient_save", payload)
        self.assertEqual(missing_choice.status_code, 400)
        self.assertEqual(Patient.objects.count(), 2)
        reused = self.post_json("recepcao:aurora_patient_save", {**payload, "duplicate_choice": str(self.patient.pk)})
        self.assertEqual(reused.status_code, 200, reused.content)
        self.assertEqual(Patient.objects.count(), 2)
        separate = self.post_json("recepcao:aurora_patient_save", {**payload, "duplicate_choice": "new"})
        self.assertEqual(separate.status_code, 201, separate.content)
        self.assertEqual(Patient.objects.count(), 3)

    def test_matching_phone_alone_does_not_reuse(self):
        response = self.post_json("recepcao:aurora_patient_save", {
            "name": "Nome Completamente Diferente", "phone": self.patient.phone,
            "clinic_id": self.clinic.pk,
        })
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(Patient.objects.count(), 3)

    def test_duplicate_match_normalizes_legacy_formatted_phone(self):
        formatted = Patient.objects.create(
            name="Paciente Formato Aurora", phone="+55 (11) 98888-4321",
        )
        PatientClinic.objects.create(patient=formatted, clinic=self.clinic)
        appointment = Consultation.objects.create(
            slug="aurora-fixture-telefone-formatado", patient=formatted,
            clinic=self.clinic, doctor=self.doctor,
            scheduled_for=timezone.now() + timedelta(days=5),
            status=Consultation.STATUS_NOT_STARTED,
        )
        directory = self.client.get(reverse("recepcao:aurora_patients"), {"q": "11988884321"})
        self.assertIn(formatted.pk, {row["id"] for row in directory.json()["patients"]})
        queue = self.client.get(reverse("recepcao:aurora_appointments"), {"q": "11988884321"})
        self.assertIn(appointment.pk, {row["id"] for row in queue.json()["appointments"]})
        payload = {"name": " paciente formato aurora ", "phone": "5511988884321",
                   "clinic_id": self.clinic.pk}
        missing_choice = self.post_json("recepcao:aurora_patient_save", payload)
        self.assertEqual(missing_choice.status_code, 400)
        selected = self.post_json("recepcao:aurora_patient_save", {
            **payload, "duplicate_choice": str(formatted.pk),
        })
        self.assertEqual(selected.status_code, 200, selected.content)
        self.assertEqual(selected.json()["patient"]["id"], formatted.pk)

    def test_forged_cross_clinic_patient_or_clinic_is_rejected(self):
        before = (Patient.objects.count(), Consultation.objects.count())
        response = self.post_json("recepcao:aurora_appointment_save", {
            "patient_id": self.external_patient.pk, "clinic_id": self.clinic.pk,
            "doctor_id": self.doctor.pk, "date": (timezone.localdate()+timedelta(days=7)).isoformat(),
            "time": "14:00", "duration_minutes": 30,
        })
        self.assertEqual(response.status_code, 403)
        response = self.post_json("recepcao:aurora_appointment_save", {
            "patient_id": self.patient.pk, "clinic_id": self.other_clinic.pk,
            "doctor_id": self.other_doctor.pk, "date": (timezone.localdate()+timedelta(days=7)).isoformat(),
            "time": "14:00", "duration_minutes": 30,
        })
        self.assertEqual(response.status_code, 403)
        self.assertEqual((Patient.objects.count(), Consultation.objects.count()), before)

    def test_appointment_creation_uses_existing_patient_and_does_not_send_whatsapp(self):
        count = Consultation.objects.count()
        response = self.post_json("recepcao:aurora_appointment_save", {
            "patient_id": self.patient.pk, "clinic_id": self.clinic.pk, "doctor_id": self.doctor.pk,
            "date": (timezone.localdate()+timedelta(days=8)).isoformat(), "time": "14:00",
            "duration_minutes": 30, "appointment_type": "Retorno",
        })
        self.assertEqual(response.status_code, 201, response.content)
        appointment = Consultation.objects.get(pk=response.json()["appointment"]["id"])
        self.assertEqual(appointment.patient_id, self.patient.pk)
        self.assertEqual(Consultation.objects.count(), count+1)
        self.assertFalse(InterviewSession.objects.filter(consultation=appointment).exists())
        self.assertTrue(OperationalEvent.objects.filter(consultation=appointment).exists())

    def test_new_appointment_requires_idempotency_key(self):
        before = Consultation.objects.count()
        payload = {
            "patient_id": self.patient.pk, "clinic_id": self.clinic.pk, "doctor_id": self.doctor.pk,
            "date": (timezone.localdate()+timedelta(days=10)).isoformat(), "time": "14:00",
            "duration_minutes": 30,
        }
        response = self.client.post(reverse("recepcao:aurora_appointment_save"),
                                   data=json.dumps(payload), content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Consultation.objects.count(), before)

    def test_new_patient_and_appointment_are_atomic(self):
        response = self.post_json("recepcao:aurora_appointment_save", {
            "patient_name": "Atendimento Novo Fictício", "phone": "5511999000105",
            "clinic_id": self.clinic.pk, "doctor_id": self.doctor.pk,
            "date": (timezone.localdate()+timedelta(days=9)).isoformat(), "time": "15:30",
            "duration_minutes": 30,
        })
        self.assertEqual(response.status_code, 201, response.content)
        appointment = Consultation.objects.get(pk=response.json()["appointment"]["id"])
        self.assertEqual(appointment.patient.name, "Atendimento Novo Fictício")
        self.assertTrue(PatientClinic.objects.filter(patient=appointment.patient, clinic=self.clinic).exists())

    def test_appointment_does_not_start_whatsapp_without_explicit_test_opt_in(self):
        payload = {
            "patient_id": self.patient.pk, "clinic_id": self.clinic.pk, "doctor_id": self.doctor.pk,
            "date": (timezone.localdate()+timedelta(days=10)).isoformat(), "time": "14:00",
            "duration_minutes": 30, "appointment_type": "Consulta clínica",
        }
        with patch.dict("os.environ", {"PILOT_WA_TEST_AUTOMATION_ENABLED": "false",
                                        "PRECONSULTA_DEPLOYMENT_ENV": "homologation"}), \
             patch("preconsultas.whatsapp.start_from_consultation") as start:
            response = self.post_json("recepcao:aurora_appointment_save", payload)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertFalse(response.json()["whatsapp_invitation_requested"])
        self.assertFalse(PilotWhatsAppTestContactAuthorization.objects.exists())
        self.assertFalse(InterviewSession.objects.filter(consultation_id=response.json()["appointment"]["id"]).exists())
        start.assert_not_called()

    def test_homologation_opt_in_queues_one_idempotent_invitation_after_commit(self):
        payload = {
            "patient_id": self.patient.pk, "clinic_id": self.clinic.pk, "doctor_id": self.doctor.pk,
            "date": (timezone.localdate()+timedelta(days=11)).isoformat(), "time": "14:00",
            "duration_minutes": 30, "appointment_type": "Consulta clínica",
            "test_contact_authorized": True, "idempotency_key": str(uuid4()),
        }
        with patch.dict("os.environ", {"PILOT_WA_TEST_AUTOMATION_ENABLED": "true",
                                        "PRECONSULTA_DEPLOYMENT_ENV": "homologation"}), \
             patch("preconsultas.whatsapp_evolution.EvolutionConfig.load",
                   return_value=type("Config", (), {"instance": "piloto-ficticio"})()), \
             patch("preconsultas.aurora_services._enqueue_whatsapp_invite") as enqueue:
            with self.captureOnCommitCallbacks(execute=True):
                first = self.post_json("recepcao:aurora_appointment_save", payload)
                second = self.post_json("recepcao:aurora_appointment_save", payload)
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(second.status_code, 201, second.content)
        self.assertEqual(first.json()["appointment"]["id"], second.json()["appointment"]["id"])
        self.assertTrue(first.json()["whatsapp_invitation_requested"])
        self.assertEqual(AuroraAppointmentSubmission.objects.count(), 1)
        self.assertEqual(Consultation.objects.count(), 3)
        authorization = PilotWhatsAppTestContactAuthorization.objects.get()
        self.assertEqual(authorization.patient_id, self.patient.pk)
        self.assertEqual(authorization.clinic_id, self.clinic.pk)
        self.assertEqual(authorization.authorized_by_id, self.reception_user.pk)
        self.assertEqual(InterviewSession.objects.filter(consultation_id=first.json()["appointment"]["id"]).count(), 1)
        invite = PilotWhatsAppInvite.objects.get(session__consultation_id=first.json()["appointment"]["id"])
        self.assertEqual(invite.state, "pending")
        self.assertEqual(enqueue.call_args_list, [call(invite.pk), call(invite.pk)])
        self.assertEqual(enqueue.call_count, 2)
        self.assertEqual(AuroraAppointmentSubmission.objects.get().invite_id, invite.pk)
        invite.state = "accepted"
        invite.save(update_fields=["state"])
        with self.captureOnCommitCallbacks(execute=True):
            third = self.post_json("recepcao:aurora_appointment_save", payload)
        self.assertEqual(third.status_code, 201, third.content)
        self.assertEqual(enqueue.call_count, 2)
        self.assertEqual(InterviewSession.objects.filter(consultation_id=invite.session.consultation_id).count(), 1)
        self.assertEqual(PilotWhatsAppInvite.objects.filter(session__consultation_id=invite.session.consultation_id).count(), 1)

    def test_homologation_opt_in_is_closed_in_production(self):
        before = (Patient.objects.count(), Consultation.objects.count())
        with patch.dict("os.environ", {"PILOT_WA_TEST_AUTOMATION_ENABLED": "true",
                                        "PRECONSULTA_DEPLOYMENT_ENV": "production"}):
            response = self.post_json("recepcao:aurora_appointment_save", {
                "patient_name": "Pessoa Fictícia Segura", "phone": "5511999000111",
                "clinic_id": self.clinic.pk, "doctor_id": self.doctor.pk,
                "date": (timezone.localdate()+timedelta(days=12)).isoformat(), "time": "14:00",
                "duration_minutes": 30, "test_contact_authorized": True,
            })
        self.assertEqual(response.status_code, 400)
        self.assertEqual((Patient.objects.count(), Consultation.objects.count()), before)
        self.assertFalse(PilotWhatsAppTestContactAuthorization.objects.exists())

    def test_automatic_test_invitation_cannot_be_triggered_by_rescheduling(self):
        with patch.dict("os.environ", {"PILOT_WA_TEST_AUTOMATION_ENABLED": "true",
                                        "PRECONSULTA_DEPLOYMENT_ENV": "homologation"}), \
             patch("preconsultas.whatsapp.start_from_consultation") as start:
            response = self.post_json("recepcao:aurora_appointment_save", {
                "id": self.consultation.pk, "patient_id": self.patient.pk,
                "clinic_id": self.clinic.pk, "doctor_id": self.doctor.pk,
                "date": (timezone.localdate()+timedelta(days=13)).isoformat(), "time": "16:30",
                "duration_minutes": 30, "test_contact_authorized": True,
            })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(PilotWhatsAppTestContactAuthorization.objects.exists())
        start.assert_not_called()

    def test_overlapping_appointment_is_rejected_by_server(self):
        target = self.consultation.scheduled_for + timedelta(minutes=10)
        response = self.post_json("recepcao:aurora_appointment_save", {
            "patient_id": self.patient.pk, "clinic_id": self.clinic.pk, "doctor_id": self.doctor.pk,
            "date": timezone.localtime(target).date().isoformat(),
            "time": timezone.localtime(target).strftime("%H:%M"), "duration_minutes": 30,
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Consultation.objects.count(), 2)

    def test_reschedule_and_cancel_update_operational_history_only(self):
        new_date = (timezone.localdate()+timedelta(days=12)).isoformat()
        response = self.post_json("recepcao:aurora_appointment_save", {
            "id": self.consultation.pk, "patient_id": self.patient.pk, "clinic_id": self.clinic.pk,
            "doctor_id": self.doctor.pk, "date": new_date, "time": "16:30", "duration_minutes": 45,
        })
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(ReceptionActivity.objects.filter(consultation=self.consultation,
                                                         kind=ReceptionActivity.APPOINTMENT_RESCHEDULED).exists())
        response = self.post_json("recepcao:aurora_appointment_cancel", {}, [self.consultation.pk])
        self.assertEqual(response.status_code, 200)
        self.consultation.refresh_from_db()
        self.assertEqual(self.consultation.appointment_status, Consultation.APPOINTMENT_CANCELLED)
        self.assertEqual(self.consultation.status, Consultation.STATUS_NOT_STARTED)
        cancel_event = OperationalEvent.objects.get(
            consultation=self.consultation, origin="reception", kind=OperationalEvent.KIND_CREATED,
        )
        self.assertLessEqual(len(cancel_event.event_key), 50)

    def test_appointment_cancel_ends_interview_revokes_gate_and_cancels_pending_outbox(self):
        progress = interview.create_session(self.consultation.pk, actor=self.reception_user)
        progress = interview.operate(
            progress.session_id, actor=self.reception_user, expected_revision=progress.revision, action="invite",
        )
        invite = PilotWhatsAppInvite.objects.create(
            session_id=progress.session_id, operator=self.reception_user, instance="aurora-cancel-test",
            recipient=self.patient.phone, expected_revision=0, state="accepted", active=True,
            started_at=timezone.now(), provider_message_id="FAKE-INVITE-RECEIPT",
        )
        outbound = PilotWhatsAppOutbound.objects.create(
            invite=invite, idempotency_key="aurora-cancel-pending-outbound", revision=1,
            question_id="P0", kind="question", text="Conteúdo fictício de teste.",
        )
        incoming = PilotWhatsAppIncoming.objects.create(
            invite=invite, identity="aurora-pending-reply", event_version="aurora-pending-version",
            normalized={"data": {"content": {"text": "CONFIRMO fictício"}}}, state="pending",
        )
        PilotConversationalAISessionGateEvent.objects.create(
            session_id=progress.session_id, enabled=True, operator=self.admin_user,
            reason="Autorização fictícia para teste de cancelamento.", fictitious_data_confirmed=True,
        )

        first = self.post_json("recepcao:aurora_appointment_cancel", {}, [self.consultation.pk])
        self.assertEqual(first.status_code, 200, first.content)
        session = InterviewSession.objects.get(pk=progress.session_id)
        invite.refresh_from_db()
        outbound.refresh_from_db()
        incoming.refresh_from_db()
        gate = PilotConversationalAISessionGateEvent.objects.filter(session=session).order_by("-pk").first()
        self.assertEqual(session.state, "cancelled")
        self.assertEqual((invite.active, invite.state, invite.provider_message_id),
                         (False, "accepted", "FAKE-INVITE-RECEIPT"))
        self.assertEqual((outbound.state, outbound.failure_code), ("cancelled", "session_cancelled"))
        self.assertEqual(incoming.state, "stale")
        self.assertFalse(gate.enabled)
        self.assertEqual(gate.operator_id, self.reception_user.pk)
        self.assertTrue(InterviewEvent.objects.filter(session=session, kind="cancel").exists())

        event_count = InterviewEvent.objects.filter(session=session, kind="cancel").count()
        second = self.post_json("recepcao:aurora_appointment_cancel", {}, [self.consultation.pk])
        self.assertEqual(second.status_code, 200, second.content)
        self.assertEqual(InterviewEvent.objects.filter(session=session, kind="cancel").count(), event_count)

    def test_appointment_cancel_refuses_partial_change_during_provider_send(self):
        progress = interview.create_session(self.consultation.pk, actor=self.reception_user)
        invite = PilotWhatsAppInvite.objects.create(
            session_id=progress.session_id, operator=self.reception_user, instance="aurora-cancel-test",
            recipient=self.patient.phone, expected_revision=progress.revision, state="sending", active=True,
            started_at=timezone.now(),
        )
        response = self.post_json("recepcao:aurora_appointment_cancel", {}, [self.consultation.pk])
        self.assertEqual(response.status_code, 400, response.content)
        self.consultation.refresh_from_db()
        current = InterviewSession.objects.get(pk=progress.session_id)
        invite.refresh_from_db()
        self.assertEqual(self.consultation.appointment_status, Consultation.APPOINTMENT_SCHEDULED)
        self.assertEqual(current.state, "created")
        self.assertEqual((invite.state, invite.active), ("sending", True))

    def test_cancel_before_acceptance_prevents_pending_invite_from_dispatching(self):
        from . import whatsapp
        from .whatsapp_evolution import EvolutionClient, EvolutionConfig
        from unittest.mock import Mock

        progress = interview.create_session(self.consultation.pk, actor=self.reception_user)
        invite = PilotWhatsAppInvite.objects.create(
            session_id=progress.session_id, operator=self.reception_user, instance="aurora-cancel-test",
            recipient=self.patient.phone, expected_revision=progress.revision, state="pending", active=True,
        )
        self.post_json("recepcao:aurora_appointment_cancel", {}, [self.consultation.pk])
        invite.refresh_from_db()
        client = Mock(spec=EvolutionClient)
        client.config = EvolutionConfig("aurora-cancel-test", "a" * 64, "b" * 64)
        whatsapp.drain(client)
        self.assertEqual((invite.state, invite.active), ("cancelled", False))
        client.state.assert_not_called()
        client.send_invite.assert_not_called()

    def test_rebooking_after_invitation_cancels_old_session_without_auto_sending(self):
        progress = interview.create_session(self.consultation.pk, actor=self.reception_user)
        progress = interview.operate(
            progress.session_id, actor=self.reception_user, expected_revision=progress.revision, action="invite",
        )
        invite = PilotWhatsAppInvite.objects.create(
            session_id=progress.session_id, operator=self.reception_user, instance="aurora-cancel-test",
            recipient=self.patient.phone, expected_revision=0,
            state="accepted", active=True, started_at=timezone.now(),
            provider_message_id="FAKE-REBOOK-RECEIPT",
        )
        new_date = (timezone.localdate() + timedelta(days=20)).isoformat()
        response = self.post_json("recepcao:aurora_appointment_save", {
            "id": self.consultation.pk, "patient_id": self.patient.pk, "clinic_id": self.clinic.pk,
            "doctor_id": self.doctor.pk, "date": new_date, "time": "16:30", "duration_minutes": 45,
        })
        self.assertEqual(response.status_code, 201, response.content)
        self.consultation.refresh_from_db()
        session = InterviewSession.objects.get(pk=progress.session_id)
        invite.refresh_from_db()
        self.assertEqual(session.state, "cancelled")
        self.assertEqual((invite.active, invite.state, invite.provider_message_id),
                         (False, "accepted", "FAKE-REBOOK-RECEIPT"))
        self.assertEqual(self.consultation.appointment_status, Consultation.APPOINTMENT_SCHEDULED)
        self.assertEqual(self.consultation.scheduled_for.date().isoformat(), new_date)
        self.assertEqual(PilotWhatsAppInvite.objects.filter(session__consultation=self.consultation).count(), 1)

    def test_operational_projection_never_exposes_clinical_content_or_raw_event_details(self):
        OperationalEvent.objects.create(
            consultation=self.consultation, event_key="aurora-private-test", kind=OperationalEvent.KIND_CREATED,
            occurred_at=timezone.now(), detail="SEGREDO CLÍNICO FICTÍCIO", actor=self.reception_user,
            origin="reception",
        )
        response = self.client.get(reverse("recepcao:aurora_appointments"))
        self.assertNotContains(response, "Conteúdo clínico fictício reservado")
        self.assertNotContains(response, "SEGREDO CLÍNICO FICTÍCIO")
        self.assertNotContains(response, "clinical")
        self.assertNotIn("interview_state", response.json()["appointments"][0])
        self.assertNotIn("consultation_status", response.json()["appointments"][0])

    def test_priority_is_persisted_scoped_and_audited(self):
        before = ReceptionActivity.objects.count()
        saved = self.post_json("recepcao:aurora_appointment_priority", {
            "enabled": True,
        }, [self.consultation.pk])
        self.assertEqual(saved.status_code, 200, saved.content)
        self.consultation.refresh_from_db()
        self.assertTrue(self.consultation.reception_priority)
        self.assertTrue(ReceptionActivity.objects.filter(
            consultation=self.consultation, actor=self.reception_user,
            kind=ReceptionActivity.PRIORITY_CHANGED, data={"enabled": True},
        ).exists())
        self.assertEqual(ReceptionActivity.objects.count(), before + 1)
        self.assertTrue(self.client.get(reverse("recepcao:aurora_appointments")).json()
                        ["appointments"][0]["priority"])
        external = self.post_json("recepcao:aurora_appointment_priority", {
            "enabled": True,
        }, [self.external_consultation.pk])
        self.assertEqual(external.status_code, 403)
        self.assertEqual(ReceptionActivity.objects.count(), before + 1)

    def test_reminder_preparation_is_audited_and_never_sends_whatsapp(self):
        before = ReceptionActivity.objects.count()
        with patch("preconsultas.aurora_services._enqueue_whatsapp_invite") as enqueue:
            response = self.post_json("recepcao:aurora_appointment_reminder", {},
                                      [self.consultation.pk])
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "prepared_no_message_sent")
        self.assertTrue(ReceptionActivity.objects.filter(
            consultation=self.consultation, actor=self.reception_user,
            kind=ReceptionActivity.REMINDER_PREPARED,
        ).exists())
        self.assertEqual(ReceptionActivity.objects.count(), before + 1)
        enqueue.assert_not_called()

    def test_clinical_publication_state_is_not_projected_to_reception(self):
        self.consultation.status = Consultation.STATUS_READY
        self.consultation.save(update_fields=["status"])
        item = self.client.get(reverse("recepcao:aurora_appointments")).json()["appointments"][0]
        self.assertNotEqual(item["status"], "Pronta")
        self.assertEqual(item["status"], "Em acompanhamento")

    def test_reception_consent_label_comes_from_explicit_consent_evidence(self):
        from .models import ConsentEvidence
        self.consultation.status = Consultation.STATUS_IN_PROGRESS
        self.consultation.save(update_fields=["status"])
        InterviewSession.objects.create(consultation=self.consultation, script={}, state="in_progress")
        item = self.client.get(reverse("recepcao:aurora_appointments")).json()["appointments"][0]
        self.assertEqual(item["consent_status"], "Aguardando")

        event = OperationalEvent.objects.create(
            consultation=self.consultation, event_key="aurora-consent-evidence-fixture",
            kind=OperationalEvent.KIND_CONSENT_RECORDED, occurred_at=timezone.now(),
            detail="Manifestação fictícia de teste.", actor=self.reception_user, origin="internal",
        )
        ConsentEvidence.objects.create(
            consultation=self.consultation, term_version="test-v1",
            manifestation=ConsentEvidence.ACCEPTED, occurred_at=timezone.now(),
            operator=self.reception_user, event=event,
        )
        item = self.client.get(reverse("recepcao:aurora_appointments")).json()["appointments"][0]
        self.assertEqual(item["consent_status"], "Aceite registrado")

    def test_whatsapp_send_endpoint_requires_explicit_confirmation(self):
        with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=object()), \
             patch("preconsultas.whatsapp_views.whatsapp.start_from_consultation") as start:
            response = self.post_json("recepcao:whatsapp_start", {
                "recipient": self.patient.phone, "confirm_send": False,
            }, [self.consultation.pk])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["status"], "explicit_confirmation_required")
        start.assert_not_called()

    def test_reception_cannot_record_contact_outside_clinic(self):
        before = ReceptionActivity.objects.count()
        response = self.post_json("recepcao:aurora_contact", {
            "clinic_id": self.other_clinic.pk, "result": "completed",
        }, [self.external_patient.pk])
        self.assertEqual(response.status_code, 403)
        self.assertEqual(ReceptionActivity.objects.count(), before)

    def test_csrf_protects_mutating_aurora_actions(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.reception_user)
        response = client.post(reverse("recepcao:aurora_patient_save"),
                               data=json.dumps({"name":"Teste Fictício","phone":"5511999000109",
                                                "clinic_id":self.clinic.pk}),
                               content_type="application/json")
        self.assertEqual(response.status_code, 403)
        client.get(reverse("aurora-home"))
        token = client.cookies.get("csrftoken")
        self.assertIsNotNone(token)
        response = client.post(reverse("recepcao:aurora_patient_save"),
                               data=json.dumps({"name":"Teste Fictício","phone":"5511999000109",
                                                "clinic_id":self.clinic.pk}),
                               content_type="application/json", HTTP_X_CSRFTOKEN=token.value)
        self.assertEqual(response.status_code, 201, response.content)

    def test_aurora_rejects_incomplete_or_invalid_brazilian_mobile_before_persisting(self):
        before = Patient.objects.count()
        for number in ("11999001", "1011999000101", "1199900101"):
            response = self.post_json("recepcao:aurora_patient_save", {
                "name": "Telefone Inválido Fictício", "phone": number, "clinic_id": self.clinic.pk,
            })
            self.assertEqual(response.status_code, 400, number)
        self.assertEqual(Patient.objects.count(), before)

    def test_patient_duplicate_identity_matches_national_legacy_phone(self):
        legacy = Patient.objects.create(name="Paciente Legado Fictício", phone="11999000101")
        PatientClinic.objects.create(patient=legacy, clinic=self.clinic)
        Consultation.objects.create(slug="aurora-legacy-phone", patient=legacy, clinic=self.clinic,
                                    doctor=self.doctor, scheduled_for=timezone.now()+timedelta(days=10),
                                    status=Consultation.STATUS_NOT_STARTED)
        candidates = self.client.get(reverse("recepcao:aurora_duplicates"), {
            "name": legacy.name, "phone": "+55 (11) 99900-0101",
        })
        self.assertEqual([item["id"] for item in candidates.json()["candidates"]], [legacy.pk])
    def test_directory_includes_standalone_and_scopes_duplicates(self):
        url = "/recepcao/api/pacientes/"
        candidate = Patient.objects.create(name=self.patient.name, phone=self.patient.phone)
        PatientClinic.objects.create(patient=candidate, clinic=self.other_clinic)
        self.assertEqual(self.client.get(url, {"filter": "duplicates"}).json()["patients"], [])
        PatientClinic.objects.create(patient=candidate, clinic=self.clinic)
        self.assertEqual([row["id"] for row in self.client.get(
            url, {"filter": "without_appointments"},
        ).json()["patients"]], [candidate.pk])
        self.assertEqual({row["id"] for row in self.client.get(
            url, {"filter": "duplicates"},
        ).json()["patients"]}, {self.patient.pk, candidate.pk})
