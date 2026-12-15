import json
import os
from unittest import TestCase
from unittest.mock import patch

from . import i5_ai_benchmark
from .conversational_ai import InterpretationError
from .i5_extraction import extract_evidence
from .pilot_contracts.roster import question


class UnavailableProvider:
    name = "unavailable-test-provider"
    model = "fictional"

    def complete(self, **kwargs):
        raise InterpretationError("transport_unavailable")


class ExtractOnlyProvider:
    name = "extract-only-test"
    model = "fictional-extractor"

    def __init__(self, result):
        self.result = result
        self.calls = []
        self.last_metrics = {"prompt_tokens": 100}

    def complete(self, **kwargs):
        self.calls.append(kwargs)
        return json.dumps(self.result, ensure_ascii=False), self.model


class I5BenchmarkTests(TestCase):
    def test_independent_suite_has_at_least_fifty_multi_turn_scenarios_across_p1_p8(self):
        self.assertGreaterEqual(len(i5_ai_benchmark.CASES), 50)
        self.assertGreaterEqual(len(i5_ai_benchmark._DIALOGUES), 6)
        self.assertEqual(len({case["id"] for case in i5_ai_benchmark.CASES}), len(i5_ai_benchmark.CASES))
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

    def test_e5_only_baseline_is_separate_from_model_metrics(self):
        report = i5_ai_benchmark.run_e5_baseline()
        self.assertEqual(report["provider"], "deterministic_e5")
        self.assertEqual(report["scenarios"], 61)
        self.assertEqual(report["exact"], 19)
        self.assertEqual(report["classification_correct"], 33)
        self.assertEqual(report["field_sets_correct"], 20)
        self.assertEqual(report["actions_correct"], 34)
        self.assertEqual(report["conflict_sentinels_blocked"], 1)
        self.assertEqual(report["unexpected_advances"], [])
        self.assertNotIn("fallbacks", report)
        self.assertIn("unexpected_advances", report)
        self.assertTrue(all("answer" not in row for row in report["cases"]))

    def test_extract_only_contract_has_no_model_classification_or_action(self):
        provider = ExtractOnlyProvider({"extracted": [
            {"key": "onset", "evidence": [{"turn": "current", "quote": "Ha 3 dias"}]},
            {"key": "evolution", "evidence": [{
                "turn": "current", "quote": "era uma dor fraca e agora estou muita dificuldade de engolir",
            }]},
        ]})
        case = next(case for case in i5_ai_benchmark.CASES if case["id"] == "d01-natural-p2")
        result = extract_evidence(
            question(2), case["answer"], previous_fields=case["previous_fields"],
            previous_prompts=case["previous_prompts"], previous_answers=case["previous_answers"],
            provider=provider,
        )
        sent_user = provider.calls[0]["user"]
        self.assertEqual(result.fields.keys(), {"onset", "evolution"})
        self.assertNotIn("classification", sent_user)
        self.assertNotIn("action", sent_user)
        self.assertNotIn("classification", provider.calls[0]["schema"]["properties"])
        self.assertEqual(result.evidence["onset"][0]["quote"], "Ha 3 dias")

    def test_extract_only_rejects_unanchored_quotes_and_disallowed_keys(self):
        case = next(case for case in i5_ai_benchmark.CASES if case["id"] == "d01-natural-p2")
        for proposal in (
            {"extracted": [{"key": "onset", "evidence": [
                {"turn": "current", "quote": "Há 30 dias"}]}]},
            {"extracted": [{"key": "diagnosis", "evidence": [
                {"turn": "current", "quote": "Ha 3 dias"}]}]},
        ):
            with self.subTest(proposal=proposal), self.assertRaises(InterpretationError):
                extract_evidence(question(2), case["answer"], provider=ExtractOnlyProvider(proposal))

    def test_compact_context_retains_same_stage_turns_and_reduces_serialized_context(self):
        case = next(case for case in i5_ai_benchmark.CASES if case["id"] == "d05-spontaneous-p8-2")
        proposal = {"extracted": [{"key": "additional_information", "evidence": [
            {"turn": "current", "quote": "caminho para o trabalho"}]}]}
        full_provider, compact_provider = ExtractOnlyProvider(proposal), ExtractOnlyProvider(proposal)
        common = {"previous_fields": case["previous_fields"], "previous_prompts": case["previous_prompts"],
                  "previous_answers": case["previous_answers"]}
        extract_evidence(question(8), case["answer"], provider=full_provider, **common)
        extract_evidence(question(8), case["answer"], provider=compact_provider, compact=True, **common)
        full_turns = full_provider.calls[0]["user"]["previous_turns"]
        compact_turns = compact_provider.calls[0]["user"]["previous_turns"]
        self.assertLessEqual(len(compact_turns), len(full_turns))
        self.assertLess(len(json.dumps(compact_provider.calls[0]["user"], ensure_ascii=False)),
                        len(json.dumps(full_provider.calls[0]["user"], ensure_ascii=False)))
        self.assertTrue(all(item["question_id"] in {"P7", "P8"} for item in compact_turns))

    def test_extraction_hybrid_keeps_e5_contradiction_guard_authoritative(self):
        case = next(case for case in i5_ai_benchmark.CASES if case["id"] == "guard-p2-conflicting-times")
        provider = ExtractOnlyProvider({"extracted": [
            {"key": "onset", "evidence": [{"turn": "current", "quote": "ontem"}]},
        ]})
        result = extract_evidence(question(2), case["answer"], provider=provider)
        classification, fields, action = i5_ai_benchmark._resolve_extraction(case, result)
        self.assertNotEqual(classification, "sufficient")
        self.assertEqual(action, "clarify")
        self.assertFalse(fields)

    def test_extraction_keeps_negation_and_marks_missing_required_fields_partial(self):
        allergy = ExtractOnlyProvider({"extracted": [{"key": "allergies", "evidence": [
            {"turn": "current", "quote": "Não tenho alergia conhecida"}]}]})
        allergy_result = extract_evidence(question(6), "Não tenho alergia conhecida", provider=allergy)
        self.assertIn("Não", allergy_result.fields["allergies"])

        partial_case = dict(next(case for case in i5_ai_benchmark.CASES
                                 if case["id"] == "guard-p2-conflicting-times"))
        partial_case["answer"] = "Começou há quatro dias."
        onset = ExtractOnlyProvider({"extracted": [{"key": "onset", "evidence": [
            {"turn": "current", "quote": "Começou há quatro dias"}]}]})
        result = extract_evidence(question(2), "Começou há quatro dias", provider=onset)
        classification, fields, action = i5_ai_benchmark._resolve_extraction(partial_case, result)
        self.assertEqual(classification, "partial")
        self.assertEqual(fields, {"onset": "quatro dias"})
        self.assertEqual(action, "clarify")

    def test_extract_only_normalizes_document_choice_in_python_and_keeps_negation(self):
        document_case = next(case for case in i5_ai_benchmark.CASES if case["id"] == "d01-natural-p7")
        result = extract_evidence(
            question(7), document_case["answer"], provider=ExtractOnlyProvider({"extracted": [
                {"key": "documents_decision", "evidence": [{
                    "turn": "current", "quote": "Não vou enviar documentos",
                }]},
            ]}),
        )
        self.assertEqual(result.fields["documents_decision"], "none")
        self.assertEqual(result.evidence["documents_decision"][0]["quote"],
                         "Não vou enviar documentos")

    def test_correction_and_ambiguous_followup_are_represented_in_full_dialogues(self):
        correction = next(case for case in i5_ai_benchmark.CASES if case["id"] == "d06-contradiction-p2")
        self.assertTrue(correction["answer"].startswith("Corrigindo:"))
        self.assertIn("Começou ontem e há três semanas.",
                      [turn["text"] for turn in correction["previous_answers"]])
        followup = next(case for case in i5_ai_benchmark.CASES
                        if case["id"] == "d05-spontaneous-p8-2" and case["expected_action"] == "advance")
        self.assertTrue(followup["previous_answers"][-1]["text"].startswith("Talvez depois"))
        self.assertEqual(followup["expected_action"], "advance")
