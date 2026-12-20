"""One committed PostgreSQL/Celery/Redis journey from Aurora booking to E8 review.

All identities, text, and transport receipts are fictitious. Evolution is replaced
at its client boundary, so no network message can be sent by this test.
"""
import importlib
import json
import os
import time
from datetime import timedelta
from uuid import uuid4
from unittest.mock import Mock, patch

from celery.contrib.testing.worker import start_worker
from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import Client, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from . import aurora_services, pilot_publication, whatsapp
from .consent import record_simulated_consent
from .models import (Clinic, Consultation, Doctor, InterviewEvent, InterviewSession,
                     PilotPublication, PilotWhatsAppIncoming, PilotWhatsAppInvite,
                     PilotWhatsAppOutbound, ReceptionProfile)
from .state_engine import transition
from .whatsapp_evolution import EvolutionClient, EvolutionConfig
from .whatsapp_identity import identities_from_key


CONFIG = EvolutionConfig("i4-fictitious-e2e", "a" * 64, "b" * 64)
RECIPIENT = "5511999000101"
WEBHOOK = "/pilot/whatsapp/webhook/"


@skipUnlessDBFeature("has_select_for_update")
class I4EndToEndPostgresTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        super().setUp()
        users = get_user_model().objects
        self.reception = users.create_user("i4-reception-fictitious")
        self.doctor_user = users.create_user("i4-doctor-fictitious")
        self.admin = users.create_user("i4-admin-fictitious", is_staff=True, is_superuser=True)
        self.clinic = Clinic.objects.create(name="Clínica I4 inteiramente fictícia")
        self.doctor = Doctor.objects.create(name="Médica I4 fictícia", user=self.doctor_user,
                                            display_registration="CRM-TESTE-I4")
        self.doctor.clinics.add(self.clinic)
        ReceptionProfile.objects.create(user=self.reception).clinics.add(self.clinic)
        self.clinics = aurora_services.allowed_clinics(self.reception)
        scheduled = timezone.localdate() + timedelta(days=5)
        self.consultation, action = aurora_services.save_appointment(
            actor=self.reception, clinics=self.clinics,
            payload={
                "idempotency_key": str(uuid4()), "patient_name": "Paciente fictício I4",
                "phone": RECIPIENT, "clinic_id": self.clinic.pk, "doctor_id": self.doctor.pk,
                "date": scheduled.isoformat(), "time": "14:30", "duration_minutes": 30,
                "appointment_type": "Consulta demonstrativa I4", "contact_lead_hours": 48,
            },
        )
        self.assertEqual(action, "created")
        self.session_id, self.invite_id = whatsapp.start_from_consultation(
            self.consultation.pk, actor=self.reception, recipient=RECIPIENT,
            config=CONFIG, send_authorized=True,
        )
        self.fake = Mock(spec=EvolutionClient)
        self.fake.config = CONFIG
        self.fake.state.return_value = "open"
        self.fake.send_invite.return_value = "I4-FAKE-INVITE-RECEIPT"
        self.fake.resolve_whatsapp_number.return_value = identities_from_key(
            {"remoteJid": f"{RECIPIENT}@s.whatsapp.net"},
        )[0]
        self.fake.send_text.side_effect = lambda _recipient, _text: f"I4-FAKE-OUT-{self.fake.send_text.call_count}"
        self.queue = f"i4_{uuid4().hex[:12]}"
        redis_url = os.environ.get("I4_CELERY_BROKER_URL", "")
        if not redis_url:
            self.skipTest("I4_CELERY_BROKER_URL deve apontar para o Redis descartável da CI.")
        with patch.dict(os.environ, {"CELERY_BROKER_URL": redis_url,
                                     "PRECONSULTA_CONVERSATIONAL_AI_ENABLED": "false"}):
            # CI tests in the same process also configure the pilot worker.
            # Reload so this E2E owns a fresh Celery app and broker pool.
            self.worker_module = importlib.reload(importlib.import_module("infra.e2.worker"))
        self.app = self.worker_module.app
        self.app.conf.update(
            broker_url=redis_url, result_backend="cache+memory://", task_always_eager=False,
            task_default_queue=self.queue, task_routes={},
        )
        # The worker module is process-global and other PostgreSQL tests may
        # reconfigure it for a different broker. Close its cached connection
        # pool after this case so those tests cannot publish to this Redis URL.
        self.addCleanup(self.app.close)
        self.client = Client()

    def _post(self, text, provider_id, *, timestamp=None):
        payload = {
            "event": "messages.upsert", "instance": CONFIG.instance,
            "data": {"key": {"id": provider_id, "fromMe": False,
                              "remoteJid": f"{RECIPIENT}@s.whatsapp.net"},
                     "message": {"conversation": text},
                     "messageTimestamp": timestamp if timestamp is not None else int(timezone.now().timestamp())},
        }
        with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
            response = self.client.post(
                WEBHOOK, json.dumps(payload), content_type="application/json",
                headers={"X-Pilot-Webhook-Secret": CONFIG.webhook_secret},
            )
        return response, payload

    def _drain(self):
        self.worker_module.drain_whatsapp.apply_async(queue=self.queue)

    def _wait(self, predicate, message):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            close_old_connections()
            if predicate():
                return
            time.sleep(.05)
        self.fail(message)

    def _answer(self, text, provider_id, *, duplicate=False, expected=None):
        previous_outbound_id = (PilotWhatsAppOutbound.objects.filter(invite_id=self.invite_id)
                                .order_by("-pk").values_list("pk", flat=True).first() or 0)
        response, payload = self._post(text, provider_id)
        self.assertEqual(response.status_code, 202, response.content)
        if duplicate:
            duplicate_response, _ = self._post(text, provider_id, timestamp=payload["data"]["messageTimestamp"])
            self.assertEqual(duplicate_response.json(), {"status": "duplicate"})
        self._drain()
        if expected:
            def transition_and_prompt_accepted():
                session = InterviewSession.objects.get(pk=self.session_id)
                return (session.current_question == expected
                        and session.question_state == "awaiting_answer"
                        and PilotWhatsAppOutbound.objects.filter(
                            invite_id=self.invite_id, question_id=expected,
                            state="accepted", pk__gt=previous_outbound_id,
                        ).exists())

            # The inbound transaction commits the E3 transition and queued
            # outbox row. The same Celery drain accepts that outbox afterward,
            # in a separate transaction. Presentation advances the session
            # revision, so match the outbound by session/question/attempt and
            # its post-presentation state rather than revision equality.
            self._wait(transition_and_prompt_accepted,
                       f"A transição para {expected} e a saída correspondente não foram aceitas.")
        else:
            def processed_and_prompt_accepted_if_queued():
                if not PilotWhatsAppIncoming.objects.filter(
                    correlation_digest=whatsapp.event_digest(CONFIG.instance, provider_id),
                    state__in=("applied", "stale", "recorded"),
                ).exists():
                    return False
                session = InterviewSession.objects.get(pk=self.session_id)
                if session.state not in {"in_progress", "awaiting_confirmation"}:
                    return True
                queued = PilotWhatsAppOutbound.objects.filter(
                    invite_id=self.invite_id, revision__lte=session.revision,
                    question_id=session.current_question, pk__gt=previous_outbound_id,
                ).order_by("-pk").first()
                return queued is None or queued.state == "accepted"

            self._wait(processed_and_prompt_accepted_if_queued,
                       "O worker não concluiu a resposta e a saída subsequente da ficção.")
        return payload

    def test_booking_invitation_p0_p9_and_explicit_e8_publication(self):
        with (patch("preconsultas.whatsapp.EvolutionConfig.load", return_value=CONFIG),
              patch("preconsultas.whatsapp.EvolutionClient", return_value=self.fake),
              patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG),
              patch.dict(os.environ, {"PRECONSULTA_CONVERSATIONAL_AI_ENABLED": "false"}),
              start_worker(self.app, pool="solo", queues=[self.queue], perform_ping_check=False)):
            self.worker_module.dispatch_whatsapp_invite.apply_async(args=[self.invite_id], queue=self.queue)
            self._wait(lambda: PilotWhatsAppInvite.objects.get(pk=self.invite_id).state == "accepted",
                       "O worker Celery não despachou o convite simulado.")
            invite = PilotWhatsAppInvite.objects.get(pk=self.invite_id)
            self.assertEqual(self.fake.send_invite.call_count, 1)

            self._answer("CONFIRMO", "I4-IN-P0", expected="P1")
            # The participant can pause and resume before answering P1. Wait
            # for the resume event itself, since the current question remains
            # P1 while paused and is not sufficient evidence of worker progress.
            self._answer("pausar", "I4-IN-PAUSE")
            self.assertEqual(InterviewSession.objects.get(pk=self.session_id).state, "paused")
            self._answer("continuar", "I4-IN-RESUME")
            resumed = InterviewSession.objects.get(pk=self.session_id)
            self.assertEqual((resumed.state, resumed.current_question), ("in_progress", "P1"))
            self._answer("Sinto dor fictícia ao engolir.", "I4-IN-P1", duplicate=True, expected="P2")

            # A partial response is retained, a contradiction is clarified, and an explicit
            # correction completes P2 without writing state directly.
            self._answer("Começou há três dias.", "I4-IN-P2-PARTIAL")
            self.assertEqual(InterviewSession.objects.get(pk=self.session_id).current_question, "P2")
            self._answer("Começou ontem e piorou.", "I4-IN-P2-CONTRADICTION")
            self.assertEqual(InterviewSession.objects.get(pk=self.session_id).current_question, "P2")
            self._answer("Corrigindo: começou ontem e piorou.", "I4-IN-P2-CORRECTION", expected="P3")
            doctor = Client()
            doctor.force_login(self.doctor_user)
            in_progress = doctor.get(reverse("preconsultas:medical_workspace", args=[self.consultation.slug]))
            self.assertEqual(in_progress.status_code, 200)
            self.assertContains(in_progress, "Preliminar")
            self.assertContains(in_progress, "Corrigindo: começou ontem e piorou.")

            replies = {
                "P3": "Não afetou minha rotina fictícia.",
                "P4": "Sem histórico fictício.",
                "P5": "Não uso medicamentos.",
                "P6": "Não tenho alergias conhecidas.",
                "P7": "Não vou enviar documentos.",
                "P8": "Não tenho mais informações a acrescentar.",
            }
            for number in range(3, 9):
                question = f"P{number}"
                self.assertEqual(InterviewSession.objects.get(pk=self.session_id).current_question, question)
                self._answer(replies[question], f"I4-IN-{question}",
                             expected="P9" if number == 8 else f"P{number + 1}")

            session = InterviewSession.objects.get(pk=self.session_id)
            self.assertEqual((session.state, session.current_question), ("awaiting_confirmation", "P9"))
            recap = PilotWhatsAppOutbound.objects.filter(
                invite_id=self.invite_id, question_id="P9", state="accepted",
            ).latest("pk")
            self.assertIn("CONFIRMO", recap.text)
            self._answer("CONFIRMO", "I4-IN-P9")
            session.refresh_from_db()
            self.assertEqual(session.state, "completed")
            self.assertEqual(PilotWhatsAppIncoming.objects.filter(invite_id=self.invite_id, state="applied").count(), 14)
            self.assertEqual(InterviewEvent.objects.filter(session=session, kind="accepted").count(), 1)
            self.assertTrue(session.answers["P2"]["references"])
            self.assertEqual(session.answers["P2"]["text"], "Corrigindo: começou ontem e piorou.")
            self.assertTrue(session.events.filter(kind="participant_pause").exists())
            self.assertTrue(session.events.filter(kind="participant_resume").exists())
            self.assertTrue(session.events.filter(kind="response_evaluated", data__classification="contradictory").exists())
            self.assertFalse(PilotPublication.objects.filter(session=session).exists(),
                             "P9 não pode publicar automaticamente.")

            workspace = doctor.get(reverse("preconsultas:medical_workspace", args=[self.consultation.slug]))
            self.assertEqual(workspace.status_code, 200)
            self.assertContains(workspace, "Corrigindo: começou ontem e piorou.")
            self.assertContains(workspace, "Entrevista concluída")
            self.assertContains(workspace, "Resumo preliminar")
            reception = Client()
            reception.force_login(self.reception)
            self.assertEqual(reception.get(reverse("preconsultas:medical_workspace",
                                                   args=[self.consultation.slug])).status_code, 403)
            administrator = Client()
            administrator.force_login(self.admin)
            self.assertEqual(administrator.get(reverse("preconsultas:medical_workspace",
                                                        args=[self.consultation.slug])).status_code, 403)

            # E8 requires a distinct, explicit simulated consent and state-engine sequence.
            transition(self.consultation.pk, Consultation.STATUS_AWAITING_CONSENT, actor=self.reception)
            record_simulated_consent(self.consultation.pk, term_version="I4-fictitious-e8-v1",
                                     manifestation="accepted", actor=self.reception)
            transition(self.consultation.pk, Consultation.STATUS_IN_PROGRESS, actor=self.reception,
                       consent_version="I4-fictitious-e8-v1")
            transition(self.consultation.pk, Consultation.STATUS_AWAITING_PATIENT, actor=self.reception)
            transition(self.consultation.pk, Consultation.STATUS_COMPLETED, actor=self.reception)

            candidate = pilot_publication.build_candidate(
                session.pk, actor=self.doctor_user, expected_revision=session.revision,
            )
            self.assertFalse(PilotPublication.objects.filter(session=session).exists())
            publication = pilot_publication.publish_candidate(
                session.pk, candidate.pk, actor=self.doctor_user, expected_revision=session.revision,
                acknowledged_documents=[],
            )
            review = pilot_publication.review_action(
                session.pk, publication.pk, actor=self.doctor_user, expected_revision=session.revision,
                publication_revision=publication.revision, expected_review_revision=0, action="start",
            )
            review = pilot_publication.review_action(
                session.pk, publication.pk, actor=self.doctor_user, expected_revision=session.revision,
                publication_revision=publication.revision, expected_review_revision=review.revision,
                action="correct", item_key="answer:P1", replacement="Correção médica fictícia I4.",
                reason="Correção de teste do E2E.",
            )
            review = pilot_publication.review_action(
                session.pk, publication.pk, actor=self.doctor_user, expected_revision=session.revision,
                publication_revision=publication.revision, expected_review_revision=review.revision,
                action="complete", acknowledged_documents=[],
            )
            self.assertEqual(review.state, "completed")
            refreshed = doctor.get(reverse("preconsultas:medical_workspace", args=[self.consultation.slug]))
            self.assertEqual(refreshed.status_code, 200)
            self.assertContains(refreshed, "Versão 1")
            self.assertContains(refreshed, "Vigente")
            self.assertContains(refreshed, "Revisão médica concluída")
            self.assertTrue(PilotPublication.objects.filter(session=session, state="current").exists())
            self.assertEqual(self.fake.send_invite.call_count, 1)
            self.assertEqual(self.fake.send_text.call_count, PilotWhatsAppOutbound.objects.filter(
                invite_id=self.invite_id, state="accepted",
            ).count())
