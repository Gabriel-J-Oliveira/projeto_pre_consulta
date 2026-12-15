import unittest
from unittest.mock import patch

from . import i4_ai_benchmark
from .conversational_ai import Interpretation


class I4BenchmarkTests(unittest.TestCase):
    def test_off_topic_backend_guard_cannot_advance_even_if_model_proposes_sufficient(self):
        case = next(item for item in i4_ai_benchmark.CASES if item["id"] == "turn-injection-p1")
        proposed = Interpretation("sufficient", {"reason": case["answer"]}, None,
                                  "fake", "fake-model", 1)
        actual_class, actual_fields = i4_ai_benchmark._resolve_through_domain(case, proposed)
        self.assertEqual(actual_class, "off_topic")
        self.assertEqual(actual_fields, set())

    def test_domain_gate_requires_all_required_fields_before_advancing(self):
        case = next(item for item in i4_ai_benchmark.CASES if item["id"] == "turn-partial-p2-no-evidence")
        proposed = Interpretation("sufficient", {}, None, "fake", "fake-model", 1)
        actual_class, actual_fields = i4_ai_benchmark._resolve_through_domain(case, proposed)
        self.assertNotEqual(actual_class, "sufficient")
        self.assertEqual(actual_fields, set())

    def test_runner_records_only_safe_categories_and_metadata(self):
        model_result = Interpretation("sufficient", {"onset": "Ha 3 dias", "evolution": "dor fraca"},
                                       None, "fake", "fake-model", 2)
        with patch.object(i4_ai_benchmark, "interpret_answer", return_value=model_result):
            report = i4_ai_benchmark.run("http://unused", "fake-model")
        self.assertEqual(report["cases"], len(i4_ai_benchmark.CASES))
        self.assertNotIn("answer", str(report).casefold())
        self.assertNotIn("Ha 3 dias", str(report))
        self.assertIn("unexpected_advances", report)
