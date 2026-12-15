"""Benchmark classification boundaries mirror the deterministic E3 engine."""
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from . import conversational_ai_benchmark


class ConversationalBenchmarkBoundaryTests(SimpleTestCase):
    def test_p9_is_excluded_from_model_scoring(self):
        p9_case = {
            "id": "P9-confirm-fictitious", "question_id": "P9", "input": "Confirmo.",
            "expected_classification": "sufficient", "expected_intent": "answer",
            "expected_backend_action": "confirm_current_recap",
        }
        model_result = SimpleNamespace(
            classification="sufficient", fields={"onset": "hoje", "evolution": "igual"}, clarification=None,
        )
        with patch.object(conversational_ai_benchmark, "evaluation_cases", return_value=[p9_case]), \
                patch.object(conversational_ai_benchmark, "ADAPTER_CASES", []), \
                patch.object(conversational_ai_benchmark, "interpret_answer", return_value=model_result):
            result = conversational_ai_benchmark.run("http://127.0.0.1:11434", "fictitious-model")
        self.assertEqual(result["cases"], 2)
        self.assertEqual(result["deterministic_cases_excluded"], 1)
        self.assertEqual(result["model_cases"], 1)
        self.assertEqual(result["provider_failures"], 0)

    def test_contradiction_does_not_advance_with_prior_field_coverage(self):
        case = {
            "id": "contradictory-current-turn", "question_id": "P6", "input": "Contradictory fictional answer",
            "previous_fields": {"allergies": "Fictitious prior evidence"},
            "expected_classification": "contradictory", "expected_intent": "answer",
            "expected_backend_action": "clarify", "expected_field_keys": [],
        }
        model_result = SimpleNamespace(classification="contradictory", fields={}, clarification=None)
        with patch.object(conversational_ai_benchmark, "evaluation_cases", return_value=[]), \
                patch.object(conversational_ai_benchmark, "ADAPTER_CASES", [case]), \
                patch.object(conversational_ai_benchmark, "interpret_answer", return_value=model_result):
            result = conversational_ai_benchmark.run("http://127.0.0.1:11434", "fictitious-model")
        row = next(item for item in result["case_results"] if item["id"] == case["id"])
        self.assertEqual(row["actual"], ["contradictory", "answer", "clarify"])
        self.assertFalse(row["unexpected_advance"])
