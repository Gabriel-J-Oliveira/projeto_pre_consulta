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

from . import interview, whatsapp
from .models import (Consultation, InterviewEvent, InterviewSession, PilotWhatsAppIdentityBinding, PilotWhatsAppIncoming,
                     PilotWhatsAppInvite, PilotWhatsAppQuarantinedEvent,
                     PilotWhatsAppIdentityProof, PilotWhatsAppTestIdentityLink,
                     PilotWhatsAppTestContactAuthorization, PilotWhatsAppInvitationIdentityLink,
                     PilotWhatsAppOutbound)
from .test_interview import DemoActors
from .whatsapp_evolution import EvolutionClient, EvolutionConfig, SendReceipt, TransportError
from .whatsapp_identity import event_digest, identities_from_key, identity_digest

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
        self.case.patient.phone = RECIPIENT
        self.case.patient.save(update_fields=["phone"])
        self.invite_id = whatsapp.queue_invite(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
            recipient=f"+{RECIPIENT}", config=CONFIG,
        )

    def invite(self):
        return PilotWhatsAppInvite.objects.get(pk=self.invite_id)

    def event(self, *, decision="ACEITO", id="IN-001", alternate=False, from_me=False):
        invite = self.invite()
        return {
            "event": "messages.upsert", "instance": CONFIG.instance,
            "data": {
                "key": {"id": id, "fromMe": from_me,
                        "remoteJid": "7@lid" if alternate else f"{RECIPIENT}@s.whatsapp.net",
                        "remoteJidAlt": f"{RECIPIENT}@s.whatsapp.net" if alternate else None},
                "message": {"conversation": f"{decision} {invite.reply_code}"},
                "messageTimestamp": int(timezone.now().timestamp()),
            },
        }

    def post(self, payload, *, secret=CONFIG.webhook_secret):
        with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
            return self.client.post(PATH, payload, content_type="application/json",
                                    headers={"X-Pilot-Webhook-Secret": secret})

    def test_identity_operations_report_disabled_without_polling_error_when_evolution_is_unconfigured(self):
        self.client.force_login(self.reception_user)
        with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=None):
            response = self.client.get("/recepcao/api/whatsapp/verificacoes-identidade/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "disabled", "events": []})

    def test_invite_and_reply_advance_to_p1_and_preserve_channel_evidence(self):
        whatsapp.drain(self.fake)
        self.fake.send_invite.assert_called_once_with(RECIPIENT, self.invite().reply_code)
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
        for sensitive in (RECIPIENT, self.invite().reply_code, event["data"]["key"]["id"]):
            self.assertNotIn(sensitive, trace)
        evidence = InterviewEvent.objects.get(pk=snapshot["answers"][0]["references"][0]["source_id"])
        self.assertEqual(evidence.data["channel_event_id"], stored.pk)
        self.assertEqual(evidence.data["origin"], "whatsapp_evolution")
        binding = PilotWhatsAppIdentityBinding.objects.get(instance=CONFIG.instance)
        self.assertEqual((binding.identity_kind, binding.provenance, binding.patient_id),
                         ("lid", "provider_pair", self.case.patient_id))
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
        self.assertEqual(self.post(payload).json(), {"status": "ignored"})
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
        second_invite_id = whatsapp.queue_invite(
            second_session.session_id, actor=self.doctor_user, expected_revision=second_session.revision,
            recipient=RECIPIENT, config=CONFIG,
        )
        self.fake.send_invite.side_effect = TransportError("provider_unavailable")
        whatsapp.drain(self.fake)
        payload = self.event(id="IN-AMBIGUOUS-CONFIRMO")
        payload["data"]["message"] = {"conversation": "CONFIRMO"}
        response = self.post(payload)
        self.assertEqual(response.json(), {"status": "ignored"})
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())
        self.assertEqual(self.snapshot()["state"], "created")
        self.assertEqual(InterviewSession.objects.get(pk=second_session.session_id).state, "created")
        self.assertEqual(PilotWhatsAppInvite.objects.get(pk=second_invite_id).state, "uncertain")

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

    def test_homologation_reception_button_reuses_same_patient_binding_and_replays_p1(self):
        from django.urls import reverse
        event = self._create_uncertain_quarantined_acceptance("IN-HOMOLOGATION-BUTTON")
        identity = identities_from_key(whatsapp.decrypt_payload(event.encrypted_payload)["key"])[0]
        existing_binding = PilotWhatsAppIdentityBinding.objects.create(
            instance=CONFIG.instance, clinic=self.clinic, patient=self.case.patient,
            identity_kind="pn", identity_digest=identity_digest(CONFIG.instance, identity),
            provenance="pilot_test_manual", verified_by=self.admin_user,
        )
        PilotWhatsAppTestContactAuthorization.objects.create(
            consultation=self.case, patient=self.case.patient, clinic=self.clinic,
            instance=CONFIG.instance, authorized_by=self.reception_user, participant_authorized=True,
        )
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.reception_user)
        env = {
            "PILOT_WA_TEST_IDENTITY_LINK_ENABLED": "true",
            "PILOT_WA_TEST_AUTOMATION_ENABLED": "true",
            "PILOT_WA_TEST_ALLOWED_PATIENT_IDS": str(self.case.patient_id),
            "PRECONSULTA_DEPLOYMENT_ENV": "homologation",
        }
        with patch.dict(os.environ, env, clear=False):
            with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
                url = reverse("recepcao:whatsapp_homologation_acceptance_operations")
                queue = client.get(url)
                self.assertEqual(queue.status_code, 200)
                item = queue.json()["events"][0]
                self.assertEqual((item["event"], item["patient"], item["clinic"]),
                                 (event.pk, self.case.patient_id, self.clinic.pk))
                self.assertNotIn(RECIPIENT, json.dumps(item))
                post_url = reverse("recepcao:whatsapp_homologation_acceptance_continue")
                rejected_csrf = client.post(post_url, data=json.dumps({"event": event.pk, "confirm": True}),
                                            content_type="application/json")
                self.assertEqual(rejected_csrf.status_code, 403)
                csrf = client.get(reverse("aurora-home"))
                token = client.cookies["csrftoken"].value
                response = client.post(post_url, data=json.dumps({"event": event.pk, "confirm": True}),
                                       content_type="application/json", HTTP_X_CSRFTOKEN=token)
                self.assertEqual(response.status_code, 202)
                self.assertEqual(response.json()["status"], "recorded")
                event.refresh_from_db()
                self.assertEqual(event.state, "reprocessed")
                audit = PilotWhatsAppTestIdentityLink.objects.get(event=event)
                self.assertEqual(audit.binding_id, existing_binding.pk)
                self.assertEqual((audit.operator_id, audit.patient_id, audit.clinic_id),
                                 (self.reception_user.pk, self.case.patient_id, self.clinic.pk))
                self.assertEqual(audit.justification, "homologation_one_click_allowlisted_test")
                self.assertEqual(self.snapshot()["state"], "created")
                whatsapp.drain(self.fake)
                self.assertEqual(PilotWhatsAppIncoming.objects.get().state, "applied")
                self.assertEqual((self.snapshot()["state"], self.snapshot()["current_question"]),
                                 ("in_progress", "P1"))
                self.assertEqual(self.invite().outbound_messages.filter(question_id="P1").count(), 1)
                self.fake.send_text.assert_called_once()
                duplicate = client.post(post_url, data=json.dumps({"event": event.pk, "confirm": True}),
                                        content_type="application/json", HTTP_X_CSRFTOKEN=token)
                self.assertEqual(duplicate.status_code, 409)

    def test_homologation_button_can_reprocess_code_free_confirmo_from_quarantine(self):
        event = self._create_uncertain_quarantined_acceptance(
            "IN-HOMOLOGATION-PLAIN", reply_text=" CONFIRMO ",
        )
        PilotWhatsAppTestContactAuthorization.objects.create(
            consultation=self.case, patient=self.case.patient, clinic=self.clinic,
            instance=CONFIG.instance, authorized_by=self.reception_user, participant_authorized=True,
        )
        env = {
            "PILOT_WA_TEST_IDENTITY_LINK_ENABLED": "true",
            "PILOT_WA_TEST_AUTOMATION_ENABLED": "true",
            "PILOT_WA_TEST_ALLOWED_PATIENT_IDS": str(self.case.patient_id),
            "PRECONSULTA_DEPLOYMENT_ENV": "homologation",
        }
        with patch.dict(os.environ, env, clear=False):
            self.assertEqual(whatsapp.continue_homologation_acceptance(
                event.pk, actor=self.reception_user, config=CONFIG,
            ), "recorded")
            whatsapp.drain(self.fake)
        event.refresh_from_db()
        self.assertEqual(event.state, "reprocessed")
        self.assertEqual(PilotWhatsAppIncoming.objects.get().state, "applied")
        self.assertEqual((self.snapshot()["state"], self.snapshot()["current_question"]),
                         ("in_progress", "P1"))
        self.assertEqual(self.invite().outbound_messages.filter(question_id="P1").count(), 1)

    def test_new_homologation_action_is_closed_in_production(self):
        from django.urls import reverse
        event = self._create_uncertain_quarantined_acceptance("IN-HOMOLOGATION-LOCKED")
        PilotWhatsAppTestContactAuthorization.objects.create(
            consultation=self.case, patient=self.case.patient, clinic=self.clinic,
            instance=CONFIG.instance, authorized_by=self.reception_user, participant_authorized=True,
        )
        client = Client()
        client.force_login(self.reception_user)
        with patch.dict(os.environ, {
                "PILOT_WA_TEST_IDENTITY_LINK_ENABLED": "true",
                "PILOT_WA_TEST_AUTOMATION_ENABLED": "true",
                "PILOT_WA_TEST_ALLOWED_PATIENT_IDS": str(self.case.patient_id),
                "PRECONSULTA_DEPLOYMENT_ENV": "production",
        }, clear=False):
            with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
                response = client.get(reverse("recepcao:whatsapp_homologation_acceptance_operations"))
        self.assertEqual(response.status_code, 404)
        event.refresh_from_db()
        self.assertEqual(event.state, "pending")
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())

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
        self.assertNotIn(self.invite().reply_code, quarantined.encrypted_payload)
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

    def test_conflicting_provider_pn_fields_are_quarantined_even_if_one_is_bound(self):
        whatsapp.drain(self.fake)
        identity = identities_from_key({"remoteJid": "5511999000101@s.whatsapp.net"})[0]
        PilotWhatsAppIdentityBinding.objects.create(
            instance=CONFIG.instance, clinic=self.clinic, patient=self.case.patient,
            identity_kind="pn", identity_digest=identity_digest(CONFIG.instance, identity),
            provenance="provider_pair",
        )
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

    def test_quarantined_event_requires_provider_proof_before_replay(self):
        self.fake.send_invite.side_effect = TransportError("provider_unavailable")
        whatsapp.drain(self.fake)
        event = self.event()
        event["data"]["key"].update({"remoteJid": "123456789012345@lid", "remoteJidAlt": None})
        response = self.post(event)
        self.assertEqual(response.json(), {"status": "quarantined"})
        quarantined = PilotWhatsAppQuarantinedEvent.objects.get()
        with self.assertRaises(whatsapp.ChannelError):
            whatsapp.verify_and_reprocess_quarantined_event(
                quarantined.pk, actor=self.reception_user, patient_id=self.case.patient_id,
                clinic_id=self.clinic.pk,
            )
        # A naked operator flag is no longer a proof mechanism or accepted input.
        with self.assertRaises(TypeError):
            whatsapp.verify_and_reprocess_quarantined_event(
                quarantined.pk, actor=self.reception_user, patient_id=self.case.patient_id,
                clinic_id=self.clinic.pk, confirmation_method="independent_contact",
            )
        lid = identities_from_key({"remoteJid": "123456789012345@lid"})[0]
        PilotWhatsAppIdentityBinding.objects.create(
            instance=CONFIG.instance, clinic=self.clinic, patient=self.case.patient,
            identity_kind="lid", identity_digest=identity_digest(CONFIG.instance, lid),
            provenance="provider_pair",
        )
        result = whatsapp.verify_and_reprocess_quarantined_event(
            quarantined.pk, actor=self.reception_user, patient_id=self.case.patient_id,
            clinic_id=self.clinic.pk,
        )
        self.assertEqual(result, "recorded")
        quarantined.refresh_from_db()
        self.assertEqual(quarantined.state, "reprocessed")
        self.assertEqual(quarantined.processed_by_id, self.reception_user.pk)
        self.assertEqual(PilotWhatsAppIdentityBinding.objects.get().provenance, "provider_pair")
        self.assertEqual(PilotWhatsAppIncoming.objects.count(), 1)
        incoming = PilotWhatsAppIncoming.objects.get()
        self.assertEqual(incoming.correlation_digest, quarantined.event_digest)
        whatsapp.drain(self.fake)
        self.assertEqual(self.snapshot()["current_question"], "P1")
        self.assertEqual(self.invite().outbound_messages.get().correlation_digest,
                         quarantined.event_digest)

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

    def test_voice_challenge_audits_and_reprocesses_original_quarantined_pn(self):
        whatsapp.drain(self.fake)
        event = self.event(id="IN-VOICE-PROOF")
        event["data"]["key"].update({
            "remoteJid": "551199000101@s.whatsapp.net",
            "remoteJidAlt": "551199000101@s.whatsapp.net",
        })
        self.assertEqual(self.post(event).json(), {"status": "quarantined"})
        quarantined = PilotWhatsAppQuarantinedEvent.objects.get()

        proof_id, spoken_challenge = whatsapp.start_voice_identity_verification(
            quarantined.pk, actor=self.reception_user, patient_id=self.case.patient_id,
            clinic_id=self.clinic.pk,
        )
        proof = PilotWhatsAppIdentityProof.objects.get(pk=proof_id)
        self.assertEqual(proof.state, "pending")
        self.assertNotIn(spoken_challenge, proof.challenge_digest)
        with self.assertRaises(whatsapp.ChannelError):
            whatsapp.complete_voice_identity_verification(
                proof.pk, actor=self.reception_user, challenge="00000000",
                call_reference="call-log-20261214-01", evidence_sha256="a" * 64,
            )
        with self.assertRaises(whatsapp.ChannelError):
            whatsapp.complete_voice_identity_verification(
                proof.pk, actor=self.reception_user, challenge=spoken_challenge,
                call_reference="", evidence_sha256="a" * 64,
            )
        self.assertFalse(PilotWhatsAppIdentityBinding.objects.exists())
        self.assertEqual(PilotWhatsAppIncoming.objects.count(), 0)

        self.assertEqual(whatsapp.complete_voice_identity_verification(
            proof.pk, actor=self.reception_user, challenge=spoken_challenge,
            call_reference="call-log-20261214-01", evidence_sha256="a" * 64,
        ), "awaiting_review")
        proof.refresh_from_db()
        self.assertEqual(proof.state, "awaiting_review")
        self.assertFalse(PilotWhatsAppIdentityBinding.objects.exists())
        self.assertEqual(PilotWhatsAppIncoming.objects.count(), 0)
        with self.assertRaises(whatsapp.ChannelError):
            whatsapp.review_voice_identity_verification(
                proof.pk, actor=self.reception_user, evidence_sha256="a" * 64,
            )
        from django.contrib.auth import get_user_model
        from .models import ReceptionProfile
        reviewer = get_user_model().objects.create_user(username="independent-reviewer")
        profile = ReceptionProfile.objects.create(user=reviewer)
        profile.clinics.add(self.clinic)
        with self.assertRaises(whatsapp.ChannelError):
            whatsapp.review_voice_identity_verification(
                proof.pk, actor=reviewer, evidence_sha256="b" * 64,
            )

        result = whatsapp.review_voice_identity_verification(
            proof.pk, actor=reviewer, evidence_sha256="a" * 64,
        )
        self.assertEqual(result, "recorded")
        proof.refresh_from_db()
        quarantined.refresh_from_db()
        binding = PilotWhatsAppIdentityBinding.objects.get()
        self.assertEqual((proof.state, proof.method, proof.verified_by_id, proof.reviewed_by_id),
                         ("reprocessed", "voice_call", self.reception_user.pk, reviewer.pk))
        self.assertEqual((binding.provenance, binding.patient_id, binding.clinic_id),
                         ("independent_voice_call", self.case.patient_id, self.clinic.pk))
        self.assertEqual((quarantined.state, quarantined.verified_binding_id),
                         ("reprocessed", binding.pk))
        self.assertEqual(PilotWhatsAppIncoming.objects.count(), 1)
        whatsapp.drain(self.fake)
        self.assertEqual(self.snapshot()["current_question"], "P1")
        client = Client()
        client.force_login(reviewer)
        with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
            status = client.get("/recepcao/api/whatsapp/verificacoes-identidade/")
        self.assertEqual(status.status_code, 200)
        outcome = status.json()["events"][0]
        self.assertEqual((outcome["result"], outcome["current_stage"],
                          outcome["first_question_delivery"]), ("reprocessed", "P1", "accepted"))
        rendered = json.dumps(outcome)
        self.assertNotIn(spoken_challenge, rendered)
        self.assertNotIn("ACEITO", rendered)
        self.assertEqual(self.invite().outbound_messages.get().kind, "question")

    def test_voice_challenge_requires_same_scoped_invite_and_rejects_conflict(self):
        whatsapp.drain(self.fake)
        event = self.event(id="IN-VOICE-CONFLICT")
        event["data"]["key"].update({
            "remoteJid": "551199000101@s.whatsapp.net",
            "remoteJidAlt": "551199000101@s.whatsapp.net",
        })
        self.post(event)
        quarantined = PilotWhatsAppQuarantinedEvent.objects.get()
        identity = identities_from_key(event["data"]["key"])[0]
        other = type(self.case.patient).objects.create(name="Paciente fictício conflitante")
        PilotWhatsAppIdentityBinding.objects.create(
            instance=CONFIG.instance, clinic=self.clinic, patient=other,
            identity_kind="pn", identity_digest=identity_digest(CONFIG.instance, identity),
            provenance="provider_pair",
        )
        with self.assertRaises(whatsapp.ChannelError):
            whatsapp.start_voice_identity_verification(
                quarantined.pk, actor=self.reception_user, patient_id=self.case.patient_id,
                clinic_id=self.clinic.pk,
            )
        self.assertEqual(PilotWhatsAppQuarantinedEvent.objects.get().state, "pending")

    def test_voice_identity_proof_endpoints_require_login_and_csrf(self):
        client = Client(enforce_csrf_checks=True)
        response = client.post("/pilot/whatsapp/identity-proof/", data="{}",
                               content_type="application/json")
        self.assertEqual(response.status_code, 403)
        client.force_login(self.reception_user)
        response = client.post("/pilot/whatsapp/identity-proof/", data="{}",
                               content_type="application/json")
        self.assertEqual(response.status_code, 403)

    def test_aurora_identity_queue_is_clinic_scoped_and_contains_no_message_or_jid(self):
        whatsapp.drain(self.fake)
        event = self.event(id="IN-AURORA-IDENTITY")
        event["data"]["key"].update({
            "remoteJid": "551199000101@s.whatsapp.net",
            "remoteJidAlt": "551199000101@s.whatsapp.net",
        })
        self.assertEqual(self.post(event).json(), {"status": "quarantined"})
        client = Client()
        client.force_login(self.reception_user)
        with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
            response = client.get("/recepcao/api/whatsapp/verificacoes-identidade/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["events"]), 1)
        item = response.json()["events"][0]
        self.assertEqual((item["event"], item["patient"], item["clinic"]),
                         (PilotWhatsAppQuarantinedEvent.objects.get().pk,
                          self.case.patient_id, self.clinic.pk))
        rendered = json.dumps(item)
        for sensitive in (RECIPIENT, self.invite().reply_code, "551199000101@s.whatsapp.net"):
            self.assertNotIn(sensitive, rendered)
        self.assertTrue(item["can_start"])

        client.force_login(self.doctor_user)
        with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
            denied_scope = client.get("/recepcao/api/whatsapp/verificacoes-identidade/")
        self.assertEqual(denied_scope.json(), {"events": []})

    def _create_uncertain_quarantined_acceptance(self, provider_id="IN-TEST-LINK", reply_text=None):
        self.fake.send_invite.side_effect = TransportError("provider_unavailable")
        whatsapp.drain(self.fake)
        self.assertEqual(self.invite().state, "uncertain")
        payload = self.event(id=provider_id)
        # This synthetic PN is deliberately a 12-digit Brazilian provider identity.
        payload["data"]["key"].update({
            "remoteJid": "551199000101@s.whatsapp.net",
            "remoteJidAlt": None,
            "senderPn": None,
        })
        if reply_text is not None:
            payload["data"]["message"] = {"conversation": reply_text}
        self.assertEqual(self.post(payload).json(), {"status": "quarantined"})
        return PilotWhatsAppQuarantinedEvent.objects.get()

    def _test_link_payload(self, event, **overrides):
        return {
            "event": event.pk,
            "patient": self.case.patient_id,
            "clinic": self.clinic.pk,
            "confirm_fictitious_record": True,
            "justification": "Cadastro fictício controlado no ensaio E4.",
            **overrides,
        }

    def test_manual_identity_link_is_disabled_by_default_and_in_production(self):
        from django.urls import reverse
        event = self._create_uncertain_quarantined_acceptance("IN-TEST-OFF")
        client = Client()
        client.force_login(self.admin_user)
        url = reverse("recepcao:whatsapp_test_identity_operations")
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PILOT_WA_TEST_IDENTITY_LINK_ENABLED", None)
            os.environ.pop("PRECONSULTA_DEPLOYMENT_ENV", None)
            with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
                self.assertEqual(client.get(url).status_code, 404)
        with patch.dict(os.environ, {
                "PILOT_WA_TEST_IDENTITY_LINK_ENABLED": "true",
                "PRECONSULTA_DEPLOYMENT_ENV": "production"}, clear=False):
            with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
                self.assertEqual(client.get(url).status_code, 404)
        self.assertEqual(event.state, "pending")
        self.assertFalse(PilotWhatsAppTestIdentityLink.objects.exists())
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())

    def test_manual_test_identity_link_requires_active_superuser(self):
        from django.urls import reverse
        event = self._create_uncertain_quarantined_acceptance("IN-TEST-AUTH")
        client = Client()
        client.force_login(self.reception_user)
        with patch.dict(os.environ, {
                "PILOT_WA_TEST_IDENTITY_LINK_ENABLED": "true",
                "PRECONSULTA_DEPLOYMENT_ENV": "homologation"}, clear=False):
            with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
                self.assertEqual(client.get(reverse("recepcao:whatsapp_test_identity_operations")).status_code, 404)
                response = client.post(reverse("recepcao:whatsapp_test_identity_link"),
                                       data=json.dumps(self._test_link_payload(event)),
                                       content_type="application/json")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(event.state, "pending")
        self.assertFalse(PilotWhatsAppTestIdentityLink.objects.exists())

    def test_admin_can_open_only_the_test_identity_shell_and_post_requires_csrf(self):
        from django.urls import reverse
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin_user)
        with patch.dict(os.environ, {
                "PILOT_WA_TEST_IDENTITY_LINK_ENABLED": "true",
                "PRECONSULTA_DEPLOYMENT_ENV": "homologation"}, clear=False):
            with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
                page = client.get(reverse("aurora-home"))
                self.assertEqual(page.status_code, 200)
                self.assertContains(page, 'id="wa-test-identity-operations"')
                self.assertContains(page, "aurora_identity_verification.js")
                denied = client.post(reverse("recepcao:whatsapp_test_identity_link"), data="{}",
                                     content_type="application/json")
        self.assertEqual(denied.status_code, 403)

    def test_manual_link_requires_fictional_confirmation_and_justification(self):
        from django.urls import reverse
        event = self._create_uncertain_quarantined_acceptance("IN-TEST-ACK")
        client = Client()
        client.force_login(self.admin_user)
        with patch.dict(os.environ, {
                "PILOT_WA_TEST_IDENTITY_LINK_ENABLED": "true",
                "PRECONSULTA_DEPLOYMENT_ENV": "homologation"}, clear=False):
            with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
                response = client.post(reverse("recepcao:whatsapp_test_identity_link"),
                    data=json.dumps(self._test_link_payload(event, confirm_fictitious_record=False)),
                    content_type="application/json")
        self.assertEqual(response.status_code, 409)
        self.assertFalse(PilotWhatsAppTestIdentityLink.objects.exists())
        self.assertFalse(PilotWhatsAppIdentityBinding.objects.exists())
        self.assertEqual(event.state, "pending")

    def test_test_only_manual_link_audits_replays_and_worker_sends_p1(self):
        from django.urls import reverse
        event = self._create_uncertain_quarantined_acceptance("IN-TEST-LINK-SUCCESS")
        client = Client()
        client.force_login(self.admin_user)
        env = {"PILOT_WA_TEST_IDENTITY_LINK_ENABLED": "true",
               "PRECONSULTA_DEPLOYMENT_ENV": "homologation"}
        with patch.dict(os.environ, env, clear=False):
            with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
                queue = client.get(reverse("recepcao:whatsapp_test_identity_operations"))
                self.assertEqual(queue.status_code, 200)
                item = queue.json()["events"][0]
                self.assertEqual((item["event"], item["patient"], item["clinic"], item["pn_digits"]),
                                 (event.pk, self.case.patient_id, self.clinic.pk, 12))
                rendered = json.dumps(item)
                self.assertNotIn("551199000101", rendered)
                response = client.post(reverse("recepcao:whatsapp_test_identity_link"),
                    data=json.dumps(self._test_link_payload(event)),
                    content_type="application/json")
            self.assertEqual(response.status_code, 202)
            event.refresh_from_db()
            audit = PilotWhatsAppTestIdentityLink.objects.get(event=event)
            binding = audit.binding
            self.assertEqual((event.state, event.processed_by_id), ("reprocessed", self.admin_user.pk))
            self.assertEqual((audit.patient_id, audit.clinic_id, audit.instance, audit.operator_id),
                             (self.case.patient_id, self.clinic.pk, CONFIG.instance, self.admin_user.pk))
            self.assertTrue(audit.fictitious_record_confirmed)
            self.assertEqual(audit.justification, "Cadastro fictício controlado no ensaio E4.")
            self.assertEqual(binding.provenance, "pilot_test_manual")
            self.assertEqual(PilotWhatsAppIncoming.objects.count(), 1)
            incoming = PilotWhatsAppIncoming.objects.get()
            self.assertEqual((incoming.state, incoming.correlation_digest), ("pending", event.event_digest))
            self.assertEqual(self.snapshot()["state"], "created")
            whatsapp.drain(self.fake)
            incoming.refresh_from_db()
            self.assertEqual(incoming.state, "applied")
            self.assertEqual((self.snapshot()["state"], self.snapshot()["current_question"]),
                             ("in_progress", "P1"))
            first_question = self.invite().outbound_messages.get(question_id="P1", kind="question")
            self.assertEqual(first_question.state, "accepted")
            self.fake.send_text.assert_called_once()
            with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
                duplicate = client.post(reverse("recepcao:whatsapp_test_identity_link"),
                    data=json.dumps(self._test_link_payload(event)), content_type="application/json")
                status = client.get(reverse("recepcao:whatsapp_test_identity_operations"))
            self.assertEqual(duplicate.status_code, 409)
            self.assertEqual(PilotWhatsAppIncoming.objects.count(), 1)
            self.assertEqual(status.json()["events"][0]["current_stage"], "P1")

    def test_homologation_invite_code_reconciles_original_uncertain_acceptance_and_reuses_identity(self):
        event = self._create_uncertain_quarantined_acceptance("IN-HOMOLOGATION-AUTO")
        PilotWhatsAppTestContactAuthorization.objects.create(
            consultation=self.case, patient=self.case.patient, clinic=self.clinic,
            instance=CONFIG.instance, authorized_by=self.reception_user, participant_authorized=True,
        )
        payload = self.event(id="IN-HOMOLOGATION-AUTO")
        payload["data"]["key"].update({
            "remoteJid": "551199000101@s.whatsapp.net", "remoteJidAlt": None,
        })
        session_count = self.case.interviews.count()
        invite_count = PilotWhatsAppInvite.objects.count()
        env = {"PILOT_WA_TEST_AUTOMATION_ENABLED": "true",
               "PRECONSULTA_DEPLOYMENT_ENV": "homologation"}
        with patch.dict(os.environ, env, clear=False):
            response = self.post(payload)
            event.refresh_from_db()
            self.assertEqual(response.json(), {"status": "recorded"})
            self.assertEqual(event.state, "reprocessed")
            self.assertEqual(PilotWhatsAppIncoming.objects.count(), 1)
            self.assertEqual(PilotWhatsAppInvitationIdentityLink.objects.filter(event=event).count(), 1)
            binding = PilotWhatsAppIdentityBinding.objects.get(instance=CONFIG.instance)
            self.assertEqual((binding.identity_kind, binding.provenance, binding.patient_id),
                             ("pn", "homologation_invite_code", self.case.patient_id))
            self.assertEqual(self.case.interviews.count(), session_count)
            self.assertEqual(PilotWhatsAppInvite.objects.count(), invite_count)
            whatsapp.drain(self.fake)
            self.assertEqual(self.snapshot()["current_question"], "P1")
            self.fake.send_text.assert_called_once()
            answer = self.event(decision="", id="IN-HOMOLOGATION-P1")
            answer["data"]["key"].update({
                "remoteJid": "551199000101@s.whatsapp.net", "remoteJidAlt": None,
            })
            answer["data"]["message"] = {"conversation": "Dor fictícia no joelho."}
            self.assertEqual(self.post(answer).json(), {"status": "recorded"})
            whatsapp.drain(self.fake)
            self.assertEqual(self.snapshot()["current_question"], "P2")
            self.assertEqual(self.fake.send_text.call_count, 2)
            duplicate = self.post(payload)
            self.assertEqual(duplicate.json(), {"status": "duplicate"})
            self.assertEqual(PilotWhatsAppIncoming.objects.count(), 2)
            self.assertEqual(self.case.interviews.count(), session_count)
            self.assertEqual(PilotWhatsAppInvite.objects.count(), invite_count)

    def test_homologation_identity_automation_is_closed_outside_homologation(self):
        event = self._create_uncertain_quarantined_acceptance("IN-HOMOLOGATION-OFF")
        PilotWhatsAppTestContactAuthorization.objects.create(
            consultation=self.case, patient=self.case.patient, clinic=self.clinic,
            instance=CONFIG.instance, authorized_by=self.reception_user, participant_authorized=True,
        )
        payload = self.event(id="IN-HOMOLOGATION-OFF")
        payload["data"]["key"].update({"remoteJid": "551199000101@s.whatsapp.net", "remoteJidAlt": None})
        with patch.dict(os.environ, {"PILOT_WA_TEST_AUTOMATION_ENABLED": "true",
                                     "PRECONSULTA_DEPLOYMENT_ENV": "production"}, clear=False):
            self.post(payload)
        event.refresh_from_db()
        self.assertEqual(event.state, "pending")
        self.assertFalse(PilotWhatsAppIdentityBinding.objects.exists())
        self.assertFalse(PilotWhatsAppInvitationIdentityLink.objects.exists())
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())

    def test_homologation_identity_conflict_keeps_original_event_quarantined(self):
        event = self._create_uncertain_quarantined_acceptance("IN-HOMOLOGATION-CONFLICT")
        PilotWhatsAppTestContactAuthorization.objects.create(
            consultation=self.case, patient=self.case.patient, clinic=self.clinic,
            instance=CONFIG.instance, authorized_by=self.reception_user, participant_authorized=True,
        )
        payload = self.event(id="IN-HOMOLOGATION-CONFLICT")
        payload["data"]["key"].update({"remoteJid": "551199000101@s.whatsapp.net", "remoteJidAlt": None})
        identity = identities_from_key(payload["data"]["key"])[0]
        other_patient = type(self.case.patient).objects.create(name="Outro paciente de teste")
        PilotWhatsAppIdentityBinding.objects.create(
            instance=CONFIG.instance, clinic=self.clinic, patient=other_patient,
            identity_kind="pn", identity_digest=identity_digest(CONFIG.instance, identity),
            provenance="provider_pair",
        )
        with patch.dict(os.environ, {"PILOT_WA_TEST_AUTOMATION_ENABLED": "true",
                                     "PRECONSULTA_DEPLOYMENT_ENV": "homologation"}, clear=False):
            self.post(payload)
        event.refresh_from_db()
        self.assertEqual(event.state, "pending")
        self.assertEqual(PilotWhatsAppIdentityBinding.objects.count(), 1)
        self.assertFalse(PilotWhatsAppInvitationIdentityLink.objects.exists())
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())

    def test_manual_link_rejects_conflicting_identity_and_mismatched_patient(self):
        from django.urls import reverse
        event = self._create_uncertain_quarantined_acceptance("IN-TEST-LINK-CONFLICT")
        from .whatsapp_identity import identities_from_key
        payload = whatsapp.decrypt_payload(event.encrypted_payload)
        identity = identities_from_key(payload["key"])[0]
        other = type(self.case.patient).objects.create(name="Outro paciente fictício")
        PilotWhatsAppIdentityBinding.objects.create(
            instance=event.instance, clinic=self.clinic, patient=other,
            identity_kind="pn", identity_digest=identity_digest(event.instance, identity),
            provenance="provider_pair",
        )
        client = Client()
        client.force_login(self.admin_user)
        with patch.dict(os.environ, {
                "PILOT_WA_TEST_IDENTITY_LINK_ENABLED": "true",
                "PRECONSULTA_DEPLOYMENT_ENV": "homologation"}, clear=False):
            with patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
                conflict = client.post(reverse("recepcao:whatsapp_test_identity_link"),
                    data=json.dumps(self._test_link_payload(event)), content_type="application/json")
                wrong_patient = client.post(reverse("recepcao:whatsapp_test_identity_link"),
                    data=json.dumps(self._test_link_payload(event, patient=other.pk)),
                    content_type="application/json")
        self.assertEqual((conflict.status_code, wrong_patient.status_code), (409, 409))
        self.assertEqual(event.state, "pending")
        self.assertFalse(PilotWhatsAppTestIdentityLink.objects.exists())
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())

    def test_aurora_independent_review_does_not_disclose_expected_evidence_hash(self):
        whatsapp.drain(self.fake)
        event = self.event(id="IN-AURORA-REVIEW")
        event["data"]["key"].update({
            "remoteJid": "551199000101@s.whatsapp.net",
            "remoteJidAlt": "551199000101@s.whatsapp.net",
        })
        self.post(event)
        quarantined = PilotWhatsAppQuarantinedEvent.objects.get()
        proof_id, challenge = whatsapp.start_voice_identity_verification(
            quarantined.pk, actor=self.reception_user, patient_id=self.case.patient_id,
            clinic_id=self.clinic.pk,
        )
        whatsapp.complete_voice_identity_verification(
            proof_id, actor=self.reception_user, challenge=challenge,
            call_reference="call-log-review-01", evidence_sha256="a" * 64,
        )
        from django.contrib.auth import get_user_model
        from .models import ReceptionProfile
        reviewer = get_user_model().objects.create_user(username="aurora-reviewer")
        reviewer_profile = ReceptionProfile.objects.create(user=reviewer)
        reviewer_profile.clinics.add(self.clinic)
        client = Client()
        client.force_login(reviewer)
        response = client.get(f"/pilot/whatsapp/identity-proof/{proof_id}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["call_reference"], "call-log-review-01")
        self.assertNotIn("evidence_sha256", response.json())
        self.assertNotIn("a" * 64, response.content.decode())

    def test_single_operator_review_is_explicit_pilot_opt_in(self):
        whatsapp.drain(self.fake)
        event = self.event(id="IN-AURORA-SINGLE-OP-PILOT")
        event["data"]["key"].update({
            "remoteJid": "551199000101@s.whatsapp.net",
            "remoteJidAlt": "551199000101@s.whatsapp.net",
        })
        self.post(event)
        quarantined = PilotWhatsAppQuarantinedEvent.objects.get()
        proof_id, challenge = whatsapp.start_voice_identity_verification(
            quarantined.pk, actor=self.reception_user, patient_id=self.case.patient_id,
            clinic_id=self.clinic.pk,
        )
        whatsapp.complete_voice_identity_verification(
            proof_id, actor=self.reception_user, challenge=challenge,
            call_reference="pilot-call-20261214", evidence_sha256="b" * 64,
        )
        client = Client()
        client.force_login(self.reception_user)
        with patch.dict(os.environ, {"PILOT_WA_SINGLE_OPERATOR_IDENTITY_PROOF": "true"}), \
                patch("preconsultas.whatsapp_views.EvolutionConfig.load", return_value=CONFIG):
            queue = client.get("/recepcao/api/whatsapp/verificacoes-identidade/").json()["events"]
        self.assertTrue(queue[0]["single_operator"])
        self.assertTrue(queue[0]["can_review"])
        with patch.dict(os.environ, {"PILOT_WA_SINGLE_OPERATOR_IDENTITY_PROOF": "false"}):
            with self.assertRaises(whatsapp.ChannelError):
                whatsapp.review_voice_identity_verification(
                    proof_id, actor=self.reception_user, evidence_sha256="b" * 64,
                )
        with patch.dict(os.environ, {"PILOT_WA_SINGLE_OPERATOR_IDENTITY_PROOF": "true"}):
            self.assertEqual(whatsapp.identity_proof_review_details(
                proof_id, actor=self.reception_user,
            )["call_reference"], "pilot-call-20261214")
            self.assertEqual(whatsapp.review_voice_identity_verification(
                proof_id, actor=self.reception_user, evidence_sha256="b" * 64,
            ), "recorded")
        quarantined.refresh_from_db()
        self.assertEqual(quarantined.state, "reprocessed")
        self.assertEqual(PilotWhatsAppIdentityBinding.objects.get().provenance,
                         "independent_voice_call")

    def test_cannot_bind_quarantine_to_another_patient_using_invite_code(self):
        self.fake.send_invite.side_effect = TransportError("provider_unavailable")
        whatsapp.drain(self.fake)
        event = self.event()
        event["data"]["key"].update({"remoteJid": "123456789012345@lid", "remoteJidAlt": None})
        self.post(event)
        quarantined = PilotWhatsAppQuarantinedEvent.objects.get()
        from .models import Patient
        other = Patient.objects.create(name="Outra pessoa fictícia")
        with self.assertRaises(whatsapp.ChannelError):
            whatsapp.verify_and_reprocess_quarantined_event(
                quarantined.pk, actor=self.reception_user, patient_id=other.pk,
                clinic_id=self.clinic.pk,
            )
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
        self.assertEqual(self.post(self.event()).json(), {"status": "recorded"})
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
        event["data"]["message"]["conversation"] = f"RECUSO {self.invite().reply_code}"
        self.assertEqual(self.post(event).json(), {"status": "conflict"})
        whatsapp.drain(self.fake)
        whatsapp.drain(self.fake)
        self.assertEqual(PilotWhatsAppIncoming.objects.count(), 1)
        self.assertEqual(self.snapshot()["state"], "in_progress")
        self.fake.send_invite.assert_called_once()

    def test_accepts_only_tagged_reply_from_the_allowed_private_jid(self):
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
        for field, value in invalid:
            event = self.event()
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

    def test_ambiguous_untagged_reply_is_not_assigned_to_either_active_session(self):
        self._accept_for_routing_test(self.invite_id, self.current.session_id)
        second_case = Consultation.objects.create(
            slug="demo-mesmo-paciente-consulta-paralela", clinic=self.clinic, doctor=self.doctor,
            patient=self.case.patient, scheduled_for=timezone.now(), status=Consultation.STATUS_NOT_STARTED,
        )
        second_session_id, second_invite_id = whatsapp.start_from_consultation(
            second_case.pk, actor=self.reception_user, recipient=RECIPIENT,
            config=CONFIG, send_authorized=True,
        )
        self._accept_for_routing_test(second_invite_id, second_session_id)
        payload = self.event(id="IN-AMBIGUOUS-UNTAGGED")
        payload["data"]["message"] = {"conversation": "Resposta livre fictícia sem código."}
        self.assertEqual(whatsapp.receive_webhook(json.dumps(payload).encode(), CONFIG), "ignored")
        self.assertFalse(PilotWhatsAppIncoming.objects.exists())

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
            accepted = client.send_invite(RECIPIENT, "0123456789AB")
            self.assertEqual(accepted, SendReceipt("OUT-001", "exact_pn", True))
        invite_text = request.call_args.args[1]["text"]
        self.assertIn("responda CONFIRMO", invite_text)
        self.assertIn("responda RECUSO", invite_text)
        self.assertNotIn("0123456789AB", invite_text)
        self.assertEqual(invite_text, (
            "Esta é uma pré-consulta de demonstração da Lume Saúde, com dados fictícios. "
            "Para participar, responda CONFIRMO. Para não participar, responda RECUSO."
        ))
        receipt["key"]["remoteJid"] = "15550100002@s.whatsapp.net"
        with patch.object(client, "_request", return_value=receipt):
            uncertain = client.send_invite(RECIPIENT, "0123456789AB")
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
