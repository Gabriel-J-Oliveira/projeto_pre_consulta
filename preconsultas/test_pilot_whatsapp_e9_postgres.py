"""PostgreSQL-only lock/idempotency test; SQLite skips row-lock verification."""
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import close_old_connections
from django.test import TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone

from . import whatsapp
from .models import InterviewEvent, PilotWhatsAppIncoming, PilotWhatsAppInvite, PilotWhatsAppOutbound
from .test_interview import DemoActors
from .test_pilot_whatsapp import CONFIG, RECIPIENT


class WhatsAppE9PostgresConcurrencyTests(DemoActors, TransactionTestCase):
    reset_sequences = True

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
