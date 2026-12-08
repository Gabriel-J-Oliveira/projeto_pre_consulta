"""Bounded offline validation of the E1 JSON-Schema profile and cross-message rules."""
from copy import deepcopy
from datetime import datetime
import hashlib
import json
import re

from .specifications import ERROR_CODES, OPERATIONS, SCHEMAS, QUESTIONS

MAX_WIRE_BYTES = 8 * 1024 * 1024
GENERIC_MESSAGE = "Contrato do piloto inválido."
DATE_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$")
RETRYABLE = {"provider_unavailable", "transient_failure"}


class PilotContractError(Exception):
    def __init__(self, code="invalid_contract"):
        self.code = code
        super().__init__(GENERIC_MESSAGE)


def require(condition, code="invalid_contract"):
    if not condition:
        raise PilotContractError(code)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def fingerprint(value):
    return hashlib.sha256(canonical(value).encode("ascii")).hexdigest()


def bind_context(request):
    result = deepcopy(request)
    result["data"]["context_id"] = ""
    result["data"]["context_id"] = fingerprint(result)
    return result


def _walk(value, spec, depth=0):
    require(depth <= 32)
    if "oneOf" in spec:
        matches = 0
        for alternative in spec["oneOf"]:
            try:
                _walk(value, alternative, depth + 1)
            except PilotContractError:
                continue
            matches += 1
        require(matches == 1)
        return
    if "const" in spec:
        require(type(value) is type(spec["const"]) and value == spec["const"])
    if "enum" in spec:
        require(type(value) is str and value in spec["enum"])
    kind = spec.get("type")
    if kind == "object":
        require(type(value) is dict)
        require(set(value) == set(spec["required"]))
        for name, child in spec["properties"].items():
            _walk(value[name], child, depth + 1)
    elif kind == "array":
        require(type(value) is list)
        require(spec["minItems"] <= len(value) <= spec["maxItems"])
        if spec["uniqueItems"]:
            require(len({canonical(item) for item in value}) == len(value))
        for child in value:
            _walk(child, spec["items"], depth + 1)
    elif kind == "string":
        require(type(value) is str)
        require(spec.get("minLength", 0) <= len(value) <= spec.get("maxLength", MAX_WIRE_BYTES))
        if spec.get("minLength", 0):
            require(bool(value.strip()))
        require(not any((ord(c) < 32 and c not in "\n\r\t") or 0x7F <= ord(c) <= 0x9F
                        or 0xD800 <= ord(c) <= 0xDFFF for c in value))
        if "pattern" in spec:
            require(re.fullmatch(spec["pattern"], value) is not None)
        if spec.get("format") == "date-time":
            require(DATE_TIME.fullmatch(value) is not None)
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                require(parsed.utcoffset() is not None)
            except ValueError:
                raise PilotContractError() from None
    elif kind == "integer":
        require(type(value) is int)
        require(spec["minimum"] <= value <= spec["maximum"])
    elif kind == "boolean":
        require(type(value) is bool)
    elif kind == "null":
        require(value is None)


def _unique(items, field):
    keys = [item[field] for item in items]
    require(len(keys) == len(set(keys)))


def _documents(items):
    _unique(items, "document_id")


def _media(media):
    require(not any(character in media["filename"] for character in "\n\r\t"))


def _question(question):
    require(set(question["required_fields"]) <= set(question["allowed_fields"]))
    if question["skip_rule"] == "routine_visit":
        require(question["question_id"] in {"P2", "P3"})
    if question["question_id"] in {"P0", "P9"}:
        require(not question["allow_unknown"])


def _items(items, available):
    _unique(items, "key")
    for item in items:
        _references(item["references"], available)
        if item["basis"] == "source_excerpt":
            require(any(item["text"] in available[ref["source_id"]]["text"]
                        for ref in item["references"]), "invalid_provenance")


def _references(references, available):
    _unique(references, "source_id")
    for ref in references:
        source = available.get(ref["source_id"])
        require(source is not None and source["version"] == ref["version"], "invalid_provenance")


def _semantic(message):
    version, operation, data = message["contract_version"], message["operation"], message["data"]
    if operation == "error":
        require(data["retryable"] == (data["code"] in RETRYABLE))
        return
    if version == "channel.v1":
        if operation == "message_received" and data["content"]["kind"] == "document":
            _media(data["content"]["media"])
        return
    if version == "interview.v1":
        if operation == "define":
            require([q["question_id"] for q in data["questions"]] == list(QUESTIONS))
            for question in data["questions"]:
                _question(question)
            return
        _documents(data["documents"])
        _unique(data["answers"], "question_id")
        for answer in data["answers"]:
            if answer["outcome"] in {"answered", "partial"}:
                require(answer["text"] is not None and bool(answer["references"]))
            elif answer["outcome"] in {"unknown", "declined"}:
                require(answer["text"] is None and bool(answer["references"]))
            else:
                require(answer["text"] is None and answer["reason"] is not None)
        state = data["state"]
        require((state == "paused") == (data["resume_state"] is not None))
        require((state == "completed") == (data["closure"] is not None))
        require((data["current_question"] is None) == (data["question_state"] is None))
        if state in {"created", "completed", "cancelled", "declined"}:
            require(data["current_question"] is None)
        effective_state = data["resume_state"] if state == "paused" else state
        if effective_state == "awaiting_acceptance":
            require(data["current_question"] == "P0")
        if effective_state == "in_progress":
            require(data["current_question"] in QUESTIONS[1:9])
        if effective_state == "awaiting_confirmation":
            require(data["current_question"] == "P9" and data["recap_version"] is not None)
        if data["closure"] is not None:
            require({answer["question_id"] for answer in data["answers"]} == set(QUESTIONS))
            by_question = {answer["question_id"]: answer for answer in data["answers"]}
            require(all(by_question[q]["outcome"] == "answered" for q in ("P0", "P9")))
            require(data["closure"]["confirmation_reference"] in by_question["P9"]["references"],
                    "invalid_provenance")
            require(data["recap_version"] == data["closure"]["confirmed_recap_version"],
                    "stale_revision")
        if data["question_state"] == "awaiting_decision":
            require(data["clarification_count"] == 2)
        return
    if version == "ai.v2" and operation.endswith(".request"):
        if operation.startswith(("evaluate_answer.", "next_question.")):
            require(data["question"] is not None)
        if data["question"] is not None:
            _question(data["question"])
        _unique(data["sources"], "source_id")
        require([s["source_id"] for s in data["sources"]] ==
                sorted(s["source_id"] for s in data["sources"]))
        available = {source["source_id"]: source for source in data["sources"]}
        for source in data["sources"]:
            require(source["session_id"] == message["session_id"], "invalid_provenance")
            provenance = source["provenance"]
            if source["kind"] == "message":
                require(provenance["origin"] == "whatsapp_evolution" and
                        provenance["input_contract"] == "channel.v1" and
                        provenance["document"] is None, "invalid_provenance")
            else:
                require(provenance["origin"] == "document_processing" and
                        provenance["input_contract"] == "document.v1" and
                        provenance["document"] is not None, "invalid_provenance")
        _items(data["prior_answers"], available)
        require(bind_context(message)["data"]["context_id"] == data["context_id"], "context_mismatch")
        return
    if version == "document.v1":
        if operation == "process.request":
            _media(data["media"])
        else:
            _unique(data["pages"], "number")
            require([p["number"] for p in data["pages"]] == sorted(p["number"] for p in data["pages"]))
            success = data["status"] == "succeeded"
            require(success == bool(data["pages"]))
            require(success == (data["error_code"] is None))
        return
    if version == "outbound.v1":
        if operation == "send":
            require((data["purpose"] == "clarification") == (data["clarification_slot"] is not None))
            if data["purpose"] in {"question", "clarification", "decision"}:
                require(data["question_id"] is not None)
            if data["purpose"] == "invite":
                require(data["question_id"] == "P0")
            if data["purpose"] == "recap":
                require(data["question_id"] == "P9")
        else:
            if data["status"] in {"accepted", "delivered"}:
                require(data["provider_message_id"] is not None)
            if data["status"] == "failed":
                require(data["error_code"] is not None)
            if data["status"] == "uncertain":
                require(data["error_code"] == "uncertain_delivery")
        return
    if version == "publication.v1" and operation == "publish":
        pending, failed, acknowledged = (data[key] for key in
                                         ("pending_documents", "failed_documents", "acknowledged_documents"))
        all_documents = pending + failed
        _documents(all_documents)
        _documents(acknowledged)
        require(all(d["status"] in {"received", "queued", "processing"} for d in pending))
        require(all(d["status"] in {"failed", "rejected"} for d in failed))
        require(data["partial"] == bool(all_documents))
        require(sorted(canonical(d) for d in all_documents) ==
                sorted(canonical(d) for d in acknowledged))
        return
    if version == "medical_review.v1" and operation == "action":
        _documents(data["acknowledged_documents"])
        correction = data["action"] == "correct"
        require(correction == (data["item_key"] is not None))
        require(correction == (data["replacement"] is not None))
        require(not correction or data["reason"] is not None)
        return
    if version == "evidence.v1":
        require(data["previous_context"] != data["current_context"], "context_mismatch")


def validate(message):
    """Return a detached DTO. This does NOT authorize or persist any action."""
    try:
        require(type(message) is dict)
        version = message.get("contract_version")
        require(type(version) is str and version in SCHEMAS, "unsupported_version")
        require(len(canonical(message)) <= MAX_WIRE_BYTES)
        _walk(message, SCHEMAS[version])
        _semantic(message)
        return json.loads(canonical(message))
    except PilotContractError:
        raise
    except (TypeError, ValueError, KeyError, RecursionError, OverflowError):
        raise PilotContractError() from None


def validate_pair(request, response):
    """Correlate stored request/response; checking current DB revisions is a later service gate."""
    request, response = validate(request), validate(response)
    version, operation = request["contract_version"], request["operation"]
    expected = (operation.removesuffix(".request") + ".response" if version == "ai.v2"
                else "process.result" if version == "document.v1" and operation == "process.request"
                else "receipt" if version == "outbound.v1" and operation == "send" else None)
    require(expected is not None)
    require(response["operation"] == expected, "context_mismatch")
    for field in ("contract_version", "request_id", "session_id", "expected_revision"):
        require(request[field] == response[field], "context_mismatch")
    data, result = request["data"], response["data"]
    if version == "document.v1":
        for field in ("document_id", "version", "extractor", "attempt"):
            require(data[field] == result[field], "context_mismatch")
        return response
    if version == "outbound.v1":
        require(data["outbound_id"] == result["outbound_id"] and
                data["attempt"] == result["attempt"], "context_mismatch")
        return response
    require(data["context_id"] == result["context_id"], "context_mismatch")
    available = {source["source_id"]: source for source in data["sources"]}
    output = result["result"]
    if operation == "evaluate_answer.request":
        _items(output["extracted"], available)
        _references(output["evidence"], available)
        fields = set(data["question"]["allowed_fields"])
        extracted = {item["key"] for item in output["extracted"]}
        require(extracted <= fields and set(output["missing_fields"]) <= fields)
        require(not extracted.intersection(output["missing_fields"]))
        if output["intent"] == "unknown":
            require(data["question"]["allow_unknown"])
        if output["intent"] == "decline":
            require(data["question"]["allow_decline"])
        if output["intent"] in {"unknown", "decline", "stop"}:
            require(not extracted and output["clarification"] is None)
        if output["classification"] == "off_topic":
            require(not extracted)
        if output["classification"] == "sufficient":
            require(not output["missing_fields"] and output["clarification"] is None)
            if output["intent"] in {"answer", "correct"}:
                require(set(data["question"]["required_fields"]) <= extracted)
    elif operation == "next_question.request":
        require(output["question_id"] == data["question"]["question_id"])
        _references(output["references"], available)
    else:
        _items(output["items"], available)
        if operation == "build_summary.request":
            _items(output["attention_points"], available)
    return response


def loads(raw):
    """Strict JSON ingress: reject duplicate keys and nonfinite values."""
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result)
            result[key] = value
        return result

    def reject_constant(value):
        raise PilotContractError()

    try:
        require(type(raw) is str and len(raw.encode("utf-8")) <= MAX_WIRE_BYTES)
        return validate(json.loads(raw, object_pairs_hook=pairs, parse_constant=reject_constant))
    except PilotContractError:
        raise
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise PilotContractError() from None



def event_identity(message):
    """Stable normalized event key, NOT authentication or an ingestion operation."""
    message = validate(message)
    require(message["contract_version"] == "channel.v1" and message["operation"] != "error")
    data = message["data"]
    material = {"instance_id": data["instance_id"], "operation": message["operation"]}
    if "provider_message_id" in data:
        material.update(participant_ref=data["participant_ref"],
                        provider_message_id=data["provider_message_id"])
    if message["operation"] in {"message_edited", "delivery_updated", "connection_updated"}:
        material["event_version"] = data["event_version"]
    return fingerprint(material)
