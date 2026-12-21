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
            ("prolixo", "Estou com dor fictícia no joelho direito há cinco dias. Ontem piorou bastante e subir escadas ficou difícil. Tenho uma condição fictícia de pressão alta e tomo o medicamento fictício Alfa diariamente. Não tenho alergias conhecidas, não lembro de histórico anterior, não vou enviar documentos e não tenho mais nada a acrescentar."),
            ("lacônico", "Joelho esquerdo dói há uma semana; piorou ontem; escadas difíceis. Sem histórico, sem remédios, sem alergias, sem documentos, nada mais."),
            ("coloquial", "Meu pescoço tá doendo faz uns cinco dias, ontem piorô e atrapalha dormir. N lembro de histórico. Não tomo remédio, sem alergia, sem documento e sem mais coisa."),
            ("curto", "Dor fictícia no braço desde ontem, piorou hoje, difícil trabalhar; histórico não sei; medicamento nenhum; alergia não sei; sem docs; nada mais."),
            ("espontâneo", "Uma dor fictícia na perna começou há três dias e atrapalha caminhar. Tenho histórico de uma cirurgia antiga, uso o medicamento fictício Beta à noite, sem alergias conhecidas, sem documentos e sem complemento."),
            ("contextual", "Estou com desconforto fictício no punho há uma semana, ficou mais forte hoje e dificulta segurar objetos. Não conheço meu histórico, não uso medicamentos, não sei se tenho alergia, não enviarei documentos e não acrescento mais nada."),
            ("erro informal", "to com dor ficticia no ombro desde uns 5 dias e pioro ontem, ta dificil dormir. sem historico, tomo remedio ficticio Gama de manhã, sem alergia, sem doc, nada mais."),
            ("objetivo", "Dor fictícia no joelho direito há cinco dias, piora ontem, limita escadas. Histórico: nada conhecido. Medicação: nenhuma. Alergias: nenhuma conhecida. Documentos: não enviarei. Complemento: nenhum."),
            ("narrativo", "Depois de uma caminhada, começou uma dor fictícia no tornozelo há quatro dias; agora está mais intensa e atrapalha andar. Não sei meu histórico nem minhas alergias, não tomo remédios, não mandarei documento e não tenho outra informação."),
            ("complementar", "Dor fictícia no ombro há dois dias, piorou hoje e dificulta dormir. Tenho uma condição fictícia anterior, uso medicamento fictício Delta todo dia, sem alergias, sem documentos e sem algo adicional."),
            ("lacônico", "Garganta fictícia dolorida desde ontem, pior hoje, engolir difícil. Histórico desconhecido; remédio nenhum; alergias desconhecidas; sem docs; nada a acrescentar."),
            ("coloquial", "A lombar começou a incomodar semana passada e não mudou. Atrapalha ficar em pé. Não sei do histórico, tomo o fictício Épsilon à noite, sem alergia, sem documento, sem mais."),
            ("prolixo", "Tenho dor fictícia no joelho esquerdo há seis dias; ontem aumentou e subir escadas ficou difícil. Não lembro de doença ou cirurgia, não uso remédio, não tenho alergias conhecidas, não enviarei documentos e não há outra informação."),
            ("curto", "Dor fictícia na cabeça desde hoje, sem piora, atrapalha estudar; histórico e alergias não sei; uso medicamento fictício Zeta se necessário; sem docs; nada mais."),
            ("correção", "Dor fictícia no cotovelo, começou há quatro dias; corrigindo, começou há cinco. Piorou ontem, atrapalha escrever. Sem histórico, sem remédios, sem alergias, sem documentos, nada adicional."),
            ("fora de ordem", "Tenho dificuldade para caminhar por uma dor fictícia que começou há três dias e piorou ontem. Não sei alergias; já fiz uma cirurgia fictícia antiga; tomo medicamento fictício Eta à noite; não enviarei documentos e não acrescento nada."),
            ("negativo", "Dor fictícia no ombro desde ontem, sem piora até agora e sem impacto na rotina. Histórico desconhecido, não uso medicamento, não tenho alergia conhecida, sem documento e sem complemento."),
            ("complementar", "Dor fictícia no tornozelo há uma semana, ontem piorou e atrapalha trabalhar. Tenho histórico fictício de asma, uso medicamento fictício Teta diariamente, não conheço alergias, não envio documento e nada mais."),
            ("contraditório", "A dor fictícia no joelho começou ontem, mas também há uma semana; ainda não tenho certeza. Piora ao andar. Histórico, medicamento e alergias não sei; sem documento e sem complemento."),
            ("prolixo", "Sinto desconforto fictício no joelho há cinco dias, piorou bastante ontem e limita as escadas. Não tenho histórico conhecido, tomo medicamento fictício Iota pela manhã, não tenho alergias conhecidas, não enviarei documentos e não quero acrescentar mais."),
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
                   "validator_rejections": 0, "unknown_fields": 0,
                   "rate_limited_calls": 0, "retry_after_seconds": 0,
                   "latency_ms": [], "prompt_tokens": 0, "completion_tokens": 0,
                   "covered_fields": 0, "expected_fields": 0, "completed": 0,
                   "redundant_stages": 0, "unauthorized_transitions": 0,
                   "proposal_shapes": []}
        real_interpreter = __import__("preconsultas.conversational_ai", fromlist=["interpret_answer"]).interpret_answer
        next_provider_allowed = [0.0]

        def observed_interpreter(*args, **kwargs):
            try:
                result = real_interpreter(*args, **kwargs)
            except InterpretationError as error:
                metrics["rejections"] += 1
                if error.code == "provider_rate_limited":
                    delay = max(1, error.retry_after or 30)
                    metrics["rate_limited_calls"] += 1
                    metrics["retry_after_seconds"] += delay
                    next_provider_allowed[0] = max(next_provider_allowed[0], time.monotonic() + delay)
                else:
                    next_provider_allowed[0] = max(next_provider_allowed[0], time.monotonic() + PACE_SECONDS)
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
            next_provider_allowed[0] = max(next_provider_allowed[0], time.monotonic() + PACE_SECONDS)
            return result

        def incoming(recipient, text, event_id):
            # Apply the provider Retry-After globally between real API calls,
            # including after the bounded retry fell back to E5.
            wait = max(0, next_provider_allowed[0] - time.monotonic())
            if wait:
                time.sleep(wait)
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
                accepted_before = metrics["accepted"]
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
                        if answer.get("outcome") == "answered":
                            metrics["covered_fields"] += len(required)
                        elif answer.get("outcome") in {"unknown", "declined"}:
                            metrics["unknown_fields"] += len(required)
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
                            if response_event.data.get("interpreter", {}).get("provider") == "rejected":
                                metrics["validator_rejections"] += 1
                        metrics["covered_fields"] += len(required & set(response_event.data.get("fields", {})))
                        if response_event.data.get("outcome") in {"unknown", "declined"}:
                            metrics["unknown_fields"] += len(required)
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
                if metrics["accepted"] == accepted_before:
                    self.fail(f"synthetic interview {index + 1} completed without an accepted Groq interpretation")
                session.refresh_from_db()
                if any(not session.answers.get(f"P{number}", {}).get("references")
                       for number in range(1, 9)):
                    metrics["unauthorized_transitions"] += 1

        average_latency = round(mean(metrics["latency_ms"])) if metrics["latency_ms"] else None
        summary = {
            **metrics,
            "average_latency_ms": average_latency,
            "total_tokens": metrics["prompt_tokens"] + metrics["completion_tokens"],
            "known_field_coverage_percent": round(100 * metrics["covered_fields"] / metrics["expected_fields"], 1)
            if metrics["expected_fields"] else 0,
            "interviews": len(sessions),
            "whatsapp_transport": "fake_only",
            "provider": "Groq OpenAI-compatible endpoint",
            "model": flags["PRECONSULTA_AI_MODEL"],
        }
        print("I7.2C.2 live Groq synthetic metrics: " + json.dumps(summary, sort_keys=True))
        self.assertEqual(metrics["completed"], INTERVIEW_COUNT)
        self.assertEqual(metrics["unauthorized_transitions"], 0)
