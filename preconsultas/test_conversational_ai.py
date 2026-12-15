import json
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from .conversational_ai import (InterpretationError, OpenAICompatibleProvider, _http_failure_code,
                                _schema, interpret_answer)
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

    def test_provider_failure_categories_separate_request_rejection_from_transport(self):
        self.assertEqual(_http_failure_code(400), "provider_request_rejected")
        self.assertEqual(_http_failure_code(422), "provider_request_rejected")
        self.assertEqual(_http_failure_code(429), "provider_rate_limited")
        self.assertEqual(_http_failure_code(503), "provider_server_error")

    def test_schema_is_compatible_subset_and_python_validation_stays_strict(self):
        schema = _schema(question(2)["allowed_fields"])
        encoded = json.dumps(schema)
        self.assertIn('"additionalProperties": false', encoded)
        self.assertIn('"required"', encoded)
        for keyword in ("minLength", "maxLength", "maxItems"):
            self.assertNotIn(keyword, encoded)
        provider = FakeProvider({
            "classification": "sufficient", "extracted": [
                {"key": "onset", "evidence": "Ha 3 dias"},
                {"key": "evolution", "evidence": "era uma dor fraca e agora estou muita dificuldade de engolir"},
            ], "clarification": None,
        })
        self.assertEqual(interpret_answer(question(2), ANSWER, provider=provider).classification, "sufficient")

    def test_openai_compatible_refusal_and_truncation_are_handled_explicitly(self):
        provider = OpenAICompatibleProvider("https://api.example.test/v1", "model", "test-key")
        refusal = BytesIO(json.dumps({"choices": [{"finish_reason": "stop", "message": {
            "refusal": "redacted", "content": ""}}]}).encode())
        with patch("preconsultas.conversational_ai.build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value = refusal
            with self.assertRaises(InterpretationError) as error:
                provider.complete(system="test", user={}, schema=_schema(["onset"]))
        self.assertEqual(error.exception.code, "provider_refusal")
        truncated = BytesIO(json.dumps({"choices": [{"finish_reason": "length", "message": {
            "content": "{}"}}]}).encode())
        with patch("preconsultas.conversational_ai.build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value = truncated
            with self.assertRaises(InterpretationError) as error:
                provider.complete(system="test", user={}, schema=_schema(["onset"]))
        self.assertEqual(error.exception.code, "incomplete_response")

    def test_openai_http_error_is_sanitized_to_category(self):
        provider = OpenAICompatibleProvider("https://api.example.test/v1", "model", "test-key")
        failure = HTTPError("https://example.invalid", 400, "rejected", {}, BytesIO(b"private echoed body"))
        with patch("preconsultas.conversational_ai.build_opener") as opener:
            opener.return_value.open.side_effect = failure
            with self.assertRaises(InterpretationError) as error:
                provider.complete(system="test", user={}, schema=_schema(["onset"]))
        self.assertEqual(error.exception.code, "provider_request_rejected")
        self.assertNotIn("private", str(error.exception))
