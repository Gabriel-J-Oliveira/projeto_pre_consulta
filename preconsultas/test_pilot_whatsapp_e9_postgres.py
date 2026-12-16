"""PostgreSQL-only lock/idempotency test; SQLite skips row-lock verification."""
import importlib
import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
import time
from unittest.mock import Mock, patch

from django.db import close_old_connections
from django.test import Client, TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone

from . import interview, whatsapp
from .models import (InterviewEvent, InterviewSession, PilotWhatsAppDeliveryAttempt,
                     PilotWhatsAppIdentityBinding, PilotWhatsAppIncoming, PilotWhatsAppInvite,
                     PilotWhatsAppOutbound, PilotWhatsAppQuarantinedEvent)
from .test_interview import DemoActors
from .test_pilot_whatsapp import CONFIG, PATH, RECIPIENT
from .whatsapp_evolution import EvolutionClient, TransportError
from .whatsapp_identity import event_digest, identity_digest, identities_from_key


class WhatsAppE9PostgresConcurrencyTests(DemoActors, TransactionTestCase):
    reset_sequences = True

    @skipUnlessDBFeature("has_select_for_update")
    def test_cancellation_during_external_send_refuses_then_preserves_final_receipt(self):
        self.case.patient.phone = RECIPIENT
        self.case.patient.save(update_fields=["phone"])
        invite_id = whatsapp.queue_invite(
            self.current.session_id, actor=self.reception_user,
            expected_revision=self.current.revision, recipient=RECIPIENT, config=CONFIG,
        )
        self.assertIsNotNone(whatsapp._claim(invite_id, CONFIG))
        whatsapp._finalize(invite_id, "accepted", message_id="PG-FAKE-INVITE")
        invite = PilotWhatsAppInvite.objects.get(pk=invite_id)
        session = InterviewSession.objects.get(pk=self.current.session_id)
        progress = interview.record_whatsapp_agreement(
            session.pk, actor=self.doctor_user, expected_revision=session.revision,
            source_text="aceito", accepted=True, channel_event_id=None,
        )
        outbound_id = whatsapp._queue_outbound(invite, progress)
        entered_provider = Event()
        finish_provider = Event()
        client = Mock(spec=EvolutionClient)
        client.config = CONFIG
        client.state.return_value = "open"

        def blocked_send(_recipient, _text):
            entered_provider.set()
            if not finish_provider.wait(timeout=10):
                raise TimeoutError("fake provider release timed out")
            return "PG-FAKE-P1-RECEIPT"

        client.send_text.side_effect = blocked_send

        def dispatch():
            close_old_connections()
            try:
                whatsapp._dispatch_outbound(outbound_id, client)
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=1) as pool:
            task = pool.submit(dispatch)
            self.assertTrue(entered_provider.wait(timeout=5), "fake transport was not reached")
            session.refresh_from_db()
            with self.assertRaisesMessage(whatsapp.ChannelError, "dispatch_in_progress"):
                whatsapp.cancel_interview_session(
                    session.pk, actor=self.reception_user, expected_revision=session.revision,
                    reason="Concorrência fictícia durante envio.",
                )
            session.refresh_from_db()
            invite.refresh_from_db()
            sending = PilotWhatsAppOutbound.objects.get(pk=outbound_id)
            self.assertEqual((session.state, invite.state, invite.active, sending.state),
                             ("in_progress", "accepted", True, "sending"))
            self.assertFalse(InterviewEvent.objects.filter(session=session, kind="cancel").exists())

            finish_provider.set()
            task.result(timeout=10)

        session.refresh_from_db()
        invite.refresh_from_db()
        outbound = PilotWhatsAppOutbound.objects.get(pk=outbound_id)
        self.assertEqual((outbound.state, outbound.provider_message_id),
                         ("accepted", "PG-FAKE-P1-RECEIPT"))
        cancelled = whatsapp.cancel_interview_session(
            session.pk, actor=self.reception_user, expected_revision=session.revision,
            reason="Encerramento após o resultado conhecido do worker.",
        )
        invite.refresh_from_db()
        outbound.refresh_from_db()
        session.refresh_from_db()
        self.assertEqual((cancelled["status"], session.state), ("cancelled", "cancelled"))
        self.assertEqual((invite.state, invite.active, invite.provider_message_id),
                         ("accepted", False, "PG-FAKE-INVITE"))
        self.assertEqual((outbound.state, outbound.provider_message_id),
                         ("accepted", "PG-FAKE-P1-RECEIPT"))

    @skipUnlessDBFeature("has_select_for_update")
    def test_recovered_uncertain_acceptance_runs_through_postgres_inbox_and_celery_worker(self):
        self.case.patient.phone = RECIPIENT
        self.case.patient.save(update_fields=["phone"])
        client = Mock(spec=EvolutionClient)
        client.config = CONFIG
        client.state.return_value = "open"
        client.send_text.return_value = "FAKE-P1-OUTBOUND"
        uncertain = TransportError("provider_http_error", 400, category="provider_http_error", stage="send")
        client.send_invite.side_effect = [uncertain, uncertain]

        invite_id = whatsapp.queue_invite(
            self.current.session_id, actor=self.reception_user,
            expected_revision=self.current.revision, recipient=RECIPIENT, config=CONFIG,
        )
        whatsapp.drain(client)
        invite = PilotWhatsAppInvite.objects.get(pk=invite_id)
        self.assertEqual((invite.state, invite.attempts), ("uncertain", 1))
        self.assertEqual((self.current.state, self.current.revision), ("created", 0))

        whatsapp.recover_uncertain_invite(
            self.case.pk, actor=self.reception_user, config=CONFIG, send_authorized=True,
        )
        whatsapp.drain(client)
        invite.refresh_from_db()
        session = InterviewSession.objects.get(pk=invite.session_id)
        self.assertEqual((invite.state, invite.recovery_used, invite.attempts), ("uncertain", True, 2))
        self.assertEqual((session.state, session.revision, session.current_question), ("created", 0, None))
        self.assertEqual(PilotWhatsAppDeliveryAttempt.objects.filter(invite=invite).count(), 2)

        payload = {
            "event": "messages.upsert", "instance": CONFIG.instance,
            "data": {
                "key": {"id": "PG-FAKE-INBOUND", "fromMe": False,
                        "remoteJid": f"{RECIPIENT[2:]}@s.whatsapp.net",
                        "remoteJidAlt": f"{RECIPIENT[2:]}@s.whatsapp.net"},
                "message": {"conversation": f"ACEITO {invite.reply_code}"},
                "messageTimestamp": int(timezone.now().timestamp()),
            },
        }
        with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
            response = Client().post(
                PATH, json.dumps(payload), content_type="application/json",
                headers={"X-Pilot-Webhook-Secret": CONFIG.webhook_secret},
            )
        self.assertEqual(response.status_code, 202, response.content)
        incoming = PilotWhatsAppIncoming.objects.get(invite=invite)
        self.assertEqual(incoming.state, "pending")
        self.assertEqual(incoming.correlation_digest,
                         event_digest(CONFIG.instance, payload["data"]["key"]["id"]))

        from celery.contrib.testing.worker import start_worker
        with patch.dict(os.environ, {"CELERY_BROKER_URL": "memory://"}):
            celery_worker = importlib.reload(importlib.import_module("infra.e2.worker"))
        app = celery_worker.app
        app.conf.update(broker_url="memory://", result_backend="cache+memory://",
                        task_always_eager=False, task_default_queue="celery")
        with (patch("preconsultas.whatsapp.EvolutionConfig.load", return_value=CONFIG),
              patch("preconsultas.whatsapp.EvolutionClient", return_value=client),
              start_worker(app, pool="solo", perform_ping_check=False)):
            celery_worker.drain_whatsapp.apply_async()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                incoming.refresh_from_db()
                invite.refresh_from_db()
                session.refresh_from_db()
                outbound = PilotWhatsAppOutbound.objects.filter(invite=invite).first()
                if (incoming.state == "applied" and invite.state == "accepted" and outbound
                        and outbound.state == "accepted" and session.question_state == "awaiting_answer"):
                    break
                time.sleep(0.05)

        incoming.refresh_from_db()
        invite.refresh_from_db()
        session.refresh_from_db()
        outbound = PilotWhatsAppOutbound.objects.get(invite=invite)
        self.assertEqual(outbound.correlation_digest, incoming.correlation_digest)
        self.assertEqual((incoming.state, invite.state), ("applied", "accepted"))
        self.assertEqual((session.state, session.current_question, session.question_state),
                         ("in_progress", "P1", "awaiting_answer"))
        self.assertGreater(session.revision, 0)
        self.assertEqual((outbound.question_id, outbound.kind, outbound.state), ("P1", "question", "accepted"))
        self.assertEqual(InterviewEvent.objects.filter(session=session, kind="accepted").count(), 1)
        self.assertEqual(InterviewEvent.objects.filter(session=session, kind="invite").count(), 1)
        self.assertEqual(PilotWhatsAppOutbound.objects.filter(invite=invite).count(), 1)
        self.assertEqual(client.send_invite.call_count, 2)
        client.send_text.assert_called_once_with(RECIPIENT, outbound.text)

        with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
            duplicate = Client().post(
                PATH, json.dumps(payload), content_type="application/json",
                headers={"X-Pilot-Webhook-Secret": CONFIG.webhook_secret},
            )
        self.assertEqual(duplicate.json(), {"status": "duplicate"})
        self.assertEqual(InterviewEvent.objects.filter(session=session, kind="accepted").count(), 1)
        self.assertEqual(PilotWhatsAppOutbound.objects.filter(invite=invite).count(), 1)
        client.send_text.assert_called_once()

    @skipUnlessDBFeature("has_select_for_update")
    def test_quarantined_lid_with_verified_provider_binding_reprocesses_and_applies_p0_once(self):
        self.case.patient.phone = RECIPIENT
        self.case.patient.save(update_fields=["phone"])
        client = Mock(spec=EvolutionClient)
        client.config = CONFIG
        client.state.return_value = "open"
        client.send_invite.side_effect = TransportError("provider_http_error", 400,
                                                        category="provider_http_error", stage="send")
        client.send_text.return_value = "FAKE-P1-OUTBOUND"
        invite_id = whatsapp.queue_invite(
            self.current.session_id, actor=self.reception_user,
            expected_revision=self.current.revision, recipient=RECIPIENT, config=CONFIG,
        )
        whatsapp.drain(client)
        invite = PilotWhatsAppInvite.objects.get(pk=invite_id)
        self.assertEqual(invite.state, "uncertain")

        payload = {
            "event": "messages.upsert", "instance": CONFIG.instance,
            "data": {"key": {"id": "PG-QUARANTINE-IN", "fromMe": False,
                               "remoteJid": "123456789012345@lid"},
                     "message": {"conversation": f"ACEITO {invite.reply_code}"},
                     "messageTimestamp": int(timezone.now().timestamp())},
        }
        client_http = Client()
        headers = {"X-Pilot-Webhook-Secret": CONFIG.webhook_secret}
        with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
            quarantined_response = client_http.post(
                PATH, json.dumps(payload), content_type="application/json", headers=headers,
            )
        self.assertEqual(quarantined_response.status_code, 202)
        quarantined = PilotWhatsAppQuarantinedEvent.objects.get()
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())
        lid = identities_from_key({"remoteJid": "123456789012345@lid"})[0]
        PilotWhatsAppIdentityBinding.objects.create(
            instance=CONFIG.instance, clinic=self.clinic, patient=self.case.patient,
            identity_kind="lid", identity_digest=identity_digest(CONFIG.instance, lid),
            provenance="provider_pair",
        )

        self.assertEqual(whatsapp.verify_and_reprocess_quarantined_event(
            quarantined.pk, actor=self.reception_user, patient_id=self.case.patient_id,
            clinic_id=self.clinic.pk,
        ), "recorded")
        self.assertEqual(PilotWhatsAppIdentityBinding.objects.get().provenance, "provider_pair")
        incoming = PilotWhatsAppIncoming.objects.get(invite=invite)
        self.assertEqual(incoming.correlation_digest, quarantined.event_digest)

        from celery.contrib.testing.worker import start_worker
        with patch.dict(os.environ, {"CELERY_BROKER_URL": "memory://"}):
            celery_worker = importlib.reload(importlib.import_module("infra.e2.worker"))
        app = celery_worker.app
        app.conf.update(broker_url="memory://", result_backend="cache+memory://",
                        task_always_eager=False, task_default_queue="celery")
        with (patch("preconsultas.whatsapp.EvolutionConfig.load", return_value=CONFIG),
              patch("preconsultas.whatsapp.EvolutionClient", return_value=client),
              start_worker(app, pool="solo", perform_ping_check=False)):
            celery_worker.drain_whatsapp.apply_async()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                incoming.refresh_from_db()
                invite.refresh_from_db()
                session = InterviewSession.objects.get(pk=invite.session_id)
                outbound = PilotWhatsAppOutbound.objects.filter(invite=invite).first()
                if incoming.state == "applied" and session.current_question == "P1" and outbound:
                    break
                time.sleep(0.05)
        incoming.refresh_from_db()
        session = InterviewSession.objects.get(pk=invite.session_id)
        outbound = PilotWhatsAppOutbound.objects.get(invite=invite)
        self.assertEqual(outbound.correlation_digest, quarantined.event_digest)
        self.assertEqual((incoming.state, invite.state), ("applied", "accepted"))
        self.assertEqual((session.state, session.current_question), ("in_progress", "P1"))
        self.assertEqual((outbound.kind, outbound.question_id, outbound.state), ("question", "P1", "accepted"))
        self.assertEqual(PilotWhatsAppIncoming.objects.filter(invite=invite).count(), 1)
        self.assertEqual(PilotWhatsAppOutbound.objects.filter(invite=invite).count(), 1)
        self.assertEqual(InterviewEvent.objects.filter(session=session, kind="accepted").count(), 1)

    @skipUnlessDBFeature("has_select_for_update")
    def test_concurrent_webhook_and_worker_replay_apply_once(self):
        self.case.patient.phone = RECIPIENT
        self.case.patient.save(update_fields=["phone"])
        invite_id = whatsapp.queue_invite(
            self.current.session_id, actor=self.reception_user, expected_revision=self.current.revision,
            recipient=RECIPIENT, config=CONFIG,
        )
        whatsapp._claim(invite_id, CONFIG)
        whatsapp._finalize(invite_id, "accepted", message_id="CONCURRENT-INVITE")
        invite = PilotWhatsAppInvite.objects.get(pk=invite_id)
        payload = {
            "event": "messages.upsert", "instance": CONFIG.instance,
            "data": {"key": {"id": "CONCURRENT-IN", "fromMe": False,
                               "remoteJid": f"{RECIPIENT}@s.whatsapp.net"},
                     "message": {"conversation": f"ACEITO {invite.reply_code}"},
                     "messageTimestamp": int(timezone.now().timestamp())},
        }
        barrier = Barrier(2)

        def receive():
            close_old_connections()
            try:
                barrier.wait(timeout=5)
                return whatsapp.receive_webhook(json.dumps(payload).encode(), CONFIG)
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _index: receive(), range(2)))
        self.assertEqual(sorted(results), ["duplicate", "recorded"])
        inbox_id = PilotWhatsAppIncoming.objects.get().pk
        barrier = Barrier(2)

        def apply():
            close_old_connections()
            try:
                barrier.wait(timeout=5)
                whatsapp.apply_reply(inbox_id)
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _index: apply(), range(2)))
        self.assertEqual(InterviewEvent.objects.filter(session=self.current.session_id, kind="accepted").count(), 1)
        self.assertEqual(PilotWhatsAppOutbound.objects.filter(invite_id=invite_id).count(), 1)
