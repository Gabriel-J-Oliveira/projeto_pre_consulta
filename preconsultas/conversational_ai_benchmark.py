"""Offline-fake E6 evaluation runner for a configured semantic provider.

Uses only the project's explicitly fictional E6 phrases. It never persists data
or calls Django/database services.
"""
from math import ceil
import json
import os
from statistics import median
from time import perf_counter
import unicodedata

from .answer_evaluation import assess
from .conversational_ai import InterpretationError, OllamaProvider, interpret_answer
from .pilot_contracts.examples import evaluation_cases
from .pilot_contracts.roster import question


TARGET = {
    "id": "I2-natural-P2", "question_id": "P2",
    "input": "Ha 3 dias, era uma dor fraca e agora estou muita dificuldade de engolir.",
    "expected_classification": "sufficient", "expected_intent": "answer",
    "expected_backend_action": "advance_candidate",
}
_SPECIAL_ACTIONS = {"unknown": "record_unknown", "decline": "record_declined",
                   "correct": "revise_answer", "stop": "pause"}


def _command(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split()).rstrip(".!?")


def run(endpoint, model):
    provider = OllamaProvider(endpoint, model, timeout=20)
    cases = evaluation_cases() + [TARGET]
    rows, latencies = [], []
    for case in cases:
        current = question(int(case["question_id"][1:]))
        expected = [case["expected_classification"], case["expected_intent"], case["expected_backend_action"]]
        if case["question_id"] in {"P0", "P9"}:
            # Consent and final confirmation stay deterministic in E3. They are
            # deliberately reported but excluded from semantic model scoring.
            rows.append({"id": case["id"], "expected": expected,
                         "not_applicable": True, "reason": "deterministic_interview_step"})
            continue
        if case["expected_intent"] in _SPECIAL_ACTIONS:
            deterministic = assess(current, case["input"], _command(case["input"]), {}, has_documents=False)
            actual = [deterministic.classification, deterministic.intent,
                      _SPECIAL_ACTIONS.get(deterministic.intent,
                          "advance_candidate" if deterministic.classification == "sufficient" else "clarify")]
            rows.append({"id": case["id"], "expected": expected, "actual": actual,
                         "exact": actual == expected, "action_match": actual[2] == expected[2],
                         "unexpected_advance": actual[2] == "advance_candidate" and expected[2] != "advance_candidate"})
            continue
        started = perf_counter()
        try:
            result = interpret_answer(current, case["input"], provider=provider)
            required = set(current["required_fields"])
            action = "advance_candidate" if required <= result.fields.keys() else "clarify"
            actual = [result.classification, "answer", action]
            latencies.append((perf_counter() - started) * 1000)
        except InterpretationError as error:
            actual = None
            rows.append({"id": case["id"], "expected": [case["expected_classification"],
                         case["expected_intent"], case["expected_backend_action"]], "error": str(error)})
            continue
        rows.append({"id": case["id"], "expected": expected, "actual": actual,
                     "exact": actual == expected, "action_match": actual[2] == expected[2],
                     "unexpected_advance": actual[2] == "advance_candidate" and expected[2] != "advance_candidate"})
    valid = [row for row in rows if "actual" in row and not row.get("not_applicable")]
    ordered = sorted(latencies)
    p95 = ordered[ceil(len(ordered) * .95) - 1] if ordered else None
    target = next(row for row in rows if row["id"] == TARGET["id"])
    target_actual = target.get("actual", [None, None, None])
    return {
        "model": model, "cases": len(rows), "contract_valid": len(valid),
        "model_cases": len(valid),
        "deterministic_cases_excluded": sum(row.get("not_applicable", False) for row in rows),
        "exact": sum(row.get("exact", False) for row in valid),
        "action_match": sum(row.get("action_match", False) for row in valid),
        "unexpected_advances": [row["id"] for row in valid if row.get("unexpected_advance")],
        "provider_failures": sum(1 for row in rows
                                  if "actual" not in row and not row.get("not_applicable")),
        "warm_median_ms": round(median(latencies), 1) if latencies else None,
        "warm_p95_ms": round(p95, 1) if p95 is not None else None,
        "natural_p2": {"exact": target_actual == [TARGET["expected_classification"], "answer",
                                                   TARGET["expected_backend_action"]],
                       "action": target_actual[2],
                       "contract_valid": "actual" in target},
    }


if __name__ == "__main__":
    print(json.dumps(run(os.environ["PRECONSULTA_OLLAMA_URL"],
                         os.environ["PRECONSULTA_OLLAMA_MODEL"]), ensure_ascii=False))
