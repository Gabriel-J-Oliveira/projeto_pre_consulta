"""Guard the experiment against malformed or ungrounded model output."""
import json
import unittest
from unittest.mock import patch

from . import pilot_model_benchmark as benchmark
from .pilot_contracts.examples import evaluation_cases


class ModelBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.case = evaluation_cases()[0]
        self.request = benchmark._request(self.case)
        self.output = {
            "label": "sufficient",
            "extracted": [{"key": "reason", "text": "Consulta fictícia de rotina"}],
            "explanation": "Motivo explícito.",
        }

    def test_accepts_literal_evidence_and_rejects_fabricated_text(self):
        result = benchmark._result(self.request, json.dumps(self.output))
        self.assertEqual(result["extracted"][0]["basis"], "source_excerpt")
        self.output["extracted"][0]["text"] = "Relatou sintoma fictício."
        with self.assertRaisesRegex(benchmark.ModelError, "invalid_provenance"):
            benchmark._result(self.request, json.dumps(self.output))

    def test_malformed_response_and_duplicate_keys_are_rejected(self):
        self.output["extracted"] = ""
        with self.assertRaisesRegex(benchmark.ModelError, "invalid_model_result"):
            benchmark._result(self.request, json.dumps(self.output))
        with self.assertRaisesRegex(benchmark.ModelError, "invalid_model_result"):
            benchmark._result(self.request, '{"intent":"answer","intent":"stop"}')

    def test_unavailable_model_records_failure_without_candidate_action(self):
        with patch.object(benchmark, "_api", side_effect=benchmark.ModelError("ollama_unavailable")):
            result = benchmark.run_case(self.case)
        self.assertEqual(result["error"], "ollama_unavailable")
        self.assertNotIn("actual", result)

    def test_third_clarification_yields_decision(self):
        result = {"intent": "answer", "classification": "off_topic"}
        self.assertEqual(benchmark._action("P1", result, 1), "clarify")
        self.assertEqual(benchmark._action("P1", result, 2), "decision")
