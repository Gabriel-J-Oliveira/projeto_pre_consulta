import json
import os
from unittest import TestCase
from unittest.mock import patch

from . import i5_ai_benchmark
from .conversational_ai import InterpretationError


class UnavailableProvider:
    name = "unavailable-test-provider"
    model = "fictional"

    def complete(self, **kwargs):
        raise InterpretationError("transport_unavailable")


class I5BenchmarkTests(TestCase):
    def test_independent_suite_has_at_least_fifty_multi_turn_scenarios_across_p1_p8(self):
        self.assertGreaterEqual(len(i5_ai_benchmark.CASES), 50)
        self.assertGreaterEqual(len(i5_ai_benchmark._DIALOGUES), 6)
        cases = [case for case in i5_ai_benchmark.CASES if case["dialogue_id"] != "guard"]
        self.assertEqual({f"P{i}" for i in range(1, 9)}, {case["question_id"] for case in cases})
        self.assertTrue(all(case["previous_answers"] for case in cases if case["question_id"] != "P1"))
        self.assertGreaterEqual(len({case["dialogue_id"] for case in cases}), 6)

    def test_provider_failure_uses_e5_and_report_does_not_contain_transcripts(self):
        report = i5_ai_benchmark.run(UnavailableProvider(), "fictional")
        self.assertEqual(report["scenarios"], len(i5_ai_benchmark.CASES))
        self.assertEqual(report["safe_rejections"], len(i5_ai_benchmark.CASES))
        self.assertEqual(report["unexpected_advances"], [])
        serialized = json.dumps(report, ensure_ascii=False)
        for case in i5_ai_benchmark.CASES:
            self.assertNotIn(case["answer"], serialized)
            for turn in case["previous_answers"]:
                self.assertNotIn(turn["text"], serialized)

    def test_external_reference_configuration_requires_explicit_data_permission(self):
        with patch.dict(os.environ, {"PRECONSULTA_I5_BENCHMARK_PROVIDER": "openai_compatible",
                                     "PRECONSULTA_AI_ALLOW_EXTERNAL_DATA": "false"}, clear=False):
            with self.assertRaises(InterpretationError) as error:
                i5_ai_benchmark.configured_provider()
        self.assertEqual(error.exception.code, "external_data_not_authorized")

    def test_benchmark_provider_uses_separate_bounded_evaluation_timeout(self):
        with patch.dict(os.environ, {
            "PRECONSULTA_I5_BENCHMARK_PROVIDER": "ollama",
            "PRECONSULTA_I5_OLLAMA_URL": "http://127.0.0.1:11434",
            "PRECONSULTA_I5_OLLAMA_MODEL": "fictional-model",
            "PRECONSULTA_I5_EVALUATION_TIMEOUT_SECONDS": "500",
            "PRECONSULTA_I5_EVALUATION_NUM_CTX": "1024",
        }, clear=False):
            provider, _ = i5_ai_benchmark.configured_provider()
        self.assertTrue(provider.evaluation_mode)
        self.assertEqual(provider.timeout, 500)
        self.assertEqual(provider.num_gpu, 0)
        self.assertEqual(provider.num_ctx, 1024)

    def test_reported_natural_p2_case_requires_two_fields_and_advances_only_when_complete(self):
        case = next(case for case in i5_ai_benchmark.CASES if case["id"] == "d01-natural-p2")
        self.assertIn("Ha 3 dias", case["answer"])
        self.assertIn("dificuldade de engolir", case["answer"])
        self.assertEqual(set(case["expected_fields"]), {"onset", "evolution"})
        self.assertEqual(case["expected_action"], "advance")

    def test_correction_and_ambiguous_followup_are_represented_in_full_dialogues(self):
        correction = next(case for case in i5_ai_benchmark.CASES if case["id"] == "d06-contradiction-p2")
        self.assertTrue(correction["answer"].startswith("Corrigindo:"))
        self.assertIn("Começou ontem e há três semanas.",
                      [turn["text"] for turn in correction["previous_answers"]])
        followup = next(case for case in i5_ai_benchmark.CASES
                        if case["id"] == "d05-spontaneous-p8" and case["expected_action"] == "advance")
        self.assertTrue(followup["previous_answers"][-1]["text"].startswith("Talvez depois"))
        self.assertEqual(followup["expected_action"], "advance")
