"""Strict transcription.v1 contract tests; no model or provider dependency."""
from copy import deepcopy
from unittest import TestCase

from . import transcription_contract as contract


class TranscriptionContractTests(TestCase):
    def setUp(self):
        self.request = contract.make_request(
            request_id="transcribe-4-1", session_id=8, expected_revision=13,
            consent_event_id="event-2", source={
                "source_id": 4, "version": "a" * 64, "kind": "audio", "origin": "channel.v1",
                "event_id": "b" * 64,
                "media": {"reference": "c" * 32, "mime_type": "audio/ogg", "filename": "ficticio.ogg",
                          "size_bytes": 1024, "sha256": "d" * 64},
            },
        )
        self.response = {
            "contract_version": "transcription.v1", "operation": "transcribe.result",
            "request_id": self.request["request_id"], "session_id": self.request["session_id"],
            "expected_revision": self.request["expected_revision"], "context_id": self.request["context_id"],
            "source_id": self.request["source"]["source_id"],
            "source_version": self.request["source"]["version"], "status": "succeeded",
            "transcript": "Relato fictício.", "segments": [{"index": 0, "text": "Relato fictício."}],
            "error_code": None,
        }

    def test_request_and_result_are_correlated_to_one_audio_version(self):
        self.assertEqual(contract.validate_request(self.request), self.request)
        self.assertEqual(contract.validate_response(self.response, self.request), self.response)

    def test_request_context_and_audio_kind_are_strict(self):
        changed = deepcopy(self.request)
        changed["source"]["event_id"] = "e" * 64
        with self.assertRaises(contract.ContractError):
            contract.validate_request(changed)
        changed = deepcopy(self.request)
        changed["source"]["kind"] = "image"
        with self.assertRaises(contract.ContractError):
            contract.validate_request(changed)

    def test_result_cannot_change_source_or_claim_partial_success(self):
        changed = deepcopy(self.response)
        changed["source_version"] = "f" * 64
        with self.assertRaises(contract.ContractError):
            contract.validate_response(changed, self.request)
        changed = deepcopy(self.response)
        changed["status"] = "failed"
        changed["error_code"] = "transcription_failed"
        with self.assertRaises(contract.ContractError):
            contract.validate_response(changed, self.request)

    def test_failed_result_has_no_partial_text(self):
        response = deepcopy(self.response)
        response.update(status="failed", transcript=None, segments=[], error_code="provider_unavailable")
        self.assertEqual(contract.validate_response(response, self.request), response)

