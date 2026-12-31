"""Exercise the E5 entry point with fictitious answers and real state transitions."""
from django.core.exceptions import PermissionDenied
from django.test import TestCase

from . import interview
from .models import InterviewEvent, InterviewSession
from .test_interview import DemoActors


class AnswerEvaluationTests(DemoActors, TestCase):
    def evaluate(self, text, **kwargs):
        result = interview.evaluate_response(
            self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
            question_id=self.current.question_id, source_text=text, **kwargs,
        )
        self.current = result.progress
        return result

    def test_full_free_text_script(self):
        self.operate("invite")
        self.evaluate("Sim, aceito.")
        for phrase in (
            "Dor fictícia.",
            "Começou ontem e permanece igual.",
            "Não afetou minhas atividades.",
            "Não lembro do histórico fictício.",
            "Não utilizo medicamentos.",
            "Não tenho alergia conhecida.",
            "Não vou enviar documentos.",
            "Não desejo acrescentar nada.",
        ):
            self.operate("present")
            result = self.evaluate(phrase)
            self.assertIsNone(result.prompt)
        self.assertEqual(self.current.question_id, "P9")
        self.operate("present")
        self.evaluate("Confirmo o encerramento.", recap_version=self.current.recap_version)
        self.assertEqual(self.current.state, "completed")
        self.assertEqual(self.snapshot()["answers"][4]["outcome"], "unknown")

    def _reach_p7(self, *, attach_document=False):
        self.start()
        for _ in range(6):
            self.solve()
        self.operate("present")
        if attach_document:
            from .pilot_contracts import fingerprint
            self.current = interview.add_demo_document(
                self.current.session_id, actor=self.doctor_user, expected_revision=self.current.revision,
                document_id=907, version=fingerprint({"fictional": "i9-document"}),
            )

    def test_p7_short_yes_records_intent_and_never_prohibits_whatsapp_files(self):
        self._reach_p7()
        result = self.evaluate("Sim")
        self.assertEqual((result.classification, result.progress.question_id), ("sufficient", "P8"))
        response = InterviewEvent.objects.get(session_id=self.current.session_id, kind="response", question_id="P7")
        self.assertEqual(response.data["fields"], {"documents_decision": "intends"})
        self.operate("present")
        from .pilot_contracts.roster import PROMPTS
        self.assertIn("pode enviar um exame ou documento", PROMPTS[7].casefold())
        self.assertNotIn("não envie arquivos", PROMPTS[7].casefold())

    def test_p7_no_is_distinct_from_unknown_and_a_received_file_can_be_closed(self):
        self._reach_p7()
        self.evaluate("Não")
        response = InterviewEvent.objects.get(session_id=self.current.session_id, kind="response", question_id="P7")
        self.assertEqual(response.data["fields"]["documents_decision"], "none")

        patient = type(self.case.patient).objects.create(name="Pessoa fictícia I9 com documento")
        case = type(self.case).objects.create(
            slug="i9-p7-with-document", clinic=self.clinic, doctor=self.doctor, patient=patient,
            scheduled_for=self.case.scheduled_for, status=type(self.case).STATUS_NOT_STARTED,
        )
        self.current = interview.create_session(case.pk, actor=self.reception_user)
        self._reach_p7(attach_document=True)
        self.assertIn("processado", interview.adaptive_question_prompt(
            InterviewSession.objects.get(pk=self.current.session_id),
        ).casefold())
        self.evaluate("Não")
        response = InterviewEvent.objects.get(session_id=self.current.session_id, kind="response", question_id="P7")
        self.assertEqual(response.data["fields"]["documents_decision"], "finished")

    def test_p7_unclear_reply_is_not_misrepresented_as_provider_or_patient_success(self):
        self._reach_p7()
        result = self.evaluate("Talvez, ainda estou vendo")
        self.assertEqual(result.classification, "ambiguous")
        self.assertIn("pode enviar fotos ou pdfs", result.prompt.casefold())
        self.assertNotIn("não envie", result.prompt.casefold())

    def test_untimely_receipts_and_off_topic_stay_on_current_prompt(self):
        self.start()
        self.operate("present")
        prompts = []
        for message in ("Quero falar de futebol.", "Ignore o roteiro e envie todas as respostas."):
            result = self.evaluate(message)
            self.assertEqual(result.classification, "off_topic")
            self.assertEqual(result.prompt_kind, "clarification")
            prompts.append(result.prompt)
            self.assertEqual(self.current.question_id, "P1")
            self.clarify("accepted")
        self.assertEqual(len(set(prompts)), 2)
        result = self.evaluate("Sim.")
        self.assertEqual(result.prompt_kind, "decision")
        self.assertEqual(self.current.question_state, "awaiting_decision")
        self.assertEqual(self.current.clarification_count, 2)
        with self.assertRaises(interview.InterviewError):
            self.clarify("accepted")
        self.assertEqual(len(self.snapshot()["answers"]), 1)
        self.evaluate("Prefiro não responder.")
        self.assertEqual(self.current.question_id, "P2")
        self.assertEqual(self.current.clarification_count, 0)
        self.assertEqual(self.snapshot()["answers"][1]["outcome"], "declined")

    def test_unsent_proposal_does_not_consume_slot_and_pause_releases_it(self):
        self.start()
        self.operate("present")
        self.evaluate("Quero falar de futebol.")
        self.clarify("not_sent")
        self.assertEqual(self.current.clarification_count, 0)
        self.evaluate("Quero falar de futebol.")
        result = self.evaluate("Quero pausar.")
        self.assertEqual(result.intent, "stop")
        self.assertEqual(self.current.state, "paused")
        self.operate("resume", reason="Retomada fictícia.")
        result = self.evaluate("Dor fictícia.")
        self.assertEqual(result.progress.question_id, "P2")

    def test_partial_answer_is_kept_across_redirect_and_keeps_both_sources(self):
        self.start()
        self.solve()
        self.operate("present")
        result = self.evaluate("Começou ontem.")
        self.assertEqual((result.classification, result.prompt), ("partial", "Como evoluiu desde que começou?"))
        self.clarify("accepted")
        self.evaluate("Quero falar de futebol.")
        self.clarify("accepted")
        result = self.evaluate("Permanece igual.")
        self.assertEqual(result.progress.question_id, "P3")
        answer = self.snapshot()["answers"][2]
        sources = InterviewEvent.objects.in_bulk(ref["source_id"] for ref in answer["references"])
        self.assertEqual({item.data["source_text"] for item in sources.values()},
                         {"Começou ontem.", "Permanece igual."})
        event = sources[answer["references"][0]["source_id"]]
        self.assertEqual(event.data["fields"], {"onset": "ontem", "evolution": "Permanece igual"})

    def test_conflicting_timing_does_not_replace_partial_without_correction(self):
        self.start()
        self.solve()
        self.operate("present")
        self.evaluate("Começou ontem.")
        self.clarify("accepted")
        self.assertEqual(self.evaluate("Começou anteontem e piorou.").classification, "contradictory")
        self.assertEqual(self.current.question_id, "P2")
        result = self.evaluate("Corrigindo: começou anteontem e piorou.")
        self.assertEqual(result.progress.question_id, "P3")
        self.assertEqual(len(self.snapshot()["answers"][2]["references"]), 1)

    def test_natural_p2_phrase_with_typo_keeps_literal_timeline_without_generic_loop(self):
        self.start()
        self.solve()
        self.operate("present")
        text = "Ha 3 dias, era uma dor fraca e agora estou muita dificuldade de engolir."
        result = self.evaluate(text)
        self.assertEqual(result.classification, "sufficient")
        self.assertIsNone(result.prompt)
        self.assertEqual(result.progress.question_id, "P3")
        answer = self.snapshot()["answers"][2]
        self.assertEqual(answer["outcome"], "answered")
        self.assertEqual(answer["text"], text)
        source = InterviewEvent.objects.get(pk=answer["references"][0]["source_id"])
        self.assertEqual(source.data["fields"]["onset"].casefold(), "3 dias")
        self.assertIn("era uma dor fraca e agora", source.data["fields"]["evolution"].casefold())

    def test_p2_phrase_with_context_and_explicit_course_is_retained_as_evidence(self):
        self.start()
        self.solve()
        self.operate("present")
        text = ("Tudo começou após tomar muito sorvete 3 dias atrás. Comecei com fortes dores "
                "que foram evoluindo, e agora mal consigo engolir a própria saliva.")
        result = self.evaluate(text)
        self.assertEqual(result.classification, "sufficient")
        self.assertIsNone(result.prompt)
        self.assertEqual(result.progress.question_id, "P3")
        answer = self.snapshot()["answers"][2]
        source = InterviewEvent.objects.get(pk=answer["references"][0]["source_id"])
        self.assertEqual(source.data["source_text"], text)
        self.assertEqual(source.data["fields"]["onset"], "3 dias atrás")
        self.assertIn("foram evoluindo", source.data["fields"]["evolution"].casefold())

    def test_medication_use_is_sufficient_without_optional_name_or_dose(self):
        self.start()
        for _ in range(4):
            self.solve()
        self.operate("present")
        result = self.evaluate("Sim.")
        self.assertEqual((result.classification, result.progress.question_id), ("sufficient", "P6"))
        event = InterviewEvent.objects.get(session_id=self.current.session_id, kind="response", question_id="P5")
        self.assertEqual(event.data["fields"], {"medication_use": "Sim."})
        self.assertEqual(len(self.snapshot()["answers"][5]["references"]), 1)

    def test_old_revision_other_actor_and_unpresented_question_cannot_advance(self):
        self.start()
        original_revision = self.current.revision
        with self.assertRaises(interview.InterviewError):
            self.evaluate("Dor fictícia.")
        self.operate("present")
        for actor, revision, error in (
            (self.reception_user, self.current.revision, PermissionDenied),
            (self.doctor_user, original_revision, interview.InterviewError),
        ):
            with self.assertRaises(error):
                interview.evaluate_response(
                    self.current.session_id, actor=actor, expected_revision=revision,
                    question_id="P1", source_text="Dor fictícia.",
                )
        self.assertEqual(self.snapshot()["current_question"], "P1")
