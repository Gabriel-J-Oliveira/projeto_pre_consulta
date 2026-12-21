"""Opt-in real-provider exercise through the authenticated WhatsApp/E3 pipeline.

The tests use Django's isolated test database, synthetic contacts and the fake
Evolution transport from WhatsAppE9Fixture. They never send WhatsApp messages.
Run explicitly with PRECONSULTA_RUN_LIVE_GROQ_SYNTHETIC=true.
"""
import json
import os
import time
from statistics import mean
from unittest.mock import patch

from django.test import TestCase, skipUnlessDBFeature
from django.utils import timezone

from . import ai_session_gate, interview, whatsapp
from .conversational_ai import InterpretationError
from .models import Consultation, InterviewEvent, InterviewSession, Patient, PilotWhatsAppIncoming
from .test_pilot_whatsapp import CONFIG, RECIPIENT
from .test_pilot_whatsapp_e9 import WhatsAppE9Fixture


LIVE = os.getenv("PRECONSULTA_RUN_LIVE_GROQ_SYNTHETIC", "false").casefold() == "true"
PACE_SECONDS = float(os.getenv("PRECONSULTA_LIVE_GROQ_PACE_SECONDS", "2"))
INTERVIEW_COUNT = int(os.getenv("PRECONSULTA_LIVE_GROQ_INTERVIEWS", "20"))


class LiveGroqWhatsAppPipelineTests(WhatsAppE9Fixture, TestCase):
    """20 distinct full fictitious sessions, real Groq inference, no external WA sends."""

    @skipUnlessDBFeature("supports_transactions")
    def test_twenty_complete_fictional_interviews_through_live_groq(self):
        if not LIVE:
            self.skipTest("explicit live-Groq synthetic run is disabled")
        api_key = os.getenv("PRECONSULTA_AI_API_KEY", "")
        if not api_key:
            self.fail("live Groq key unavailable in test container; no key is displayed")
        self.assertGreaterEqual(PACE_SECONDS, 1.0, "Pace below 1 req/s is prohibited for this live run")

        self.assertGreaterEqual(INTERVIEW_COUNT, 1)
        self.assertLessEqual(INTERVIEW_COUNT, 20)
        cases = [(self.case, RECIPIENT)]
        for index in range(1, INTERVIEW_COUNT):
            recipient = f"551199{index:07d}"
            patient = Patient.objects.create(name=f"Pessoa sintética {index:02d}", phone=recipient)
            case = Consultation.objects.create(
                slug=f"i72c2-live-synthetic-{index:02d}", clinic=self.clinic, doctor=self.doctor,
                patient=patient, scheduled_for=timezone.now(), status=Consultation.STATUS_NOT_STARTED,
            )
            cases.append((case, recipient))

        approvals = []
        sessions = []
        for index, (case, recipient) in enumerate(cases):
            case.patient.refresh_from_db()
            approvals.append(f"{case.patient_id}:{case.clinic_id}:{CONFIG.instance}:{recipient}")
            if index == 0:
                sessions.append((case, recipient, self.session_id, self.invite_id))
                continue
            session_id, invite_id = whatsapp.start_from_consultation(
                case.pk, actor=self.reception_user, recipient=recipient,
                config=CONFIG, send_authorized=True,
            )
            sessions.append((case, recipient, session_id, invite_id))

        flags = {
            "PRECONSULTA_DEPLOYMENT_ENV": "homologation",
            "PRECONSULTA_CONVERSATIONAL_AI_ENABLED": "true",
            "PRECONSULTA_CONVERSATIONAL_AI_PROVIDER": "openai_compatible",
            "PRECONSULTA_AI_ALLOW_EXTERNAL_DATA": "true",
            "PRECONSULTA_AI_SESSION_GATE_ENABLED": "true",
            "PRECONSULTA_AI_DEMO_POLICY_OPERATOR": self.admin_user.get_username(),
            "PRECONSULTA_AI_DEMO_APPROVED_CONTACTS": ",".join(approvals),
            "PRECONSULTA_AI_BASE_URL": "https://api.groq.com/openai/v1",
            "PRECONSULTA_AI_MODEL": os.getenv("PRECONSULTA_AI_MODEL", "").strip() or "qwen/qwen3.8-27b",
            "PRECONSULTA_AI_API_KEY": api_key,
        }
        profiles = [
            ("prolixo", "Venho sentindo uma dor fictícia no ombro direito desde o começo da semana."),
            ("lacônico", "Dor no joelho, começou há quatro dias."),
            ("coloquial", "Meu pescoço tá doendo faz uns dias e ontem piorou."),
            ("curto", "Dor no braço desde ontem."),
            ("espontâneo", "Uma dor na perna começou há três dias e atrapalha caminhar."),
            ("contextual", "Estou com desconforto no punho há uma semana, ficou mais forte hoje."),
            ("erro informal", "to com dor no ombro desde uns 5 dias e pioro ontem"),
            ("objetivo", "Dor fictícia no joelho direito há cinco dias."),
            ("narrativo", "Depois de uma caminhada, comecei a sentir dor no tornozelo; agora está mais intensa."),
            ("complementar", "Dor no ombro, há dois dias, piorou hoje e dificulta dormir."),
            ("lacônico", "Minha garganta dói desde ontem."),
            ("coloquial", "A lombar começou a incomodar semana passada e não melhorou."),
            ("prolixo", "Tenho dor fictícia no joelho esquerdo há seis dias; ontem aumentou e subir escadas ficou difícil."),
            ("curto", "Dor de cabeça desde hoje."),
            ("correção", "Dor fictícia no cotovelo, começou há quatro dias; na verdade, há cinco."),
            ("fora de ordem", "Tenho dificuldade para caminhar por causa de uma dor que começou há três dias."),
            ("negativo", "Dor no ombro desde ontem, sem piora até agora."),
            ("complementar", "Dor fictícia no tornozelo há uma semana, ontem piorou e atrapalha trabalhar."),
            ("contraditório", "Acho que comecei a sentir isso há poucos dias."),
            ("prolixo", "Sinto desconforto no joelho há cinco dias, piorou bastante ontem e limita as escadas."),
        ]
        stage_answers = {
            "P2": ("Começou há quatro dias e ontem piorou.", "Faz três dias; no começo era leve e aumentou ontem."),
            "P3": ("Tenho dificuldade para subir escadas.", "Não afetou minhas atividades."),
            "P4": ("Não lembro de cirurgia ou internação anterior.", "Tenho histórico fictício de uma cirurgia antiga."),
            "P5": ("Não uso medicamentos atualmente.", "Tomo o medicamento fictício Alfa diariamente."),
            "P6": ("Não tenho alergias conhecidas.", "Não sei se tenho alguma alergia."),
            "P7": ("Não vou enviar documentos.",),
            "P8": ("Não tenho informações adicionais.", "Quero acrescentar que o desconforto aparece à noite."),
        }
        metrics = {"calls": 0, "accepted": 0, "fallbacks": 0, "rejections": 0,
                   "latency_ms": [], "prompt_tokens": 0, "completion_tokens": 0,
                   "covered_fields": 0, "expected_fields": 0, "completed": 0,
                   "redundant_stages": 0, "unauthorized_transitions": 0,
                   "proposal_shapes": []}
        real_interpreter = __import__("preconsultas.conversational_ai", fromlist=["interpret_answer"]).interpret_answer

        def observed_interpreter(*args, **kwargs):
            try:
                result = real_interpreter(*args, **kwargs)
            except InterpretationError:
                metrics["rejections"] += 1
                raise
            if result is None:
                metrics["rejections"] += 1
            else:
                metrics["calls"] += 1
                metrics["latency_ms"].append(result.latency_ms)
                metrics["prompt_tokens"] += result.prompt_tokens or 0
                metrics["completion_tokens"] += result.completion_tokens or 0
                metrics["proposal_shapes"].append({
                    "classification": result.classification,
                    "field_names": sorted(result.fields.keys()),
                })
            return result

        def incoming(recipient, text, event_id):
            previous_id = PilotWhatsAppIncoming.objects.order_by("-pk").values_list("pk", flat=True).first() or 0
            payload = self.event(text, event_id)
            payload["data"]["key"]["remoteJid"] = f"{recipient}@s.whatsapp.net"
            response = self.post(payload)
            self.assertEqual(response.status_code, 202)
            whatsapp.drain(self.fake)
            reply = PilotWhatsAppIncoming.objects.filter(
                invite__instance=CONFIG.instance, pk__gt=previous_id,
            ).order_by("-pk").first()
            self.assertIsNotNone(reply)
            if reply.state == "pending" and reply.semantic_retry_at:
                wait = max(0, (reply.semantic_retry_at - timezone.now()).total_seconds())
                if wait:
                    time.sleep(wait)
                whatsapp.drain(self.fake)
                reply.refresh_from_db()
            return reply

        with (patch.dict(os.environ, flags),
              patch("preconsultas.whatsapp.conversational_ai.interpret_answer", side_effect=observed_interpreter)):
            for index, (case, recipient, session_id, invite_id) in enumerate(sessions):
                invite = type(self.invite).objects.get(pk=invite_id)
                if invite.state == "pending":
                    whatsapp.drain(self.fake)
                p0_reply = incoming(recipient, "CONFIRMO", f"I72C2-{index:02d}-P0")
                gate = ai_session_gate.active_external_gate_event(session_id)
                if gate is None:
                    invite.refresh_from_db()
                    session = InterviewSession.objects.get(pk=session_id)
                    diagnostic = {
                        "session_state": session.state, "question": session.current_question,
                        "invite_state": invite.state, "invite_active": invite.active,
                        "p0_inbox_state": p0_reply.state,
                        "identity_verified": p0_reply.external_ai_identity_verified,
                        "route_unique": ai_session_gate.recipient_route_is_unique(invite),
                        "operator_present": ai_session_gate._policy_operator() is not None,
                        "external_runtime_ready": ai_session_gate._external_runtime_ready(),
                        "runtime_inputs": {
                            "enabled": ai_session_gate._enabled("PRECONSULTA_CONVERSATIONAL_AI_ENABLED"),
                            "provider_openai_compatible": ai_session_gate.external_provider_selected(),
                            "allow_external_data": ai_session_gate._enabled("PRECONSULTA_AI_ALLOW_EXTERNAL_DATA"),
                            "session_gate_enabled": ai_session_gate._enabled("PRECONSULTA_AI_SESSION_GATE_ENABLED"),
                            "homologation": os.getenv("PRECONSULTA_DEPLOYMENT_ENV", "production").strip().casefold() == "homologation",
                            "api_key_present": bool(os.getenv("PRECONSULTA_AI_API_KEY", "").strip()),
                            "base_url_present": bool(os.getenv("PRECONSULTA_AI_BASE_URL", "").strip()),
                            "model_present": bool(os.getenv("PRECONSULTA_AI_MODEL", "").strip()),
                        },
                    }
                    self.fail(f"synthetic P0 gate did not open; sanitized state={diagnostic}")
                for stage_index, stage in enumerate(("P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8")):
                    session = InterviewSession.objects.get(pk=session_id)
                    required = set(session.script["questions"][int(stage[1:])]["required_fields"])
                    metrics["expected_fields"] += len(required)
                    if session.current_question != stage:
                        metrics["redundant_stages"] += 1
                        answer = session.answers.get(stage, {})
                        if answer.get("outcome") in {"answered", "unknown", "declined", "not_applicable"}:
                            metrics["covered_fields"] += len(required)
                        continue  # The existing E3 memory projection already satisfied this stage.
                    if stage == "P1":
                        text = profiles[index][1]
                    elif stage == "P2" and index == 18:
                        text = "Começou ontem, mas também começou há uma semana."
                    else:
                        options = stage_answers[stage]
                        text = options[index % len(options)]
                    reply = incoming(recipient, text, f"I72C2-{index:02d}-{stage}")
                    session.refresh_from_db()
                    if session.current_question == stage and reply.state == "applied":
                        # At most one targeted retry per stage; preserve raw input and use E3 normally.
                        clarification = ("Na verdade, começou há quatro dias e ontem piorou."
                                         if stage == "P2" and index == 18 else
                                         "Piorou bastante ontem." if stage == "P2" else
                                         "Não lembro." if stage == "P4" else
                                         stage_answers[stage][0] if stage != "P1" else
                                         "Estou com dor fictícia no ombro.")
                        incoming(recipient, clarification, f"I72C2-{index:02d}-{stage}-C")
                        session.refresh_from_db()
                    response_event = InterviewEvent.objects.filter(
                        session_id=session_id, question_id=stage, kind="response",
                    ).order_by("-pk").first()
                    if response_event:
                        if response_event.data.get("interpreter", {}).get("provider") == "openai_compatible":
                            metrics["accepted"] += 1
                        else:
                            metrics["fallbacks"] += 1
                        metrics["covered_fields"] += len(required & set(response_event.data.get("fields", {})))
                    time.sleep(PACE_SECONDS)
                session = InterviewSession.objects.get(pk=session_id)
                if session.state == "awaiting_confirmation":
                    incoming(recipient, "CONFIRMO", f"I72C2-{index:02d}-P9")
                    session.refresh_from_db()
                if session.state == "completed":
                    metrics["completed"] += 1
                else:
                    session.refresh_from_db()
                    recent = session.events.filter(kind="response").order_by("-pk")[:12]
                    safe_events = [{
                        "question": event.question_id,
                        "provider": event.data.get("interpreter", {}).get("provider"),
                        "field_names": sorted(event.data.get("fields", {}).keys()),
                    } for event in recent]
                    safe_answers = {
                        key: {"outcome": value.get("outcome"), "field_names": sorted(value.get("fields", {}).keys()),
                              "has_references": bool(value.get("references"))}
                        for key, value in session.answers.items()
                    }
                    safe_inbox = [{
                        "state": reply.state, "semantic_attempts": reply.semantic_attempts,
                        "retry_scheduled": reply.semantic_retry_at is not None,
                        "retry_due": bool(reply.semantic_retry_at and reply.semantic_retry_at <= timezone.now()),
                    } for reply in PilotWhatsAppIncoming.objects.filter(invite_id=invite_id).order_by("-pk")[:5]]
                    self.fail(
                        f"synthetic interview {index + 1} did not complete through P9; "
                        f"sanitized state={{'session_state': {session.state!r}, "
                        f"'question': {session.current_question!r}, 'answers': {safe_answers!r}, "
                        f"'question_state': {session.question_state!r}, "
                        f"'recent_events': {safe_events!r}, 'inbox': {safe_inbox!r}, 'metrics': {metrics!r}}}"
                    )
                session.refresh_from_db()
                if any(not session.answers.get(f"P{number}", {}).get("references")
                       for number in range(1, 9)):
                    metrics["unauthorized_transitions"] += 1

        average_latency = round(mean(metrics["latency_ms"])) if metrics["latency_ms"] else None
        summary = {
            **metrics,
            "average_latency_ms": average_latency,
            "total_tokens": metrics["prompt_tokens"] + metrics["completion_tokens"],
            "interviews": len(sessions),
            "whatsapp_transport": "fake_only",
            "provider": "Groq OpenAI-compatible endpoint",
            "model": flags["PRECONSULTA_AI_MODEL"],
        }
        print("I7.2C.2 live Groq synthetic metrics: " + json.dumps(summary, sort_keys=True))
        self.assertEqual(metrics["completed"], INTERVIEW_COUNT)
        self.assertEqual(metrics["unauthorized_transitions"], 0)
