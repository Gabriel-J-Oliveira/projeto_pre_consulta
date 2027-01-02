import json
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from .conversational_ai import (InterpretationError, OllamaProvider, OpenAICompatibleProvider,
                                OpenAIResponsesProvider, ProviderCapabilities,
                                _configured_provider,
                                _http_failure_code, _validate_value_against_evidence,
                                _schema, interpret_answer, interpret_recap_correction,
                                validate_spontaneous_fields)
from .pilot_contracts.roster import question


ANSWER = "Ha 3 dias, era uma dor fraca e agora estou muita dificuldade de engolir."


class FakeProvider:
    name = "fake"

    def __init__(self, result):
        self.result = result
        self.calls = []

    def complete(self, *, system, user, schema):
        if "clarification_field" in schema.get("required", []):
            self.result.setdefault("clarification_field", None)
        self.calls.append((system, user, schema))
        return json.dumps(self.result, ensure_ascii=False), "fake-model-1"


class ConversationalAIContractTests(TestCase):
    def test_recap_correction_is_routed_to_one_stage_with_current_literal_evidence(self):
        provider = FakeProvider({
            "classification": "correction", "question_id": "P2", "extracted": [
                {"key": "onset", "value": "há três dias", "evidence": [
                    {"turn": "current", "quote": "começou há três dias"},
                ]},
            ],
        })
        result = interpret_recap_correction(
            "Na verdade, começou há três dias, não há cinco.",
            recap="Início e evolução: começou há cinco dias.",
            field_catalog={"onset": "P2", "evolution": "P2", "impact": "P3"},
            previous_answers={"P2": {"onset": "há cinco dias"}}, provider=provider,
        )
        self.assertEqual(result.question_id, "P2")
        self.assertEqual(result.fields, {"onset": "há três dias"})
        self.assertEqual(result.evidence["onset"][0]["quote"], "começou há três dias")
        self.assertEqual(provider.calls[0][1]["current_message"],
                         "Na verdade, começou há três dias, não há cinco.")

    def test_recap_correction_cannot_target_a_different_field_or_unanchored_text(self):
        provider = FakeProvider({
            "classification": "correction", "question_id": "P3", "extracted": [
                {"key": "onset", "value": "ontem", "evidence": [
                    {"turn": "current", "quote": "começou ontem"},
                ]},
            ],
        })
        with self.assertRaises(InterpretationError) as error:
            interpret_recap_correction(
                "Na verdade começou ontem.", recap="...", field_catalog={"onset": "P2", "impact": "P3"},
                previous_answers={"P2": {"onset": "há cinco dias"}}, provider=provider,
            )
        self.assertEqual(error.exception.code, "field_not_allowed")

    def test_recap_correction_rejects_unchanged_value_and_non_correction_shapes(self):
        provider = FakeProvider({
            "classification": "correction", "question_id": "P2", "extracted": [
                {"key": "onset", "value": "há três dias", "evidence": [
                    {"turn": "current", "quote": "há três dias"},
                ]},
            ],
        })
        with self.assertRaises(InterpretationError) as error:
            interpret_recap_correction(
                "Na verdade, há três dias.", recap="Início: há três dias.",
                field_catalog={"onset": "P2"}, previous_answers={"P2": {"onset": "há três dias"}},
                provider=provider,
            )
        self.assertEqual(error.exception.code, "unchanged_correction")
        provider.result = {"classification": "not_correction", "question_id": None, "extracted": []}
        result = interpret_recap_correction(
            "Obrigado.", recap="Confira o que você contou.", field_catalog={"onset": "P2"},
            previous_answers={}, provider=provider,
        )
        self.assertEqual((result.classification, result.question_id, result.fields), ("not_correction", None, {}))

    def test_official_openai_responses_transport_uses_deployment_owned_capabilities(self):
        provider = OpenAIResponsesProvider(
            "https://api.openai.com/v1", "gpt-test", "fictional-key",
            capabilities=ProviderCapabilities(reasoning_effort="low", max_output_tokens=640),
        )
        response = BytesIO(json.dumps({
            "status": "completed",
            "output": [{"type": "message", "content": [{"type": "output_text", "text": "{}"}]}],
            "usage": {"input_tokens": 112, "output_tokens": 21},
        }).encode())
        with patch("preconsultas.conversational_ai.build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value = response
            content, model = provider.complete(system="instructions", user={"fictional": True},
                                                schema=_schema(["onset"]))
        request = opener.return_value.open.call_args.args[0]
        sent = json.loads(request.data)
        self.assertTrue(request.full_url.endswith("/v1/responses"))
        self.assertEqual(request.get_header("Authorization"), "Bearer fictional-key")
        self.assertEqual(sent["instructions"], "instructions")
        self.assertEqual(sent["text"]["format"]["type"], "json_schema")
        self.assertTrue(sent["text"]["format"]["strict"])
        self.assertEqual(sent["reasoning"], {"effort": "low"})
        self.assertEqual(sent["max_output_tokens"], 640)
        self.assertNotIn("temperature", sent)
        self.assertEqual((content, model), ("{}", "gpt-test"))
        self.assertEqual(provider.last_metrics, {"rate_limit_retries": 0,
                                                "prompt_tokens": 112, "completion_tokens": 21})
        self.assertNotIn("fictional-key", repr(provider.capabilities))

    def test_official_responses_gateway_maps_private_image_and_pdf_references_to_native_parts(self):
        image_bytes = b"synthetic-png-image"
        pdf_bytes = b"%PDF-1.4 synthetic document"
        resolved = []

        def resolve(consultation_id, source):
            resolved.append((consultation_id, source["source_id"]))
            return image_bytes if source["kind"] == "image" else pdf_bytes

        provider = OpenAIResponsesProvider(
            "https://api.openai.com/v1", "gpt-test", "fictional-key", media_resolver=resolve,
        )
        user = {"consultation_id": 321, "sources": [
            {"source_id": 1, "version": "a" * 64, "kind": "image", "text": "",
             "media": {"reference": "img-ref", "mime_type": "image/png", "filename": "foto.png",
                       "size_bytes": len(image_bytes)}},
            {"source_id": 2, "version": "b" * 64, "kind": "pdf", "text": "",
             "media": {"reference": "pdf-ref", "mime_type": "application/pdf", "filename": "laudo.pdf",
                       "size_bytes": len(pdf_bytes)}},
        ]}
        response = BytesIO(json.dumps({
            "status": "completed",
            "output": [{"type": "message", "content": [{"type": "output_text", "text": "{}"}]}],
        }).encode())
        with patch("preconsultas.conversational_ai.build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value = response
            provider.complete(system="instructions", user=user, schema=_schema(["onset"]))
        sent = json.loads(opener.return_value.open.call_args.args[0].data)
        content = sent["input"][0]["content"]
        image_part, pdf_part = content[1:]
        self.assertEqual(image_part["type"], "input_image")
        self.assertEqual(image_part["image_url"], "data:image/png;base64," +
                         __import__("base64").b64encode(image_bytes).decode("ascii"))
        self.assertEqual((pdf_part["type"], pdf_part["filename"]), ("input_file", "evidence-2.pdf"))
        self.assertTrue(pdf_part["file_data"].startswith("data:application/pdf;base64,"))
        self.assertEqual(resolved, [(321, 1), (321, 2)])

    def test_official_responses_gateway_rejects_multimodal_sources_without_scope_or_resolver(self):
        user = {"sources": [{"source_id": 1, "kind": "pdf", "media": {
            "reference": "pdf-ref", "mime_type": "application/pdf", "filename": "laudo.pdf", "size_bytes": 8,
        }}]}
        provider = OpenAIResponsesProvider("https://api.openai.com/v1", "gpt-test", "fictional-key")
        with self.assertRaises(InterpretationError) as caught:
            provider.complete(system="instructions", user=user, schema=_schema(["onset"]))
        self.assertEqual(caught.exception.code, "multimodal_media_unavailable")

    def test_official_openai_responses_refusal_and_incomplete_status_fail_closed(self):
        provider = OpenAIResponsesProvider("https://api.openai.com/v1", "gpt-test", "fictional-key")
        cases = [
            ({"status": "completed", "output": [{"type": "message", "content": [
                {"type": "refusal", "refusal": "redacted"}]}]}, "provider_refusal"),
            ({"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"},
              "output": []}, "incomplete_response"),
        ]
        for payload, expected in cases:
            with self.subTest(expected=expected), patch("preconsultas.conversational_ai.build_opener") as opener:
                opener.return_value.open.return_value.__enter__.return_value = BytesIO(json.dumps(payload).encode())
                with self.assertRaises(InterpretationError) as error:
                    provider.complete(system="fictitious", user={}, schema=_schema(["onset"]))
            self.assertEqual(error.exception.code, expected)

    def test_provider_factory_keeps_openai_endpoint_model_and_capabilities_out_of_e3(self):
        flags = {
            "PRECONSULTA_CONVERSATIONAL_AI_ENABLED": "true",
            "PRECONSULTA_CONVERSATIONAL_AI_PROVIDER": "openai_responses",
            "PRECONSULTA_AI_ALLOW_EXTERNAL_DATA": "true",
            "PRECONSULTA_AI_MODEL": "gpt-test",
            "PRECONSULTA_AI_API_KEY": "fictional-key",
            "PRECONSULTA_AI_REASONING_EFFORT": "low",
            "PRECONSULTA_AI_MAX_OUTPUT_TOKENS": "640",
        }
        with patch.dict("os.environ", flags, clear=True):
            provider = _configured_provider()
        self.assertIsInstance(provider, OpenAIResponsesProvider)
        self.assertEqual(provider.endpoint, "https://api.openai.com/v1")
        self.assertEqual(provider.model, "gpt-test")
        self.assertEqual(provider.capabilities.reasoning_effort, "low")
        self.assertEqual(provider.capabilities.max_output_tokens, 640)

    def test_natural_p2_answer_accepts_normalized_values_with_literal_anchors(self):
        provider = FakeProvider({
            "classification": "partial",
            "extracted": [
                {"key": "onset", "value": "há 3 dias", "evidence": [{"turn": "current", "quote": "Ha 3 dias"}]},
                {"key": "evolution", "value": "dor fraca dificuldade engolir",
                 "evidence": [{"turn": "current", "quote": "era uma dor fraca e agora estou muita dificuldade de engolir"}]},
            ],
            "clarification": None,
        })
        result = interpret_answer(question(2), ANSWER, provider=provider)
        self.assertEqual(result.fields, {
            "onset": "há 3 dias", "evolution": "dor fraca dificuldade engolir",
        })
        self.assertEqual(result.evidence["onset"][0], {"turn": "current", "quote": "Ha 3 dias"})
        self.assertIn(ANSWER, provider.calls[0][1]["answer"])

    def test_unsupported_normalization_and_unanchored_evidence_are_rejected(self):
        provider = FakeProvider({
            "classification": "sufficient",
            "extracted": [{"key": "onset", "value": "começou há 30 dias",
                           "evidence": [{"turn": "current", "quote": "Ha 3 dias"}]}],
            "clarification": None,
        })
        with self.assertRaises(InterpretationError):
            interpret_answer(question(2), ANSWER, provider=provider)

    def test_validation_failures_have_safe_stage_specific_categories(self):
        provider = FakeProvider({
            "classification": "partial",
            "extracted": [{"key": "clinical_diagnosis", "value": "unsupported", "evidence": [
                {"turn": "current", "quote": "Ha 3 dias"},
            ]}],
            "clarification": None,
        })
        with self.assertRaises(InterpretationError) as error:
            interpret_answer(question(2), ANSWER, provider=provider)
        self.assertEqual(error.exception.code, "field_not_allowed")
        provider.result["extracted"][0]["value"] = "há 3 dias"
        provider.result["extracted"][0]["evidence"][0]["quote"] = "começou há três dias"
        with self.assertRaises(InterpretationError):
            interpret_answer(question(2), ANSWER, provider=provider)

    def test_normalized_value_cannot_reorder_or_repeat_source_facts(self):
        provider = FakeProvider({
            "classification": "sufficient",
            "extracted": [{"key": "evolution", "value": "engolir dificuldade dor fraca",
                           "evidence": [{"turn": "current",
                                         "quote": "era uma dor fraca e agora estou muita dificuldade de engolir"}]}],
            "clarification": None,
        })
        with self.assertRaises(InterpretationError) as error:
            interpret_answer(question(2), ANSWER, provider=provider)
        self.assertEqual(error.exception.code, "unsupported_normalized_value")

    def test_indefinite_article_cannot_become_a_numeric_count(self):
        with self.assertRaises(ValueError):
            _validate_value_against_evidence("1 dor", [{"quote": "uma dor"}], "reason")

    def test_negation_must_be_preserved_in_normalized_value(self):
        provider = FakeProvider({
            "classification": "sufficient", "extracted": [{"key": "allergies", "value": "alergias",
                "evidence": [{"turn": "current", "quote": "Não tenho alergias."}]}], "clarification": None,
        })
        with self.assertRaises(InterpretationError) as error:
            interpret_answer(question(6), "Não tenho alergias.", provider=provider)
        self.assertEqual(error.exception.code, "negation_not_preserved")

    def test_contextual_negative_uses_the_entire_current_answer_as_evidence(self):
        for answer in ("Não.", "Não possuo.", "N tenho.", "Nenhum."):
            with self.subTest(answer=answer):
                provider = FakeProvider({
                    "classification": "sufficient", "clarification": None,
                    "extracted": [{"key": "medication_use", "value": "não",
                                   "evidence": [{"turn": "current", "quote": answer}]}],
                })
                self.assertEqual(interpret_answer(question(5), answer, provider=provider).fields,
                                 {"medication_use": answer})

    def test_p7_interprets_intent_without_confusing_receipt_or_closure(self):
        cases = (
            ("Sim", "intends", 1),
            ("Pretendo enviar um anexo", "intends"),
            ("Pretendo mandá um anexu", "intends"),
            ("Não", "none", 0),
            ("Não", "finished", 1),
            ("Terminei de enviar", "finished"),
            ("Não sei ainda", "unknown"),
            ("Prefiro não responder", "declined"),
        )
        for case in cases:
            answer, value = case[:2]
            received = case[2] if len(case) == 3 else 0
            with self.subTest(answer=answer):
                provider = FakeProvider({
                    "classification": "sufficient", "extracted": [{
                        "key": "documents_decision", "value": value,
                        "evidence": [{"turn": "current", "quote": answer}],
                    }], "clarification": None, "clarification_field": None,
                })
                result = interpret_answer(
                    question(7), answer, field_catalog={"documents_decision": "P7"},
                    memory={}, document_activity={"received": received, "pending": int(bool(received)), "failed": 0},
                    provider=provider,
                )
                self.assertEqual(result.fields, {"documents_decision": value})
                self.assertEqual(result.evidence["documents_decision"][0]["quote"], answer)
                self.assertIn("P7", provider.calls[0][1]["field_catalog"]["documents_decision"])
                self.assertIn("não proíbe anexos", provider.calls[0][0])
                self.assertEqual(provider.calls[0][1]["document_activity"],
                                 {"received": received, "pending": int(bool(received)), "failed": 0})

    def test_p7_decision_requires_evidence_and_does_not_promote_ambivalence(self):
        provider = FakeProvider({
            "classification": "ambiguous", "extracted": [],
            "clarification": "Você já decidiu se pretende enviar arquivos?",
            "clarification_field": "documents_decision",
        })
        result = interpret_answer(question(7), "Ainda estou vendo.",
                                  field_catalog={"documents_decision": "P7"}, provider=provider)
        self.assertEqual(result.classification, "ambiguous")
        self.assertIsNone(result.fields.get("documents_decision"))

    def test_null_clarification_ignores_nonoperative_field_target(self):
        answer = "Consulta fictícia por desconforto no joelho."
        provider = FakeProvider({
            "classification": "sufficient", "extracted": [{
                "key": "reason", "value": "desconforto no joelho",
                "evidence": [{"turn": "current", "quote": answer}],
            }], "clarification": None, "clarification_field": "reason",
        })
        result = interpret_answer(question(1), answer, provider=provider)
        self.assertEqual(result.fields, {"reason": "desconforto no joelho"})
        self.assertIsNone(result.clarification)
        self.assertIsNone(result.clarification_field)

    def test_p7_short_answers_follow_the_prompt_context_of_received_files(self):
        for received, proposed, expected_error in ((0, "finished", True), (1, "none", True)):
            provider = FakeProvider({
                "classification": "sufficient", "extracted": [{
                    "key": "documents_decision", "value": proposed,
                    "evidence": [{"turn": "current", "quote": "Não"}],
                }], "clarification": None, "clarification_field": None,
            })
            with self.subTest(received=received, proposed=proposed):
                result = interpret_answer(
                    question(7), "Não", field_catalog={"documents_decision": "P7"},
                    document_activity={"received": received, "pending": 0, "failed": 0},
                    provider=provider,
                )
                self.assertTrue(expected_error)
                self.assertEqual(result.classification, "ambiguous")
                self.assertEqual(result.fields, {})

    def test_spontaneous_short_fact_keeps_exact_temporal_qualifier(self):
        self.assertIsNone(validate_spontaneous_fields(
            {"onset": "desde ontem"},
            {"onset": [{"turn": "current", "quote": "desde ontem"}]},
            {"reason"}, "Consulta de rotina; desde ontem.",
        ))

    def test_unknown_and_contradiction_cannot_be_reduced_to_a_short_negative(self):
        for answer in ("Não sei.", "Não quero responder.", "Não, mas tomo Alfa."):
            with self.subTest(answer=answer):
                provider = FakeProvider({
                    "classification": "sufficient", "clarification": None,
                    "extracted": [{"key": "medication_use", "value": "Não",
                                   "evidence": [{"turn": "current", "quote": "Não"}]}],
                })
                with self.assertRaises(InterpretationError):
                    interpret_answer(question(5), answer, provider=provider)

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

    def test_contextual_followup_is_scoped_to_still_missing_required_fields(self):
        provider = FakeProvider({"classification": "partial", "extracted": [],
                                 "clarification": "Quando começou?", "clarification_field": "onset"})
        result = interpret_answer(
            question(2), "Não sei explicar.", previous_fields={"onset": "há três dias"},
            field_catalog={"onset": "P2", "evolution": "P2", "impact": "P3"},
            memory={"onset": {"status": "known", "value": "há três dias"},
                    "impact": {"status": "known", "value": "dificuldade para dormir"}}, provider=provider,
        )
        self.assertIsNone(result.clarification)
        self.assertEqual(provider.calls[0][1]["missing_required_fields"], ["evolution"])
        self.assertIn("um único campo obrigatório ainda ausente", provider.calls[0][0])

    def test_prior_literal_evidence_completes_required_fields_without_reasking(self):
        answer = "A dor começou fraca e hoje está mais forte."
        provider = FakeProvider({
            "classification": "partial",
            "extracted": [{"key": "evolution", "value": "mais forte",
                           "evidence": [{"turn": "current", "quote": "está mais forte"}]}],
            "clarification": None,
        })
        result = interpret_answer(
            question(2), answer, previous_fields={"onset": "Há três dias"},
            previous_prompts=["Como evoluiu desde então?"], previous_answers=["Há três dias"], provider=provider,
        )
        self.assertEqual(result.classification, "sufficient")
        self.assertEqual(result.fields, {"evolution": "mais forte"})
        self.assertEqual(provider.calls[0][1]["previous_evidence"], {"onset": "Há três dias"})
        self.assertEqual(provider.calls[0][1]["previous_answers"], [
            {"turn": "prior_1", "question_id": None, "text": "Há três dias"},
        ])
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
        for keyword in ("minItems", "minLength", "maxLength", "maxItems"):
            self.assertNotIn(keyword, encoded)
        provider = FakeProvider({
            "classification": "sufficient", "extracted": [
                {"key": "onset", "value": "há 3 dias", "evidence": [{"turn": "current", "quote": "Ha 3 dias"}]},
                {"key": "evolution", "value": "dor fraca dificuldade engolir",
                 "evidence": [{"turn": "current", "quote": "era uma dor fraca e agora estou muita dificuldade de engolir"}]},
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

    def test_openai_compatible_json_object_mode_keeps_python_validation_contract(self):
        provider = OpenAICompatibleProvider("https://api.example.test/v1", "model", "test-key",
                                            response_format="json_object")
        response = BytesIO(json.dumps({"choices": [{"finish_reason": "stop", "message": {
            "refusal": None, "content": "{}"}}]}).encode())
        with patch("preconsultas.conversational_ai.build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value = response
            provider.complete(system="system", user={}, schema=_schema(["onset"]))
        request = opener.return_value.open.call_args.args[0]
        sent = json.loads(request.data)
        self.assertEqual(sent["response_format"], {"type": "json_object"})
        self.assertIn("schema", sent["messages"][0]["content"].casefold())
        self.assertEqual(request.get_header("User-agent"), "LumePreConsulta/1.0")

    def test_openai_compatible_sends_explicit_reasoning_effort_only_when_configured(self):
        provider = OpenAICompatibleProvider("https://api.example.test/v1", "qwen/qwen3.8-27b", "test-key",
                                            reasoning_effort="none")
        response = BytesIO(json.dumps({"choices": [{"finish_reason": "stop", "message": {
            "refusal": None, "content": "{}"}}]}).encode())
        with patch("preconsultas.conversational_ai.build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value = response
            provider.complete(system="system", user={}, schema=_schema(["onset"]))
        sent = json.loads(opener.return_value.open.call_args.args[0].data)
        self.assertEqual(sent["reasoning_effort"], "none")

    def test_openai_compatible_strict_schema_uses_portable_subset(self):
        provider = OpenAICompatibleProvider("https://api.example.test/v1", "qwen/qwen3.8-27b", "test-key",
                                            reasoning_effort="none")
        response = BytesIO(json.dumps({"choices": [{"finish_reason": "stop", "message": {
            "refusal": None, "content": "{}"}}]}).encode())
        with patch("preconsultas.conversational_ai.build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value = response
            provider.complete(system="system", user={"fictional": True}, schema=_schema(["onset"]))
        request = opener.return_value.open.call_args.args[0]
        sent = json.loads(request.data)
        strict = sent["response_format"]["json_schema"]
        self.assertTrue(strict["strict"])
        self.assertEqual(sent["reasoning_effort"], "none")
        self.assertEqual(request.get_header("User-agent"), "LumePreConsulta/1.0")
        self.assertNotIn("minItems", json.dumps(strict["schema"]))
        self.assertEqual(set(strict["schema"]["required"]), set(strict["schema"]["properties"]))

    def test_ollama_cpu_benchmark_can_disable_gpu_offload_explicitly(self):
        provider = OllamaProvider("http://127.0.0.1:11434", "fictional-model", num_gpu=0)
        response = BytesIO(json.dumps({"done": True, "done_reason": "stop",
                                       "message": {"content": "{}"}}).encode())
        with patch("preconsultas.conversational_ai.build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value = response
            provider.complete(system="system", user={}, schema=_schema(["onset"]))
        request = opener.return_value.open.call_args.args[0]
        sent = json.loads(request.data)
        self.assertEqual(sent["options"]["num_gpu"], 0)

    def test_operational_ollama_timeout_remains_capped_at_twenty_seconds(self):
        provider = OllamaProvider("http://127.0.0.1:11434", "fictional-model", timeout=300)
        self.assertEqual(provider.timeout, 20)
        self.assertFalse(provider.evaluation_mode)
        smaller_context = OllamaProvider("http://127.0.0.1:11434", "fictional-model", num_ctx=512)
        self.assertEqual(smaller_context.num_ctx, 2_048)

    def test_evaluation_ollama_allows_bounded_timeout_and_collects_sanitized_stream_metrics(self):
        provider = OllamaProvider("http://127.0.0.1:11434", "fictional-model", timeout=900,
                                  num_gpu=0, evaluation_mode=True)
        self.assertEqual(provider.timeout, 600)
        response = BytesIO(
            b'{"message":{"content":"{\\\"classification\\\":\\\"ambiguous\\\"}"},"done":false}\n'
            b'{"message":{"content":""},"done":true,"done_reason":"stop",'
            b'"load_duration":1000000000,"prompt_eval_duration":2000000000,"prompt_eval_count":90,'
            b'"eval_count":20,"eval_duration":4000000000}\n'
        )
        with patch("preconsultas.conversational_ai.build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value = response
            content, _ = provider.complete(system="fictitious", user={}, schema=_schema(["onset"]))
        request = opener.return_value.open.call_args.args[0]
        sent = json.loads(request.data)
        self.assertTrue(sent["stream"])
        self.assertEqual(provider.timeout, 600)
        self.assertEqual(content, '{"classification":"ambiguous"}')
        self.assertEqual(provider.last_metrics["load_ms"], 1000)
        self.assertEqual(provider.last_metrics["prompt_eval_ms"], 2000)
        self.assertEqual(provider.last_metrics["completion_tokens"], 20)
        self.assertEqual(provider.last_metrics["prompt_tokens"], 90)
        self.assertEqual(provider.last_metrics["tokens_per_second"], 5.0)
        self.assertGreaterEqual(provider.last_metrics["first_content_ms"], 0)
        self.assertGreaterEqual(provider.last_metrics["headers_ms"], 0)
        self.assertNotIn("fictitious", json.dumps(provider.last_metrics))

    def test_evaluation_distinguishes_truncated_generation_from_complete_bad_json(self):
        provider = OllamaProvider("http://127.0.0.1:11434", "fictional-model", timeout=60,
                                  evaluation_mode=True, num_predict=128)
        truncated = BytesIO(
            b'{"message":{"content":"{\\\"extracted\\\":["},"done":true,'
            b'"done_reason":"length","prompt_eval_count":75,"eval_count":128,'
            b'"eval_duration":1000000000}\n'
        )
        with patch("preconsultas.conversational_ai.build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value = truncated
            with self.assertRaises(InterpretationError) as error:
                provider.complete(system="fictitious", user={}, schema=_schema(["onset"]))
        self.assertEqual(error.exception.code, "generation_truncated")
        self.assertEqual(provider.last_metrics["done_reason"], "length")
        self.assertEqual(provider.last_metrics["prompt_tokens"], 75)
        self.assertEqual(provider.last_metrics["completion_tokens"], 128)

        complete = BytesIO(
            b'{"message":{"content":"not-json"},"done":true,"done_reason":"stop",'
            b'"prompt_eval_count":72,"eval_count":4,"eval_duration":1000000000}\n'
        )
        with patch("preconsultas.conversational_ai.build_opener") as opener:
            opener.return_value.open.return_value.__enter__.return_value = complete
            content, _ = provider.complete(system="fictitious", user={}, schema=_schema(["onset"]))
        self.assertEqual(content, "not-json")
        self.assertEqual(provider.last_metrics["done_reason"], "stop")

    def test_evaluation_output_limit_does_not_change_operational_limit_or_timeout(self):
        operational = OllamaProvider("http://127.0.0.1:11434", "fictional-model",
                                     timeout=600, num_predict=900)
        diagnostic = OllamaProvider("http://127.0.0.1:11434", "fictional-model", timeout=600,
                                    evaluation_mode=True, num_predict=900)
        self.assertEqual(operational.timeout, 20)
        self.assertEqual(operational.num_predict, 320)
        self.assertEqual(diagnostic.timeout, 600)
        self.assertEqual(diagnostic.num_predict, 900)

    def test_openai_http_error_is_sanitized_to_category(self):
        provider = OpenAICompatibleProvider("https://api.example.test/v1", "model", "test-key")
        failure = HTTPError("https://example.invalid", 400, "rejected", {}, BytesIO(b"private echoed body"))
        with patch("preconsultas.conversational_ai.build_opener") as opener:
            opener.return_value.open.side_effect = failure
            with self.assertRaises(InterpretationError) as error:
                provider.complete(system="test", user={}, schema=_schema(["onset"]))
        self.assertEqual(error.exception.code, "provider_request_rejected")
        self.assertNotIn("private", str(error.exception))

    def test_openai_rate_limit_retries_once_only_when_short_retry_after_is_supplied(self):
        provider = OpenAICompatibleProvider("https://api.example.test/v1", "model", "test-key")
        limited = HTTPError("https://example.invalid", 429, "limited", {"Retry-After": "1"}, BytesIO(b""))
        good = BytesIO(json.dumps({"choices": [{"finish_reason": "stop", "message": {
            "refusal": None, "content": "{}"}}]}).encode())
        with (patch("preconsultas.conversational_ai.build_opener") as opener,
              patch("preconsultas.conversational_ai.sleep") as sleep):
            opener.return_value.open.side_effect = [limited, _ResponseContext(good)]
            content, _ = provider.complete(system="test", user={}, schema=_schema(["onset"]))
        self.assertEqual(content, "{}")
        self.assertEqual(opener.return_value.open.call_count, 2)
        sleep.assert_called_once_with(1)

    def test_openai_rate_limit_without_safe_retry_window_is_reported_not_retried(self):
        provider = OpenAICompatibleProvider("https://api.example.test/v1", "model", "test-key")
        limited = HTTPError("https://example.invalid", 429, "limited", {"Retry-After": "60"}, BytesIO(b""))
        with patch("preconsultas.conversational_ai.build_opener") as opener:
            opener.return_value.open.side_effect = limited
            with self.assertRaises(InterpretationError) as error:
                provider.complete(system="test", user={}, schema=_schema(["onset"]))
        self.assertEqual(error.exception.code, "provider_rate_limited")
        self.assertEqual(error.exception.retry_after, 60)
        self.assertEqual(opener.return_value.open.call_count, 1)


class _ResponseContext:
    def __init__(self, response):
        self.response = response

    def __enter__(self):
        return self.response

    def __exit__(self, *_args):
        return False


class GlobalInterpretationTests(TestCase):
    def test_one_call_extracts_five_fields_without_losing_qualifiers(self):
        values = {
            "reason": "dor no joelho", "onset": "começou faz três dias",
            "evolution": "piorou bastante hoje", "impact": "não consigo caminhar à noite",
            "allergies": "não tive alergia desde janeiro",
        }
        catalog = dict(zip(values, ("P1", "P2", "P2", "P3", "P6")))
        provider = FakeProvider({
            "classification": "sufficient", "clarification": None,
            "extracted": [{"key": key, "value": value, "evidence": [{"turn": "current", "quote": value}]}
                          for key, value in values.items()],
        })
        result = interpret_answer(question(1), "; ".join(values.values()), provider=provider,
                                  field_catalog=catalog, memory={"allergies": {"status": "missing"}})
        self.assertEqual(result.fields, values)
        self.assertEqual(len(provider.calls), 1)
        self.assertEqual(provider.calls[0][1]["session_memory"], {"allergies": {"status": "missing"}})

    def test_short_negative_is_not_evidence_for_an_unasked_stage(self):
        provider = FakeProvider({
            "classification": "ambiguous", "clarification": None,
            "extracted": [{"key": "allergies", "value": "Não tem", "evidence": [{"turn": "current", "quote": "Não tem"}]}],
        })
        reply = interpret_answer(question(2), "Não tem", provider=provider, field_catalog={"allergies": "P6"})
        self.assertEqual(reply.fields, {})

    def test_off_topic_proposal_does_not_add_observations(self):
        provider = FakeProvider({
            "classification": "off_topic", "clarification": None,
            "extracted": [{"key": "history", "value": "gosto muito de futebol",
                           "evidence": [{"turn": "current", "quote": "gosto muito de futebol"}]}],
        })
        reply = interpret_answer(question(2), "gosto muito de futebol", provider=provider,
                                 field_catalog={"history": "P4"})
        self.assertEqual(reply.fields, {})


    def test_global_p2_keeps_impact_and_drops_a_separate_invalid_field(self):
        text = "Começou há três dias, piorou bastante hoje e tenho dificuldade para caminhar e ficar em pé."
        values = {"onset": "há três dias", "evolution": "piorou bastante hoje",
                  "impact": "tenho dificuldade para caminhar e ficar em pé", "history": "cirurgia inventada"}
        provider = FakeProvider({
            "classification": "sufficient", "clarification": None,
            "extracted": [{"key": key, "value": "mobilidade limitada" if key == "impact" else value,
                           "evidence": [{"turn": "current", "quote": value}]} for key, value in values.items()],
        })
        reply = interpret_answer(question(2), text, provider=provider,
                                 field_catalog={"onset": "P2", "evolution": "P2", "impact": "P3", "history": "P4"})
        self.assertEqual(reply.fields, {key: values[key] for key in ("onset", "evolution", "impact")})
