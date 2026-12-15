import json
from unittest import TestCase

from .conversational_ai import InterpretationError, interpret_answer
from .pilot_contracts.roster import question


ANSWER = "Ha 3 dias, era uma dor fraca e agora estou muita dificuldade de engolir."


class FakeProvider:
    name = "fake"

    def __init__(self, result):
        self.result = result
        self.calls = []

    def complete(self, *, system, user, schema):
        self.calls.append((system, user, schema))
        return json.dumps(self.result, ensure_ascii=False), "fake-model-1"


class ConversationalAIContractTests(TestCase):
    def test_natural_p2_answer_extracts_only_literal_evidence_and_both_fields(self):
        provider = FakeProvider({
            "classification": "partial",
            "extracted": [
                {"key": "onset", "evidence": "Ha 3 dias"},
                {"key": "evolution", "evidence": "era uma dor fraca e agora estou muita dificuldade de engolir"},
            ],
            "clarification": None,
        })
        result = interpret_answer(question(2), ANSWER, provider=provider)
        self.assertEqual(result.fields, {
            "onset": "Ha 3 dias",
            "evolution": "era uma dor fraca e agora estou muita dificuldade de engolir",
        })
        self.assertIn(ANSWER, provider.calls[0][1]["answer"])

    def test_nonliteral_or_unallowed_extraction_is_rejected(self):
        provider = FakeProvider({
            "classification": "sufficient",
            "extracted": [{"key": "onset", "evidence": "começou há três dias"}],
            "clarification": None,
        })
        with self.assertRaises(InterpretationError):
            interpret_answer(question(2), ANSWER, provider=provider)

    def test_ambiguous_case_may_not_propose_diagnosis_or_treatment(self):
        provider = FakeProvider({
            "classification": "ambiguous", "extracted": [],
            "clarification": "Você precisa de um diagnóstico agora?",
        })
        with self.assertRaises(InterpretationError):
            interpret_answer(question(2), "Tenho uma dor.", provider=provider)

    def test_previous_clarifications_are_passed_as_context(self):
        provider = FakeProvider({"classification": "partial", "extracted": [],
                                 "clarification": "Quando começou?"})
        with self.assertRaises(InterpretationError):
            interpret_answer(question(2), "Não lembro.", previous_prompts=["Quando começou?"], provider=provider)
        self.assertEqual(provider.calls[0][1]["previous_questions"], ["Quando começou?"])

    def test_prior_literal_evidence_completes_required_fields_without_reasking(self):
        answer = "A dor começou fraca e hoje está mais forte."
        provider = FakeProvider({
            "classification": "partial",
            "extracted": [{"key": "evolution", "evidence": "começou fraca e hoje está mais forte"}],
            "clarification": None,
        })
        result = interpret_answer(
            question(2), answer, previous_fields={"onset": "Há três dias"},
            previous_prompts=["Como evoluiu desde então?"], provider=provider,
        )
        self.assertEqual(result.classification, "sufficient")
        self.assertEqual(result.fields, {"evolution": "começou fraca e hoje está mais forte"})
        self.assertEqual(provider.calls[0][1]["previous_evidence"], {"onset": "Há três dias"})
    def test_normalized_repeat_clarification_is_rejected(self):
        provider = FakeProvider({
            "classification": "partial", "extracted": [], "clarification": "  QUANDO   começou ",
        })
        with self.assertRaises(InterpretationError):
            interpret_answer(question(2), "Não lembro.", previous_prompts=["Quando começou?"], provider=provider)
