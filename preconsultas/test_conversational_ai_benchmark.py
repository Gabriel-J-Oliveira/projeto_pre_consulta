"""The benchmark must honor E3 deterministic boundaries for P0 and P9."""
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
        model_result = SimpleNamespace(classification="sufficient", fields={"onset": "hoje", "evolution": "igual"})
        with patch.object(conversational_ai_benchmark, "evaluation_cases", return_value=[p9_case]), \
                patch.object(conversational_ai_benchmark, "interpret_answer", return_value=model_result):
            result = conversational_ai_benchmark.run("http://127.0.0.1:11434", "fictitious-model")
        self.assertEqual(result["cases"], 2)  # P9 fixture plus the natural P2 target.
        self.assertEqual(result["deterministic_cases_excluded"], 1)
        self.assertEqual(result["model_cases"], 1)
        self.assertEqual(result["provider_failures"], 0)
