"""E1 specification tests only; future runtime scenarios are documented separately."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from .pilot_contracts import PilotContractError, bind_context, fingerprint, loads, validate, validate_pair
from .pilot_contracts.examples import document, evaluation_cases, examples, negative_examples, reference
from .pilot_contracts.roster import PROMPTS, SCRIPT, question
from .pilot_contracts.specifications import MAX_FILE_BYTES, OPERATIONS, QUESTIONS, SCHEMAS

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs" / "contracts" / "pilot"


class PilotContractTests(unittest.TestCase):
    def setUp(self):
        self.samples = examples()

    def sample(self, key):
        return deepcopy(self.samples[key])

    def rejected(self, payload, code="invalid_contract", request=None):
        with self.assertRaises(PilotContractError) as caught:
            validate_pair(request, payload) if request else validate(payload)
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(str(caught.exception), "Contrato do piloto inválido.")

    def evaluation(self):
        return self.sample("ai.v2/evaluate_answer.request"), self.sample("ai.v2/evaluate_answer.response")

    def closed_snapshot(self):
        result = self.sample("interview.v1/snapshot")
        result["data"].update(
            state="completed", current_question=None, question_state=None,
            recap_version="a" * 64, answers=[
                {"question_id": q, "outcome": "answered" if q in ("P0", "P9") else "unknown",
                 "text": "Confirmação fictícia." if q in ("P0", "P9") else None,
                 "references": [reference()], "reason": None} for q in QUESTIONS],
            closure={"confirmed_recap_version": "a" * 64, "confirmed_at": "2026-11-19T12:00:00Z",
                     "confirmation_reference": reference()})
        return result

    def test_every_contract_operation_and_error_has_an_example(self):
        expected = {f"{version}/{operation}" for version, operations in OPERATIONS.items()
                    for operation in (*operations, "error")}
        expected.update({"channel.v1/message_received.image", "channel.v1/message_received.pdf"})
        self.assertEqual(set(self.samples), expected)
        for key, payload in self.samples.items():
            with self.subTest(key=key):
                before = deepcopy(payload)
                with patch("socket.create_connection", side_effect=AssertionError("Network forbidden")):
                    detached = validate(payload)
                self.assertEqual(before, payload)
                self.assertEqual(detached, payload)
                self.assertIsNot(detached, payload)

    def test_six_correlated_pairs(self):
        pairs = [(f"ai.v2/{op}.request", f"ai.v2/{op}.response")
                 for op in ("evaluate_answer", "next_question", "extract_structured", "build_summary")]
        pairs += [("document.v1/process.request", "document.v1/process.result"),
                  ("outbound.v1/send", "outbound.v1/receipt")]
        for request, response in pairs:
            with self.subTest(request=request):
                validate_pair(self.samples[request], self.samples[response])

    def test_committed_schemas_and_fixtures_match_specifications(self):
        for version, schema in SCHEMAS.items():
            self.assertEqual(json.loads((DOCS / "schemas" / f"{version}.schema.json").read_text("utf-8")), schema)
        self.assertEqual(json.loads((DOCS / "fixtures" / "valid.json").read_text("utf-8")), self.samples)
        self.assertEqual(json.loads((DOCS / "fixtures" / "invalid.json").read_text("utf-8")), negative_examples())
        self.assertEqual(json.loads((DOCS / "fixtures" / "evaluation-cases.json").read_text("utf-8")),
                         evaluation_cases())

    def test_curated_invalid_examples(self):
        for case in negative_examples():
            with self.subTest(case=case["id"]):
                message = self.sample(case["base"])
                for change in case["changes"]:
                    parent = message
                    for key in change["path"][:-1]:
                        parent = parent[key]
                    parent[change["path"][-1]] = change["value"]
                request = self.sample(case["pair_with"]) if case["pair_with"] else None
                self.rejected(message, case["expected_code"], request)

    def test_unknown_fields_at_envelope_and_data_rejected_for_all_operations(self):
        for name, original in self.samples.items():
            for location in ("envelope", "data"):
                with self.subTest(name=name, location=location):
                    message = deepcopy(original)
                    (message if location == "envelope" else message["data"])["unknown"] = "forbidden"
                    self.rejected(message)

    def test_missing_required_field_rejected_for_all_operations(self):
        for name, original in self.samples.items():
            with self.subTest(name=name):
                message = deepcopy(original)
                del message["data"][next(iter(message["data"]))]
                self.rejected(message)

    def test_json_duplicate_keys_nonfinite_and_non_objects_rejected(self):
        encoded = json.dumps(self.samples["outbound.v1/send"])
        with self.assertRaises(PilotContractError):
            loads(encoded.replace('"attempt": 1', '"attempt": 1, "attempt": 2'))
        for raw in ("[]", "null", '{"contract_version":NaN}', '{"contract_version":Infinity}'):
            with self.subTest(raw=raw), self.assertRaises(PilotContractError):
                loads(raw)

    def test_controls_surrogates_and_allowed_unicode(self):
        for character in ("\0", "\x01", "\x7f", "\x85", "\x9f", "\ud800"):
            request = self.sample("ai.v2/evaluate_answer.request")
            request["data"]["sources"][0]["text"] += character
            self.rejected(bind_context(request))
        request = self.sample("ai.v2/evaluate_answer.request")
        request["data"]["sources"][0]["text"] = "Informação fictícia: ação, 日本語, 🙂.\n\t"
        validate(bind_context(request))

    def test_timezone_required_and_invalid_dates_rejected(self):
        for timestamp in ("2026-11-19T12:00:00", "2026-02-30T12:00:00Z", "not-a-date"):
            payload = self.sample("channel.v1/message_received")
            payload["data"]["occurred_at"] = timestamp
            self.rejected(payload)

    def test_channel_audio_descriptor_accepts_native_opus_metadata_without_audio_bytes(self):
        payload = self.sample("channel.v1/message_received")
        payload["data"]["content"] = {
            "kind": "audio", "media": {
                "reference": "a" * 64, "mime_type": "audio/ogg", "filename": "whatsapp-audio.ogg",
                "size_bytes": 10_485_760, "duration_seconds": 45, "voice_note": True,
            },
        }
        self.assertEqual(validate(payload), payload)
        payload["data"]["content"]["media"]["size_bytes"] = 2**63
        self.rejected(payload)

    def test_source_ids_and_references_must_be_unique(self):
        request, response = self.evaluation()
        request["data"]["sources"] *= 2
        self.rejected(bind_context(request))
        request, response = self.evaluation()
        response["data"]["result"]["evidence"] *= 2
        self.rejected(response, request=request)

    def test_wrong_request_operation_and_correlation_rejected(self):
        request, original = self.evaluation()
        for field, value in (("session_id", 999), ("request_id", "another-job"),
                              ("expected_revision", 999), ("operation", "build_summary.response")):
            response = (self.sample("ai.v2/build_summary.response") if field == "operation"
                        else deepcopy(original))
            response[field] = value
            self.rejected(response, "context_mismatch", request)

    def test_prior_answers_cannot_reference_foreign_sources(self):
        request, _ = self.evaluation()
        request["data"]["prior_answers"] = [{"key": "prior", "text": "Fictício.", "basis": "derived",
                                             "references": [{"source_id": 999, "version": "a" * 64}]}]
        self.rejected(bind_context(request), "invalid_provenance")

    def test_document_provenance_is_distinct_from_channel(self):
        request, _ = self.evaluation()
        request["data"]["sources"][0].update(kind="document_excerpt")
        self.rejected(bind_context(request), "invalid_provenance")
        request["data"]["sources"][0]["provenance"].update(
            origin="document_processing", input_contract="document.v1",
            document={"document_id": 9, "version": "a" * 64, "page": 1})
        validate(bind_context(request))

    def test_unknown_decline_stop_cannot_invent_facts_or_request_clarification(self):
        for intent in ("unknown", "decline", "stop"):
            request, response = self.evaluation()
            response["data"]["result"].update(classification="partial", intent=intent)
            self.rejected(response, request=request)
            response["data"]["result"]["extracted"] = []
            validate_pair(request, response)
            response["data"]["result"]["clarification"] = "Outra pergunta?"
            self.rejected(response, request=request)

    def test_sufficient_requires_required_fields_without_missing_or_clarification(self):
        request, response = self.evaluation()
        for field, value in (("extracted", []), ("missing_fields", ["medication_name"]),
                              ("clarification", "Pode esclarecer?")):
            altered = deepcopy(response)
            altered["data"]["result"][field] = value
            self.rejected(altered, request=request)

    def test_off_topic_response_cannot_extract_facts(self):
        request, response = self.evaluation()
        response["data"]["result"]["classification"] = "off_topic"
        self.rejected(response, request=request)

    def test_generic_roster_order_and_critical_questions(self):
        script = self.sample("interview.v1/define")
        self.assertEqual(SCRIPT["version"], "generic-3")
        self.assertEqual([question(i)["question_id"] for i in range(10)], list(QUESTIONS))
        self.assertIn("Ex.: começou há três dias", PROMPTS[2])
        self.assertIn("pode enviar", PROMPTS[7])
        self.assertIn("em qualquer momento", PROMPTS[7])
        script["data"]["questions"][0]["allow_unknown"] = True
        self.rejected(script)
        script = self.sample("interview.v1/define")
        script["data"]["questions"].reverse()
        self.rejected(script)
        script = self.sample("interview.v1/define")
        script["data"]["questions"][4]["skip_rule"] = "routine_visit"
        self.rejected(script)

    def test_closed_interview_can_keep_processing_and_failed_documents(self):
        snapshot = self.closed_snapshot()
        snapshot["data"]["documents"] += [document("failed", document_id=10)]
        validate(snapshot)

    def test_stale_recap_or_unconfirmed_closure_rejected(self):
        snapshot = self.closed_snapshot()
        snapshot["data"]["closure"]["confirmed_recap_version"] = "b" * 64
        self.rejected(snapshot, "stale_revision")
        snapshot = self.closed_snapshot()
        snapshot["data"]["closure"] = None
        self.rejected(snapshot)

    def test_pause_and_decision_require_explicit_snapshot_information(self):
        snapshot = self.sample("interview.v1/snapshot")
        snapshot["data"]["state"] = "paused"
        self.rejected(snapshot)
        snapshot["data"]["resume_state"] = "in_progress"
        validate(snapshot)
        snapshot["data"]["question_state"] = "awaiting_decision"
        self.rejected(snapshot)
        snapshot["data"]["clarification_count"] = 2
        validate(snapshot)

    def test_unknown_answer_is_not_a_negative_fact(self):
        snapshot = self.sample("interview.v1/snapshot")
        snapshot["data"]["answers"] = [{"question_id": "P6", "outcome": "unknown",
                                         "text": "Sem alergias.", "references": [reference()], "reason": None}]
        self.rejected(snapshot)
        snapshot["data"]["answers"][0]["text"] = None
        validate(snapshot)

    def test_document_limits_filename_and_processing_result(self):
        request = self.sample("document.v1/process.request")
        request["data"]["media"]["size_bytes"] = MAX_FILE_BYTES
        validate(request)
        for filename in ("../file.pdf", "folder\\file.pdf", "file\n.pdf"):
            altered = deepcopy(request)
            altered["data"]["media"]["filename"] = filename
            self.rejected(altered)
        result = self.sample("document.v1/process.result")
        result["data"].update(status="failed", pages=[], error_code="processing_failed")
        validate(result)
        result["data"]["error_code"] = None
        self.rejected(result)

    def test_document_result_binds_version_attempt_and_extractor(self):
        request = self.sample("document.v1/process.request")
        original = self.sample("document.v1/process.result")
        for field, value in (("version", "a" * 64), ("document_id", 10), ("attempt", 2),
                              ("extractor", {"extractor_id": "other", "version": "2"})):
            result = deepcopy(original)
            result["data"][field] = value
            self.rejected(result, "context_mismatch", request)

    def test_uncertain_delivery_is_not_success_or_retryable_error(self):
        receipt = self.sample("outbound.v1/receipt")
        receipt["data"].update(status="uncertain", error_code=None)
        self.rejected(receipt)
        receipt["data"]["error_code"] = "uncertain_delivery"
        validate(receipt)
        error = self.sample("outbound.v1/error")
        error["data"]["code"] = "uncertain_delivery"
        self.rejected(error)
        error["data"]["retryable"] = False
        validate(error)

    def test_partial_publication_acknowledges_exact_pending_and_failed_versions(self):
        publish = self.sample("publication.v1/publish")
        publish["data"]["failed_documents"] = [document("failed", 10)]
        self.rejected(publish)
        publish["data"]["acknowledged_documents"].append(document("failed", 10))
        validate(publish)
        publish["data"]["acknowledged_documents"][0]["version"] = "a" * 64
        self.rejected(publish)

    def test_full_publication_has_no_unacknowledged_document_gaps(self):
        publish = self.sample("publication.v1/publish")
        publish["data"]["partial"] = False
        self.rejected(publish)
        publish["data"].update(pending_documents=[], failed_documents=[], acknowledged_documents=[])
        validate(publish)

    def test_medical_correction_does_not_accept_implicit_replacement(self):
        review = self.sample("medical_review.v1/action")
        review["data"]["action"] = "correct"
        self.rejected(review)
        review["data"].update(item_key="summary-1", replacement="Correção médica fictícia.",
                              reason="Ajuste demonstrativo.")
        validate(review)

    def test_evidence_event_must_change_context(self):
        event = self.sample("evidence.v1/changed")
        event["data"]["current_context"] = event["data"]["previous_context"]
        self.rejected(event, "context_mismatch")

    def test_ai_v1_assets_preserved_at_approved_baseline(self):
        manifest = json.loads((DOCS / "fixtures" / "ai-v1-baseline.json").read_text("utf-8"))
        self.assertEqual(manifest["base_commit"], "7be9a2727666604e41f1d12a9b5de69eb1436f22")
        for relative, expected in manifest["sha256_lf"].items():
            with self.subTest(file=relative):
                actual = hashlib.sha256((ROOT / relative).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                self.assertEqual(actual, expected)

    def test_semantic_dataset_is_specified_without_claiming_model_execution(self):
        cases = evaluation_cases()
        self.assertEqual(len(cases), 24)
        self.assertEqual({c["status"] for c in cases}, {"specified_not_executed"})
        self.assertTrue({"stop", "decline", "unknown", "correct"} <= {c["expected_intent"] for c in cases})



    def test_closed_snapshot_requires_all_blocks_and_confirmation_source(self):
        snapshot = self.closed_snapshot()
        snapshot["data"]["answers"] = []
        self.rejected(snapshot)
        snapshot = self.closed_snapshot()
        snapshot["data"]["closure"]["confirmation_reference"]["source_id"] = 999
        self.rejected(snapshot, "invalid_provenance")

    def test_acceptance_cannot_be_replaced_by_unknown(self):
        from .pilot_contracts.examples import question
        request, response = self.evaluation()
        request["data"]["question"] = question(0)
        request = bind_context(request)
        response["data"]["context_id"] = request["data"]["context_id"]
        response["data"]["result"].update(classification="partial", intent="unknown", extracted=[])
        self.rejected(response, request=request)

    def test_event_identity_ignores_transport_retries_but_distinguishes_edit_versions(self):
        from .pilot_contracts.validation import event_identity
        first = self.sample("channel.v1/message_received")
        retry = deepcopy(first)
        retry["request_id"] = "another-delivery"
        retry["data"]["received_at"] = "2026-11-19T12:05:00Z"
        self.assertEqual(event_identity(first), event_identity(retry))
        retry["data"]["event_version"] = "b" * 64
        retry["data"]["content"]["text"] = "Mesmo ID com conteúdo diferente."
        self.assertEqual(event_identity(first), event_identity(retry))
        edit = self.sample("channel.v1/message_edited")
        edited_again = deepcopy(edit)
        edited_again["data"]["event_version"] = "b" * 64
        self.assertNotEqual(event_identity(edit), event_identity(edited_again))


    def test_paused_snapshot_preserves_a_valid_resume_position(self):
        snapshot = self.sample("interview.v1/snapshot")
        snapshot["data"].update(state="paused", resume_state="in_progress",
                                current_question=None, question_state=None)
        self.rejected(snapshot)
        snapshot["data"].update(current_question="P5", question_state="awaiting_answer",
                                resume_state="awaiting_confirmation")
        self.rejected(snapshot)
        snapshot["data"].update(current_question="P9", recap_version="a" * 64)
        validate(snapshot)

    def test_onset_without_evolution_is_not_a_sufficient_answer(self):
        from .pilot_contracts.examples import question
        request, response = self.evaluation()
        request["data"]["question"] = question(2)
        request["data"]["sources"][0]["text"] = "Começou ontem."
        request = bind_context(request)
        response["data"]["context_id"] = request["data"]["context_id"]
        output = response["data"]["result"]
        output["extracted"][0].update(key="onset", text="Começou ontem.")
        self.rejected(response, request=request)
        output.update(classification="partial", missing_fields=["evolution"],
                      clarification="Como evoluiu desde então?")
        validate_pair(request, response)
