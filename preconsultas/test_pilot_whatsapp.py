"""E4 channel tests use fictitious numbers and a non-network transport."""
from datetime import timedelta
import json
import io
import os
from io import StringIO
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.test import Client, TestCase
from django.utils import timezone

from . import aurora_services, interview, whatsapp
from .models import (Consultation, InterviewEvent, InterviewSession, PilotWhatsAppIdentityBinding, PilotWhatsAppIncoming,
                     PilotWhatsAppIdentityProof, PilotWhatsAppInvite, PilotWhatsAppQuarantinedEvent,
                     PilotWhatsAppOutbound)
from .test_interview import DemoActors
from .whatsapp_evolution import EvolutionClient, EvolutionConfig, SendReceipt, TransportError
from .whatsapp_identity import encrypt_payload, event_digest, identities_from_key, identity_digest

CONFIG = EvolutionConfig("preconsulta-piloto-e4", "a" * 64, "b" * 64)
RECIPIENT = "5511999000101"
PATH = "/pilot/whatsapp/webhook/"


class PilotWhatsAppTests(DemoActors, TestCase):
    def setUp(self):
        super().setUp()
        self.fake = Mock(spec=EvolutionClient)
        self.fake.config = CONFIG
        self.fake.state.return_value = "open"
        self.fake.send_invite.return_value = "OUT-001"
        self.fake.send_text.return_value = "OUT-E9-001"
        self.fake.resolve_whatsapp_number.return_value = identities_from_key(
            {"remoteJid": f"{RECIPIENT}@s.whatsapp.net"},
        )[0]
        self.case.patient.phone = RECIPIENT
        self.case.patient.save(update_fields=["phone"])
        self.invite_id = whatsapp.queue_invite(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
            recipient=f"+{RECIPIENT}", config=CONFIG,
        )

    def invite(self):
        return PilotWhatsAppInvite.objects.get(pk=self.invite_id)

    def event(self, *, decision="CONFIRMO", id="IN-001", alternate=False, from_me=False):
        invite = self.invite()
        return {
            "event": "messages.upsert", "instance": CONFIG.instance,
            "data": {
                "key": {"id": id, "fromMe": from_me,
                        "remoteJid": "7@lid" if alternate else f"{RECIPIENT}@s.whatsapp.net",
                        "remoteJidAlt": f"{RECIPIENT}@s.whatsapp.net" if alternate else None},
                "message": {"conversation": decision},
                "messageTimestamp": int(timezone.now().timestamp()),
            },
        }

    def post(self, payload, *, secret=CONFIG.webhook_secret):
        with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
            return self.client.post(PATH, payload, content_type="application/json",
                                    headers={"X-Pilot-Webhook-Secret": secret})

    def test_invite_and_reply_advance_to_p1_and_preserve_channel_evidence(self):
        self.fake.send_invite.return_value = SendReceipt(
            "OUT-001", "paired_pn", True,
            identities_from_key({"remoteJid": f"{RECIPIENT}@s.whatsapp.net",
                                 "remoteJidAlt": "123456789012345@lid"}),
        )
        whatsapp.drain(self.fake)
        self.assertIsNone(self.invite().reply_code)
        self.fake.send_invite.assert_called_once_with(RECIPIENT, whatsapp._invitation_message(self.invite()))
        invitation_text = self.fake.send_invite.call_args.args[1]
        self.assertIn(self.case.patient.name, invitation_text)
        self.assertIn(self.case.doctor.name, invitation_text)
        self.assertIn(self.clinic.name, invitation_text)
        self.assertIn("Responda CONFIRMO", invitation_text)
        self.assertEqual(self.invite().provider_message_id, "OUT-001")
        self.assertEqual(self.snapshot()["state"], "awaiting_acceptance")

        event = self.event(alternate=True)
        # Real Baileys also sends extended text when participants quote a message.
        event["data"]["message"] = {"extendedTextMessage": {
            "text": event["data"]["message"]["conversation"],
        }}
        with self.assertLogs("preconsultas.whatsapp", level="INFO") as webhook_logs:
            response = self.post(event)
        self.assertEqual(response.status_code, 202)
        stored = PilotWhatsAppIncoming.objects.get()
        expected_correlation = event_digest(CONFIG.instance, event["data"]["key"]["id"])
        self.assertEqual(stored.correlation_digest, expected_correlation)
        self.assertEqual(stored.state, "pending")
        self.assertEqual(stored.normalized["data"]["origin"], "whatsapp_evolution")
        self.assertNotIn(RECIPIENT, json.dumps(stored.normalized))
        with self.assertLogs("preconsultas.whatsapp", level="INFO") as worker_logs:
            whatsapp.drain(self.fake)
        stored.refresh_from_db()
        self.assertEqual(stored.state, "applied")
        snapshot = self.snapshot()
        self.assertEqual((snapshot["state"], snapshot["current_question"]), ("in_progress", "P1"))
        outbound = self.invite().outbound_messages.get()
        self.assertEqual(outbound.correlation_digest, expected_correlation)
        trace = "\n".join(webhook_logs.output + worker_logs.output)
        self.assertIn(expected_correlation[:16], trace)
        for sensitive in (RECIPIENT, event["data"]["key"]["id"]):
            self.assertNotIn(sensitive, trace)
        evidence = InterviewEvent.objects.get(pk=snapshot["answers"][0]["references"][0]["source_id"])
        self.assertEqual(evidence.data["channel_event_id"], stored.pk)
        self.assertEqual(evidence.data["origin"], "whatsapp_evolution")
        bindings = list(PilotWhatsAppIdentityBinding.objects.filter(instance=CONFIG.instance))
        self.assertEqual({binding.identity_kind for binding in bindings}, {"pn", "lid"})
        self.assertTrue(all(binding.provenance in {"provider_pair", "provider_number_lookup"}
                            and binding.patient_id == self.case.patient_id for binding in bindings))
        self.case.refresh_from_db()

    def test_plain_confirmo_reconciles_uncertain_p0_and_sends_p1_once(self):
        self.fake.send_invite.side_effect = TransportError("provider_unavailable")
        whatsapp.drain(self.fake)
        self.assertEqual(self.invite().state, "uncertain")
        payload = self.event(id="IN-PLAIN-CONFIRMO")
        payload["data"]["message"] = {"conversation": "  CONFIRMO  "}
        parsed = whatsapp._parse(json.dumps(payload).encode(), CONFIG.instance)
        invite = self.invite()
        session = InterviewSession.objects.get(pk=invite.session_id)
        self.assertEqual((invite.state, invite.active, session.state, session.current_question),
                         ("uncertain", True, "created", None))
        self.assertEqual(parsed["recipient"], RECIPIENT)
        self.assertTrue(whatsapp._recipient_matches(invite, parsed["recipient"]))
        self.assertEqual(len(whatsapp._untagged_consent_invites(
            CONFIG.instance, parsed["recipient"], "CONFIRMO", parsed["occurred"],
        )), 1)
        first_attempt = invite.delivery_attempts.order_by("started_at").first()
        self.assertIsNotNone(first_attempt)
        self.assertGreaterEqual(parsed["occurred"], first_attempt.started_at.replace(microsecond=0))
        self.assertEqual(self.post(payload).json(), {"status": "recorded"})
        incoming = PilotWhatsAppIncoming.objects.get()
        whatsapp.drain(self.fake)
        incoming.refresh_from_db()
        self.assertEqual(incoming.state, "applied")
        self.assertEqual(self.invite().state, "accepted")
        self.assertEqual((self.snapshot()["state"], self.snapshot()["current_question"]),
                         ("in_progress", "P1"))
        self.assertEqual(self.invite().outbound_messages.filter(question_id="P1").count(), 1)
        self.fake.send_text.assert_called_once()
        self.assertEqual(self.post(payload).json(), {"status": "duplicate"})
        self.assertEqual(PilotWhatsAppIncoming.objects.count(), 1)
        self.assertEqual(self.invite().outbound_messages.filter(question_id="P1").count(), 1)

    def test_plain_consent_is_not_routed_when_two_p0_sessions_match(self):
        second_patient = type(self.case.patient).objects.create(name="Outra pessoa fictícia", phone=RECIPIENT)
        second_case = Consultation.objects.create(
            slug="demo-entrevista-e3-segunda", clinic=self.clinic, doctor=self.doctor,
            patient=second_patient, scheduled_for=timezone.now(),
            status=Consultation.STATUS_NOT_STARTED,
        )
        second_session = interview.create_session(second_case.pk, actor=self.reception_user)
        # Model an overlapping legacy route that predates the consistency guard.
        # New routes for the same WhatsApp identity are rejected at queue time.
        second_invite = PilotWhatsAppInvite.objects.create(
            session_id=second_session.session_id, operator=self.doctor_user, instance=CONFIG.instance,
            recipient=RECIPIENT, expected_revision=second_session.revision,
            state="pending", started_at=timezone.now(),
        )
        self.fake.send_invite.side_effect = TransportError("provider_unavailable")
        whatsapp.drain(self.fake)
        # Model a pre-existing overlapping invite from before provider lookup
        # prevented a second patient from reusing this WhatsApp identity.
        PilotWhatsAppInvite.objects.filter(pk=second_invite.pk).update(state="uncertain", active=True)
        payload = self.event(id="IN-AMBIGUOUS-CONFIRMO")
        payload["data"]["message"] = {"conversation": "CONFIRMO"}
        response = self.post(payload)
        self.assertEqual(response.json(), {"status": "quarantined"})
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())
        self.assertEqual(self.snapshot()["state"], "created")
        self.assertEqual(InterviewSession.objects.get(pk=second_session.session_id).state, "created")
        self.assertEqual(PilotWhatsAppInvite.objects.get(pk=second_invite.pk).state, "uncertain")

    def test_plain_recuso_declines_uncertain_p0_without_enqueuing_question(self):
        self.fake.send_invite.side_effect = TransportError("provider_unavailable")
        whatsapp.drain(self.fake)
        payload = self.event(id="IN-PLAIN-RECUSO")
        payload["data"]["message"] = {"conversation": " RECUSO "}
        self.assertEqual(self.post(payload).json(), {"status": "recorded"})
        whatsapp.drain(self.fake)
        incoming = PilotWhatsAppIncoming.objects.get()
        self.assertEqual(incoming.state, "applied")
        self.assertEqual(self.invite().state, "accepted")
        self.assertEqual(self.snapshot()["state"], "declined")
        self.assertFalse(self.invite().outbound_messages.exists())

    def test_unmapped_lid_is_quarantined_encrypted_and_deduplicated(self):
        whatsapp.drain(self.fake)
        event = self.event()
        event["data"]["key"].update({"remoteJid": "123456789012345@lid", "remoteJidAlt": None})
        body = json.dumps(event).encode()
        with self.assertLogs("preconsultas.whatsapp", level="INFO") as capture_logs:
            first = self.post(body)
        self.assertEqual(first.status_code, 202)
        self.assertEqual(first.json(), {"status": "quarantined"})
        quarantined = PilotWhatsAppQuarantinedEvent.objects.get()
        self.assertEqual(quarantined.event_digest,
                         event_digest(CONFIG.instance, event["data"]["key"]["id"]))
        trace = "\n".join(capture_logs.output)
        self.assertIn(quarantined.event_digest[:16], trace)
        self.assertNotIn(event["data"]["key"]["id"], trace)
        self.assertEqual((quarantined.state, quarantined.provenance),
                         ("pending", "whatsapp_evolution_messages_upsert"))
        self.assertEqual(quarantined.expires_at - quarantined.received_at, timedelta(hours=24))
        self.assertNotIn("123456789012345", quarantined.encrypted_payload)
        self.assertIsNone(self.invite().reply_code)
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())
        self.assertEqual(self.post(body).json(), {"status": "duplicate"})
        self.assertEqual(PilotWhatsAppQuarantinedEvent.objects.count(), 1)

    def test_twelve_digit_brazilian_pn_is_not_mapped_by_inserting_ninth_digit(self):
        whatsapp.drain(self.fake)
        event = self.event()
        event["data"]["key"]["remoteJid"] = "551199000101@s.whatsapp.net"
        event["data"]["key"]["remoteJidAlt"] = None
        response = self.post(event)
        self.assertEqual(response.json(), {"status": "quarantined"})
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())
        self.assertEqual(self.snapshot()["state"], "awaiting_acceptance")

    def test_provider_lookup_resolves_exact_short_pn_and_reprocesses_preserved_confirmo(self):
        whatsapp.drain(self.fake)
        short_pn = f"{RECIPIENT[:4]}{RECIPIENT[5:]}@s.whatsapp.net"
        provider_identity = identities_from_key({"remoteJid": short_pn})[0]
        # A historical test-only link must not be trusted alone. The later
        # exact provider lookup adds proof without rewriting its origin.
        prior_binding = PilotWhatsAppIdentityBinding.objects.create(
            instance=CONFIG.instance, clinic=self.clinic, patient=self.case.patient,
            identity_kind="pn", identity_digest=identity_digest(CONFIG.instance, provider_identity),
            provenance="pilot_test_manual",
        )
        event = self.event(id="IN-PROVIDER-LOOKUP")
        event["data"]["key"].update({"remoteJid": short_pn, "remoteJidAlt": None})
        self.assertEqual(self.post(event).json(), {"status": "quarantined"})
        quarantined = PilotWhatsAppQuarantinedEvent.objects.get()
        self.assertEqual(quarantined.state, "pending")

        self.fake.resolve_whatsapp_number.return_value = provider_identity
        resolved = whatsapp.resolve_existing_invite_identity(self.invite_id, self.fake)
        quarantined.refresh_from_db()
        prior_binding.refresh_from_db()
        self.assertEqual(prior_binding.provenance, "pilot_test_manual")
        self.assertTrue(prior_binding.provider_number_digest)
        self.assertIsNotNone(prior_binding.provider_number_verified_at)
        self.assertEqual(resolved["reprocessed"], 1)
        self.assertEqual(quarantined.state, "reprocessed")
        self.assertEqual(quarantined.verified_binding.provenance, "pilot_test_manual")
        self.assertTrue(quarantined.verified_binding.provider_number_digest)
        incoming = PilotWhatsAppIncoming.objects.get()
        self.assertEqual(incoming.state, "pending")
        self.assertTrue(incoming.external_ai_identity_verified)

        with patch.object(whatsapp.ai_session_gate, "grant_after_whatsapp_acceptance") as grant:
            whatsapp.drain(self.fake)
        session = InterviewSession.objects.get(pk=self.invite().session_id)
        self.assertEqual((session.state, session.current_question), ("in_progress", "P1"))
        grant.assert_called_once_with(session.pk)
        self.assertEqual(self.invite().state, "accepted")
        self.assertEqual(self.invite().outbound_messages.filter(question_id="P1").count(), 1)
        self.fake.send_text.assert_called_once()

    def test_provider_resolved_short_pn_confirms_invitation_and_p1_send_receipts(self):
        short_pn = f"{RECIPIENT[:4]}{RECIPIENT[5:]}@s.whatsapp.net"
        identity = identities_from_key({"remoteJid": short_pn})[0]
        self.fake.resolve_whatsapp_number.return_value = identity
        self.fake.send_invite.return_value = SendReceipt(
            "OUT-INVITE-SHORT-PN", "pn_mismatch_or_noncanonical", False, (identity,),
        )
        self.fake.send_text.return_value = SendReceipt(
            "OUT-P1-SHORT-PN", "pn_mismatch_or_noncanonical", False, (identity,),
        )

        whatsapp.drain(self.fake)
        invite = self.invite()
        self.assertEqual(invite.state, "accepted")
        invitation_attempt = invite.delivery_attempts.get()
        self.assertEqual(invitation_attempt.provider_identity_result, "provider_lookup_match")

        event = self.event(id="IN-SHORT-PN-CONFIRMO")
        event["data"]["key"].update({"remoteJid": short_pn, "remoteJidAlt": None})
        self.assertEqual(self.post(event).json(), {"status": "recorded"})
        whatsapp.drain(self.fake)

        invite.refresh_from_db()
        session = InterviewSession.objects.get(pk=invite.session_id)
        outbound = PilotWhatsAppOutbound.objects.get(invite=invite, question_id="P1", kind="question")
        outbound_attempt = outbound.delivery_attempts.get()
        self.assertEqual((session.state, session.current_question), ("in_progress", "P1"))
        self.assertEqual(outbound.state, "accepted")
        self.assertEqual(outbound_attempt.provider_identity_result, "provider_lookup_match")

    def test_unresolved_provider_lookup_prevents_sending_invitation(self):
        self.fake.resolve_whatsapp_number.side_effect = TransportError(
            "identity_lookup_unresolved", category="identity_lookup_unresolved", stage="identity_lookup",
        )
        whatsapp.drain(self.fake)
        self.fake.send_invite.assert_not_called()
        self.assertEqual(self.invite().state, "pending")
        self.assertEqual(self.invite().delivery_attempts.get().stage, "identity_lookup")

    def test_conflicting_provider_pn_fields_are_quarantined_even_if_one_is_bound(self):
        whatsapp.drain(self.fake)
        identity = identities_from_key({"remoteJid": "5511999000101@s.whatsapp.net"})[0]
        self.assertTrue(PilotWhatsAppIdentityBinding.objects.filter(
            instance=CONFIG.instance, clinic=self.clinic, patient=self.case.patient,
            identity_kind="pn", identity_digest=identity_digest(CONFIG.instance, identity),
            provenance="provider_number_lookup",
        ).exists())
        event = self.event()
        event["data"]["key"].update({
            "remoteJid": "5511999000101@s.whatsapp.net",
            "remoteJidAlt": None,
            "senderPn": "5511999000202@s.whatsapp.net",
        })
        response = self.post(event)
        self.assertEqual(response.json(), {"status": "quarantined"})
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())
        self.assertEqual(self.snapshot()["state"], "awaiting_acceptance")

    def test_legacy_operator_flag_binding_does_not_resolve_a_sender(self):
        whatsapp.drain(self.fake)
        event = self.event()
        event["data"]["key"].update({"remoteJid": "123456789012345@lid", "remoteJidAlt": None})
        lid = identities_from_key(event["data"]["key"])[0]
        PilotWhatsAppIdentityBinding.objects.create(
            instance=CONFIG.instance, clinic=self.clinic, patient=self.case.patient,
            identity_kind="lid", identity_digest=identity_digest(CONFIG.instance, lid),
            provenance="operator_confirmed", verified_by=self.reception_user,
        )
        self.assertEqual(self.post(event).json(), {"status": "quarantined"})
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())

    def test_lid_binding_is_isolated_by_instance_and_clinic(self):
        from .models import Clinic
        identity = identities_from_key({"remoteJid": "123456789012345@lid"})[0]
        event = self.event()
        event["data"]["key"].update({"remoteJid": identity.value, "remoteJidAlt": None})
        whatsapp.drain(self.fake)

        PilotWhatsAppIdentityBinding.objects.create(
            instance="another-instance", clinic=self.clinic, patient=self.case.patient,
            identity_kind="lid", identity_digest=identity_digest("another-instance", identity),
            provenance="provider_pair",
        )
        self.assertEqual(self.post(event).json(), {"status": "quarantined"})
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())

        PilotWhatsAppQuarantinedEvent.objects.all().delete()
        other_clinic = Clinic.objects.create(name="Outra clínica fictícia")
        PilotWhatsAppIdentityBinding.objects.create(
            instance=CONFIG.instance, clinic=other_clinic, patient=self.case.patient,
            identity_kind="lid", identity_digest=identity_digest(CONFIG.instance, identity),
            provenance="provider_pair",
        )
        event["data"]["key"]["id"] = "IN-OTHER-CLINIC"
        self.assertEqual(self.post(event).json(), {"status": "quarantined"})
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())
        self.assertEqual(self.case.status, self.case.STATUS_NOT_STARTED)

    def test_provider_pair_from_first_invite_resolves_recurring_contact_in_same_clinic(self):
        provider_pair = identities_from_key({
            "remoteJid": f"{RECIPIENT}@s.whatsapp.net",
            "remoteJidAlt": "123456789012345@lid",
        })
        self.fake.send_invite.return_value = SendReceipt("OUT-RECURRENT-1", "paired_pn", True, provider_pair)
        whatsapp.drain(self.fake)
        self.assertEqual(PilotWhatsAppIdentityBinding.objects.filter(
            instance=CONFIG.instance, clinic=self.clinic, patient=self.case.patient,
            provenance="provider_pair",
        ).count(), 1)
        self.assertEqual(PilotWhatsAppIdentityBinding.objects.filter(
            instance=CONFIG.instance, clinic=self.clinic, patient=self.case.patient,
            provenance="provider_number_lookup",
        ).count(), 1)

        whatsapp.cancel_interview_session(
            self.current.session_id, actor=self.reception_user,
            expected_revision=InterviewSession.objects.get(pk=self.current.session_id).revision,
            reason="Encerramento de sessão fictícia de teste.",
        )
        next_case = Consultation.objects.create(
            slug="demo-contato-recorrente-segunda-consulta", clinic=self.clinic,
            doctor=self.doctor, patient=self.case.patient, scheduled_for=timezone.now(),
            status=Consultation.STATUS_NOT_STARTED,
        )
        session_id, invite_id = whatsapp.start_from_consultation(
            next_case.pk, actor=self.reception_user, recipient=RECIPIENT,
            config=CONFIG, send_authorized=True,
        )
        self.fake.send_invite.return_value = SendReceipt("OUT-RECURRENT-2", "paired_pn", True, provider_pair)
        whatsapp.drain(self.fake)
        response = {
            "event": "messages.upsert", "instance": CONFIG.instance,
            "data": {"key": {"id": "IN-RECURRENT-LID", "fromMe": False,
                               "remoteJid": "123456789012345@lid"},
                     "message": {"conversation": "CONFIRMO"},
                     "messageTimestamp": int(timezone.now().timestamp())},
        }
        self.assertEqual(self.post(response).json(), {"status": "recorded"})
        whatsapp.drain(self.fake)
        session = InterviewSession.objects.get(pk=session_id)
        self.assertEqual((session.state, session.current_question), ("in_progress", "P1"))
        self.assertTrue(PilotWhatsAppIncoming.objects.get(invite_id=invite_id).external_ai_identity_verified)

    def test_decline_closes_session_at_p0(self):
        whatsapp.drain(self.fake)
        self.assertEqual(self.post(self.event(decision="RECUSO")).status_code, 202)
        whatsapp.drain(self.fake)
        self.assertEqual(self.snapshot()["state"], "declined")
        self.assertIsNone(self.snapshot()["current_question"])

    def test_receipt_race_persists_early_reply_until_invite_is_accepted(self):
        whatsapp._claim(self.invite_id, CONFIG)
        self.assertEqual(self.post(self.event()).status_code, 202)
        whatsapp.drain(self.fake)
        self.assertEqual(PilotWhatsAppIncoming.objects.get().state, "pending")
        self.assertEqual(self.snapshot()["state"], "created")
        whatsapp._finalize(self.invite_id, "accepted", message_id="OUT-001")
        whatsapp.drain(self.fake)
        self.assertEqual(PilotWhatsAppIncoming.objects.get().state, "applied")
        self.assertEqual(self.snapshot()["current_question"], "P1")

    def test_webhook_sender_matches_invite_with_legacy_brazilian_national_number(self):
        PilotWhatsAppInvite.objects.filter(pk=self.invite_id).update(recipient="11999000101")
        whatsapp.drain(self.fake)
        event = self.event()
        event["data"]["key"]["remoteJid"] = "5511999000101@s.whatsapp.net"
        self.assertEqual(self.post(event).json(), {"status": "recorded"})
        whatsapp.drain(self.fake)
        self.assertEqual(self.snapshot()["current_question"], "P1")

    def test_recovered_acceptance_uses_validated_sender_pn_fallback(self):
        from .models import PilotWhatsAppDeliveryAttempt

        self.case.patient.phone = RECIPIENT
        self.case.patient.save(update_fields=["phone"])
        uncertain = TransportError("invalid_provider_response", category="invalid_provider_response", stage="send")
        self.fake.send_invite.side_effect = [uncertain, uncertain]
        whatsapp.drain(self.fake)
        whatsapp.recover_uncertain_invite(
            self.case.pk, actor=self.doctor_user, config=CONFIG, send_authorized=True,
        )
        whatsapp.drain(self.fake)
        self.assertEqual(self.invite().state, "uncertain")
        self.assertEqual(PilotWhatsAppDeliveryAttempt.objects.filter(invite=self.invite()).count(), 2)

        event = self.event(id="IN-SENDER-PN")
        event["data"]["key"].update({
            "remoteJid": "123456789012345@s.whatsapp.net",
            "remoteJidAlt": "123456789012346@s.whatsapp.net",
            "senderPn": f"{RECIPIENT}@s.whatsapp.net",
        })
        self.assertEqual(self.post(event).json(), {"status": "recorded"})
        whatsapp.drain(self.fake)
        self.assertEqual(PilotWhatsAppIncoming.objects.get().state, "applied")
        self.assertEqual(self.snapshot()["current_question"], "P1")
        self.assertEqual(self.invite().state, "accepted")
        self.fake.send_text.assert_called_once()

    def test_recovered_acceptance_uses_validated_brazilian_national_jid(self):
        self.case.patient.phone = RECIPIENT
        self.case.patient.save(update_fields=["phone"])
        uncertain = TransportError("invalid_provider_response", category="invalid_provider_response", stage="send")
        self.fake.send_invite.side_effect = [uncertain, uncertain]
        whatsapp.drain(self.fake)
        whatsapp.recover_uncertain_invite(
            self.case.pk, actor=self.doctor_user, config=CONFIG, send_authorized=True,
        )
        whatsapp.drain(self.fake)
        self.assertEqual(self.invite().state, "uncertain")

        event = self.event(id="IN-BR-NATIONAL-JID")
        national_jid = f"{RECIPIENT[2:]}@s.whatsapp.net"
        event["data"]["key"].update({"remoteJid": national_jid, "remoteJidAlt": national_jid})
        self.assertEqual(self.post(event).json(), {"status": "recorded"})
        whatsapp.drain(self.fake)
        self.assertEqual(PilotWhatsAppIncoming.objects.get().state, "applied")
        self.assertEqual(self.snapshot()["current_question"], "P1")
        self.assertEqual(self.invite().state, "accepted")
        self.fake.send_text.assert_called_once()

    def test_retries_deduplicate_and_never_replace_conflicting_content(self):
        whatsapp.drain(self.fake)
        event = self.event()
        self.assertEqual(self.post(event).json(), {"status": "recorded"})
        self.assertEqual(self.post(event).json(), {"status": "duplicate"})
        event["data"]["message"]["conversation"] = "RECUSO"
        self.assertEqual(self.post(event).json(), {"status": "conflict"})
        whatsapp.drain(self.fake)
        whatsapp.drain(self.fake)
        self.assertEqual(PilotWhatsAppIncoming.objects.count(), 1)
        self.assertEqual(self.snapshot()["state"], "in_progress")
        self.fake.send_invite.assert_called_once()

    def test_accepts_plain_consent_from_the_allowed_private_jid(self):
        whatsapp.drain(self.fake)
        invalid = [
            ("instance", "outra-instancia"),
            ("event", "send.message"),
            ("key", {"fromMe": False, "id": "IN-001", "remoteJid": "15550100002@s.whatsapp.net"}),
            ("key", {"fromMe": False, "id": "IN-001", "remoteJid": "123@g.us",
                     "remoteJidAlt": f"{RECIPIENT}@s.whatsapp.net"}),
            ("message", {"conversation": "Sim, aceito."}),
            ("message", {"conversation": "ACEITO 0123456789AA"}),
            ("messageTimestamp", 1),
        ]
        for index, (field, value) in enumerate(invalid):
            event = self.event()
            event["data"]["key"]["id"] = f"IN-INVALID-{index}"
            if field in {"instance", "event"}:
                event[field] = value
            else:
                event["data"][field] = value
            with self.subTest(field=field):
                result = self.post(event).json()["status"]
                self.assertIn(result, {"ignored", "quarantined"})
        self.assertEqual(self.post(self.event(from_me=True)).json(), {"status": "ignored"})
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())

    def test_webhook_authentication_body_limit_and_strict_json(self):
        whatsapp.drain(self.fake)
        self.assertEqual(self.post(self.event(), secret="incorrect").status_code, 403)
        self.assertEqual(self.post(b"x" * (whatsapp.MAX_WEBHOOK_BYTES + 1)).status_code, 413)
        self.assertEqual(self.post(b'{"instance":"one","instance":"two"}').status_code, 400)
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())

    def test_second_decision_does_not_override_resolved_p0(self):
        whatsapp.drain(self.fake)
        self.assertEqual(self.post(self.event()).status_code, 202)
        self.assertEqual(self.post(self.event(decision="RECUSO", id="IN-002")).status_code, 202)
        whatsapp.drain(self.fake)
        self.assertEqual(list(PilotWhatsAppIncoming.objects.order_by("pk").values_list("state", flat=True)),
                         ["applied", "recorded"])
        self.assertEqual(self.snapshot()["state"], "in_progress")

    def test_timeout_after_request_is_uncertain_and_never_resent(self):
        self.fake.send_invite.side_effect = TransportError("provider_unavailable")
        whatsapp.drain(self.fake)
        whatsapp.drain(self.fake)
        self.assertEqual(self.invite().state, "uncertain")
        self.fake.send_invite.assert_called_once()
        self.assertEqual(self.snapshot()["state"], "created")

    def test_worker_interruption_keeps_outcome_uncertain(self):
        whatsapp._claim(self.invite_id, CONFIG)
        PilotWhatsAppInvite.objects.filter(pk=self.invite_id).update(
            started_at=timezone.now() - whatsapp.CLAIM_TIMEOUT - timedelta(seconds=1),
        )
        whatsapp.drain(self.fake)
        self.assertEqual(self.invite().state, "uncertain")
        self.assertEqual(self.invite().failure_code, "interrupted_send")
        self.fake.send_invite.assert_not_called()

    def test_disconnected_checks_retry_safely_before_any_send(self):
        self.fake.state.return_value = "close"
        for _ in range(3):
            whatsapp.drain(self.fake)
            PilotWhatsAppInvite.objects.filter(pk=self.invite_id).update(available_at=timezone.now())
        self.assertEqual((self.invite().state, self.invite().attempts), ("failed", 3))
        self.fake.send_invite.assert_not_called()

    def test_cancelled_session_never_reaches_outbound_http(self):
        self.operate("cancel", reason="Cancelamento fictício.")
        whatsapp.drain(self.fake)
        self.assertEqual(self.invite().state, "cancelled")
        self.fake.state.assert_not_called()
        self.fake.send_invite.assert_not_called()

    def test_atomic_cancel_deactivates_pending_invite_and_outbound_without_deleting_history(self):
        pending = PilotWhatsAppOutbound.objects.create(
            invite=self.invite(), idempotency_key="cancel-pending-1", revision=0,
            question_id="P0", kind="question", text="Texto de teste fictício.",
        )
        result = whatsapp.cancel_interview_session(
            self.current.session_id, actor=self.reception_user,
            expected_revision=self.current.revision, reason="Consulta fictícia encerrada.",
        )
        session = InterviewSession.objects.get(pk=self.current.session_id)
        invite = self.invite()
        pending.refresh_from_db()
        self.assertEqual((result["status"], session.state), ("cancelled", "cancelled"))
        self.assertEqual((invite.state, invite.active, invite.failure_code),
                         ("cancelled", False, "session_cancelled"))
        self.assertEqual((pending.state, pending.failure_code), ("cancelled", "session_cancelled"))
        self.assertTrue(InterviewEvent.objects.filter(session=session, kind="cancel").exists())
        self.assertEqual(PilotWhatsAppInvite.objects.count(), 1)
        whatsapp.drain(self.fake)
        self.fake.send_invite.assert_not_called()
        self.fake.send_text.assert_not_called()

    def test_atomic_cancel_preserves_accepted_receipts_and_is_idempotent(self):
        self.assertIsNotNone(whatsapp._claim(self.invite_id, CONFIG))
        whatsapp._finalize(self.invite_id, "accepted", message_id="FAKE-INVITE-RECEIPT")
        invite = self.invite()
        self.assertEqual(invite.state, "accepted")
        session = InterviewSession.objects.get(pk=self.current.session_id)
        progress = interview.record_whatsapp_agreement(
            session.pk, actor=self.doctor_user, expected_revision=session.revision,
            source_text="aceito", accepted=True, channel_event_id=None,
        )
        outbound_id = whatsapp._queue_outbound(invite, progress)
        outbound = PilotWhatsAppOutbound.objects.get(pk=outbound_id)
        outbound.state, outbound.provider_message_id = "accepted", "FAKE-QUESTION-RECEIPT"
        outbound.save(update_fields=["state", "provider_message_id"])

        first = whatsapp.cancel_interview_session(
            session.pk, actor=self.reception_user, expected_revision=progress.revision,
            reason="Encerramento explícito fictício.",
        )
        event_count = InterviewEvent.objects.filter(session=session, kind="cancel").count()
        second = whatsapp.cancel_interview_session(
            session.pk, actor=self.reception_user, expected_revision=progress.revision,
            reason="Repetição idempotente.",
        )
        invite.refresh_from_db()
        outbound.refresh_from_db()
        self.assertEqual((first["status"], second["status"]), ("cancelled", "already_cancelled"))
        self.assertEqual(InterviewEvent.objects.filter(session=session, kind="cancel").count(), event_count)
        self.assertEqual((invite.state, invite.active, invite.provider_message_id),
                         ("accepted", False, "FAKE-INVITE-RECEIPT"))
        self.assertEqual((outbound.state, outbound.provider_message_id),
                         ("accepted", "FAKE-QUESTION-RECEIPT"))

    def test_cancel_preserves_uncertain_invite_receipt_but_deactivates_it(self):
        PilotWhatsAppInvite.objects.filter(pk=self.invite_id).update(
            state="uncertain", provider_message_id="FAKE-UNCERTAIN-RECEIPT",
        )
        result = whatsapp.cancel_interview_session(
            self.current.session_id, actor=self.reception_user,
            expected_revision=self.current.revision, reason="Encerramento de teste.",
        )
        invite = self.invite()
        self.assertEqual(result["status"], "cancelled")
        self.assertEqual((invite.state, invite.active, invite.provider_message_id),
                         ("uncertain", False, "FAKE-UNCERTAIN-RECEIPT"))

    def test_cancel_refuses_inflight_dispatch_without_partial_changes(self):
        PilotWhatsAppOutbound.objects.create(
            invite=self.invite(), idempotency_key="cancel-sending-1", revision=0,
            question_id="P0", kind="question", text="Texto de teste fictício.", state="sending",
            started_at=timezone.now(),
        )
        with self.assertRaisesMessage(whatsapp.ChannelError, "dispatch_in_progress"):
            whatsapp.cancel_interview_session(
                self.current.session_id, actor=self.reception_user,
                expected_revision=self.current.revision, reason="Encerramento de teste.",
            )
        session = InterviewSession.objects.get(pk=self.current.session_id)
        invite = self.invite()
        self.assertEqual(session.state, "created")
        self.assertEqual((invite.state, invite.active), ("pending", True))
        self.assertFalse(InterviewEvent.objects.filter(session=session, kind="cancel").exists())

    def test_cancel_requires_scoped_operator_and_current_revision(self):
        with self.assertRaises(PermissionDenied):
            whatsapp.cancel_interview_session(
                self.current.session_id, actor=self.admin_user,
                expected_revision=self.current.revision, reason="Sem vínculo clínico.",
            )
        with self.assertRaises(interview.InterviewError) as error:
            whatsapp.cancel_interview_session(
                self.current.session_id, actor=self.reception_user,
                expected_revision=self.current.revision + 1, reason="Revisão desatualizada.",
            )
        self.assertEqual(error.exception.code, "stale_revision")
        self.assertEqual(self.invite().state, "pending")
        self.assertEqual(InterviewSession.objects.get(pk=self.current.session_id).state, "created")

    def test_cancellation_management_command_is_read_only_by_default_and_masks_phone(self):
        output = StringIO()
        call_command(
            "cancel_pilot_interview", str(self.current.session_id), actor=self.reception_user.username,
            stdout=output,
        )
        report = output.getvalue()
        self.assertIn("Dry-run concluído", report)
        self.assertIn("Clínica fictícia E3", report)
        self.assertNotIn(RECIPIENT, report)
        self.assertEqual(self.invite().state, "pending")
        self.assertEqual(InterviewSession.objects.get(pk=self.current.session_id).state, "created")

    def test_new_consultation_same_patient_gets_new_generic_two_session_and_invite(self):
        whatsapp.cancel_interview_session(
            self.current.session_id, actor=self.reception_user,
            expected_revision=self.current.revision, reason="Encerramento fictício anterior.",
        )
        new_case = Consultation.objects.create(
            slug="demo-mesmo-paciente-nova-consulta", clinic=self.clinic, doctor=self.doctor,
            patient=self.case.patient, scheduled_for=timezone.now(), status=Consultation.STATUS_NOT_STARTED,
        )
        session_id, invite_id = whatsapp.start_from_consultation(
            new_case.pk, actor=self.reception_user, recipient=RECIPIENT,
            config=CONFIG, send_authorized=True,
        )
        session = InterviewSession.objects.get(pk=session_id)
        old_invite = self.invite()
        new_invite = PilotWhatsAppInvite.objects.get(pk=invite_id)
        self.assertNotEqual(session.pk, self.current.session_id)
        self.assertEqual(session.script["script"]["version"], "generic-2")
        self.assertIsNone(session.previous_session_id)
        self.assertEqual((old_invite.active, old_invite.state), (False, "cancelled"))
        self.assertEqual((new_invite.active, new_invite.state), (True, "pending"))
        self.assertEqual(PilotWhatsAppInvite.objects.filter(session_id=session_id).count(), 1)

    def _accept_for_routing_test(self, invite_id, session_id):
        self.assertIsNotNone(whatsapp._claim(invite_id, CONFIG))
        whatsapp._finalize(invite_id, "accepted", message_id=f"FAKE-INVITE-{invite_id}")
        session = InterviewSession.objects.get(pk=session_id)
        return interview.record_whatsapp_agreement(
            session.pk, actor=self.doctor_user, expected_revision=session.revision,
            source_text="aceito", accepted=True, channel_event_id=None,
        )

    def test_old_timestamp_is_rejected_for_the_new_active_invite(self):
        whatsapp.cancel_interview_session(
            self.current.session_id, actor=self.reception_user,
            expected_revision=self.current.revision, reason="Encerramento fictício anterior.",
        )
        new_case = Consultation.objects.create(
            slug="demo-mesmo-paciente-novo-horario", clinic=self.clinic, doctor=self.doctor,
            patient=self.case.patient, scheduled_for=timezone.now(), status=Consultation.STATUS_NOT_STARTED,
        )
        session_id, invite_id = whatsapp.start_from_consultation(
            new_case.pk, actor=self.reception_user, recipient=RECIPIENT,
            config=CONFIG, send_authorized=True,
        )
        self._accept_for_routing_test(invite_id, session_id)
        new_invite = PilotWhatsAppInvite.objects.get(pk=invite_id)
        payload = self.event(id="IN-STALE-BEFORE-NEW-INVITE")
        payload["data"]["message"] = {"conversation": "Relato livre fictício antigo."}
        payload["data"]["messageTimestamp"] = int(new_invite.started_at.timestamp()) - 1
        self.assertEqual(whatsapp.receive_webhook(json.dumps(payload).encode(), CONFIG), "ignored")
        self.assertFalse(PilotWhatsAppIncoming.objects.filter(identity="IN-STALE-BEFORE-NEW-INVITE").exists())

    def test_new_invite_for_same_active_recipient_is_rejected_before_dispatch(self):
        self._accept_for_routing_test(self.invite_id, self.current.session_id)
        second_case = Consultation.objects.create(
            slug="demo-mesmo-paciente-consulta-paralela", clinic=self.clinic, doctor=self.doctor,
            patient=self.case.patient, scheduled_for=timezone.now(), status=Consultation.STATUS_NOT_STARTED,
        )
        with self.assertRaisesRegex(whatsapp.ChannelError, "active_interview_conflict"):
            whatsapp.start_from_consultation(
                second_case.pk, actor=self.reception_user, recipient=RECIPIENT,
                config=CONFIG, send_authorized=True,
            )
        self.assertFalse(InterviewSession.objects.filter(consultation=second_case).exists())
        self.assertEqual(PilotWhatsAppInvite.objects.count(), 1)

    def test_ambiguous_confirm_is_quarantined_then_applied_after_other_appointment_cancel(self):
        whatsapp.drain(self.fake)
        first = self.invite()
        self.assertEqual(first.state, "accepted")
        second_case = Consultation.objects.create(
            slug="demo-mesmo-paciente-legado-paralelo", clinic=self.clinic, doctor=self.doctor,
            patient=self.case.patient, scheduled_for=timezone.now() + timedelta(days=1),
            status=Consultation.STATUS_NOT_STARTED,
        )
        second_progress = interview.create_session(second_case.pk, actor=self.reception_user)
        second_invite = PilotWhatsAppInvite.objects.create(
            session_id=second_progress.session_id, operator=self.reception_user, instance=CONFIG.instance,
            recipient=RECIPIENT, expected_revision=second_progress.revision,
            state="pending", started_at=timezone.now(),
        )
        event = self.event(id="IN-AMBIGUOUS-CONFIRMO")
        event["data"]["message"] = {"conversation": "CONFIRMO"}
        result = whatsapp.receive_webhook(json.dumps(event).encode(), CONFIG)
        self.assertEqual(result, "quarantined")
        quarantine = PilotWhatsAppQuarantinedEvent.objects.get()
        self.assertEqual(quarantine.provenance, "ambiguous_active_recipient")
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())

        aurora_services.cancel_appointment(
            actor=self.reception_user, clinics=[self.clinic], appointment_id=second_case.pk,
        )
        second_invite.refresh_from_db()
        self.assertEqual((second_invite.active, second_invite.state), (False, "cancelled"))
        whatsapp.drain(self.fake)

        quarantine.refresh_from_db()
        incoming = PilotWhatsAppIncoming.objects.get(correlation_digest=quarantine.event_digest)
        incoming.refresh_from_db()
        first_session = InterviewSession.objects.get(pk=first.session_id)
        self.assertEqual((quarantine.state, incoming.state), ("reprocessed", "applied"))
        self.assertEqual((first_session.state, first_session.current_question), ("in_progress", "P1"))
        self.assertEqual(first.outbound_messages.filter(question_id="P1", state="accepted").count(), 1)

    def test_quarantine_expiry_erases_payload_and_preserves_protected_audit_metadata(self):
        now = timezone.now()
        event = PilotWhatsAppQuarantinedEvent.objects.create(
            event_digest="f" * 64, instance=CONFIG.instance, encrypted_payload=encrypt_payload(
                {"text": "CONFIRMO DADO FICTÍCIO"},
            ), expires_at=now - timedelta(seconds=1), received_at=now - timedelta(hours=25),
        )
        proof = PilotWhatsAppIdentityProof.objects.create(
            event=event, instance=CONFIG.instance, clinic=self.clinic, patient=self.case.patient,
            identity_digest="a" * 64, challenge_digest="b" * 64,
            requested_by=self.reception_user, expires_at=now + timedelta(hours=1),
        )
        self.assertEqual(whatsapp.expire_quarantined_events(), 1)
        event.refresh_from_db()
        proof.refresh_from_db()
        self.assertEqual(event.state, "expired")
        self.assertEqual(event.encrypted_payload, "")
        self.assertEqual((event.event_digest, event.instance, event.received_at),
                         ("f" * 64, CONFIG.instance, now - timedelta(hours=25)))
        self.assertEqual(proof.event_id, event.pk)

    def test_duplicate_queue_request_never_creates_a_replacement(self):
        duplicate_id = whatsapp.queue_invite(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
            recipient=RECIPIENT, config=CONFIG,
        )
        self.assertEqual(duplicate_id, self.invite_id)
        self.assertEqual(PilotWhatsAppInvite.objects.count(), 1)

    def test_unverified_provider_destination_keeps_invite_uncertain_with_message_id(self):
        self.fake.send_invite.return_value = SendReceipt("OUT-UNVERIFIED", "lid_unresolved", False)
        whatsapp.drain(self.fake)
        invite = self.invite()
        attempt = invite.delivery_attempts.get()
        self.assertEqual((invite.state, invite.provider_message_id), ("uncertain", "OUT-UNVERIFIED"))
        self.assertEqual((attempt.provider_identity_result, attempt.error_category),
                         ("lid_unresolved", "provider_recipient_unverified"))


class EvolutionClientTests(TestCase):
    def test_whatsapp_numbers_lookup_returns_exact_provider_jid_without_phone_heuristics(self):
        client = EvolutionClient(CONFIG)
        short_pn = f"{RECIPIENT[:4]}{RECIPIENT[5:]}"
        response = [{"exists": True, "number": RECIPIENT, "jid": f"{short_pn}@s.whatsapp.net"}]
        with patch.object(client, "_request", return_value=response) as request:
            identity = client.resolve_whatsapp_number(RECIPIENT)
        self.assertEqual(request.call_args.args[0], f"/chat/whatsappNumbers/{CONFIG.instance}")
        self.assertEqual(request.call_args.args[1], {"numbers": [RECIPIENT]})
        self.assertEqual((identity.kind, identity.phone), ("pn", None))
        self.assertEqual(len(identity.value.split("@")[0]), len(RECIPIENT) - 1)

    def test_whatsapp_numbers_lookup_rejects_nonmatching_provider_result(self):
        client = EvolutionClient(CONFIG)
        response = [{"exists": True, "number": "5511999000102", "jid": "551199000102@s.whatsapp.net"}]
        with patch.object(client, "_request", return_value=response):
            with self.assertRaises(TransportError) as captured:
                client.resolve_whatsapp_number(RECIPIENT)
        self.assertEqual(captured.exception.stage, "identity_lookup")

    def test_configure_sets_only_the_authenticated_internal_callback(self):
        client = EvolutionClient(CONFIG)
        configured = {"url": client.webhook_url, "enabled": True, "events": ["MESSAGES_UPSERT"],
                      "headers": {client.webhook_header: CONFIG.webhook_secret}}
        with patch.object(client, "_request", side_effect=[[], {}, {}, configured]) as request:
            client.configure()
        webhook_call = request.call_args_list[2].args
        self.assertEqual(webhook_call[0], f"/webhook/set/{CONFIG.instance}")
        self.assertEqual(webhook_call[1]["webhook"]["headers"], configured["headers"])
        self.assertFalse(webhook_call[1]["webhook"]["base64"])

    def test_send_validates_private_conversation_and_provider_id(self):
        client = EvolutionClient(CONFIG)
        receipt = {"key": {"remoteJid": f"{RECIPIENT}@s.whatsapp.net", "fromMe": True, "id": "OUT-001"}}
        with patch.object(client, "_request", return_value=receipt) as request:
            accepted = client.send_invite(RECIPIENT, "Olá, paciente fictício. Responda CONFIRMO ou RECUSO.")
            self.assertEqual(accepted, SendReceipt("OUT-001", "exact_pn", True))
        invite_text = request.call_args.args[1]["text"]
        self.assertEqual(invite_text, "Olá, paciente fictício. Responda CONFIRMO ou RECUSO.")
        receipt["key"]["remoteJid"] = "15550100002@s.whatsapp.net"
        with patch.object(client, "_request", return_value=receipt):
            uncertain = client.send_invite(RECIPIENT, "mensagem fictícia")
        self.assertFalse(uncertain.recipient_verified)
        self.assertEqual(uncertain.recipient_identity, "pn_mismatch_or_noncanonical")

    def test_send_accepts_lid_response_when_provider_alternate_matches_exact_phone(self):
        client = EvolutionClient(CONFIG)
        response = {"key": {"remoteJid": "123456789012345@lid",
                            "remoteJidAlt": f"{RECIPIENT}@s.whatsapp.net",
                            "fromMe": True, "id": "OUT-LID"}}
        with patch.object(client, "_request", return_value=response):
            receipt = client.send_text(RECIPIENT, "mensagem fictícia")
        self.assertEqual(receipt, SendReceipt("OUT-LID", "paired_pn", True))

    def test_evolution_send_text_normalizes_brazilian_recipient_before_payload(self):
        client = EvolutionClient(CONFIG)
        receipt = {"key": {"remoteJid": f"{RECIPIENT}@s.whatsapp.net", "fromMe": True, "id": "OUT-BR"}}
        with patch.object(client, "_request", return_value=receipt) as request:
            client.send_text("(11) 99900-0101", "Mensagem fictícia")
        self.assertEqual(request.call_args.args[1]["number"], "5511999000101")

    def test_http_error_keeps_status_stage_and_safe_structured_category(self):
        client = EvolutionClient(CONFIG)
        body = b'{"error":{"code":"INVALID_NUMBER","message":"private provider text"}}'
        http_error = HTTPError("http://evolution.invalid", 400, "bad request", {}, io.BytesIO(body))
        with patch.object(client.opener, "open", side_effect=http_error):
            with self.assertRaises(TransportError) as captured:
                client._request("/message/sendText/instance", {"number": RECIPIENT}, stage="send")
        self.assertEqual(captured.exception.status, 400)
        self.assertEqual(captured.exception.stage, "send")
        self.assertEqual(captured.exception.category, "invalid_recipient")
        self.assertNotIn("private provider text", str(captured.exception))
