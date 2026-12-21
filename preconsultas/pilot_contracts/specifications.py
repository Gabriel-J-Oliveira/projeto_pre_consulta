"""E1 contract specifications only: no Django, I/O, provider or domain integration."""
from copy import deepcopy

MAX_ID = 2**63 - 1
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_PAGES = 50
TOKEN_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,119}$"
SESSION_STATES = ("created", "awaiting_acceptance", "in_progress", "awaiting_confirmation",
                  "paused", "completed", "declined", "cancelled")
QUESTION_STATES = ("not_presented", "awaiting_answer", "evaluating",
                   "awaiting_clarification", "awaiting_decision", "resolved", "skipped")
DOCUMENT_STATES = ("received", "queued", "processing", "succeeded", "failed", "rejected")
ERROR_CODES = ("invalid_contract", "unsupported_version", "context_mismatch",
               "invalid_provenance", "stale_revision", "unauthorized",
               "provider_unavailable", "transient_failure", "uncertain_delivery",
               "processing_failed", "unsupported_media", "size_limit", "malformed_document")
QUESTIONS = tuple(f"P{i}" for i in range(10))


def text(maximum=8000, minimum=1, **extra):
    return {"type": "string", "minLength": minimum, "maxLength": maximum, **extra}


def integer(minimum=1, maximum=MAX_ID):
    return {"type": "integer", "minimum": minimum, "maximum": maximum}


def choice(*values):
    return {"type": "string", "enum": list(values)}


def literal(value):
    return {"const": value}


def nullable(spec):
    return {"oneOf": [spec, {"type": "null"}]}


def array(spec, maximum=100, minimum=0, unique=False):
    return {"type": "array", "items": spec, "minItems": minimum,
            "maxItems": maximum, "uniqueItems": unique}


def obj(**properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


TOKEN = text(120, pattern=TOKEN_PATTERN)
DIGEST = text(64, pattern=r"^[a-f0-9]{64}$")
TIME = text(40, format="date-time")
BOOL = {"type": "boolean"}
SCRIPT = obj(script_id=TOKEN, version=TOKEN)
REFERENCE = obj(source_id=integer(), version=DIGEST)
REFERENCES = array(REFERENCE, minimum=1)
DOC_REFERENCE = obj(document_id=integer(), version=DIGEST, status=choice(*DOCUMENT_STATES))
DOCUMENTS = array(DOC_REFERENCE)
MEDIA = obj(reference=TOKEN, mime_type=choice("application/pdf", "image/png", "image/jpeg", "image/webp"),
            filename=text(180, pattern=r"^[^/\\]+$"), size_bytes=integer(maximum=MAX_FILE_BYTES),
            sha256=DIGEST)
AUDIO_MEDIA = obj(reference=TOKEN, mime_type=text(64), filename=text(180, pattern=r"^[^/\\]+$"),
                  size_bytes=nullable(integer(maximum=MAX_ID)),
                  duration_seconds=nullable(integer(maximum=3600)), voice_note=BOOL)
INBOUND_MEDIA = obj(reference=TOKEN, mime_type=text(64), filename=text(180, pattern=r"^[^/\\]+$"),
                    size_bytes=nullable(integer(maximum=MAX_ID)),
                    width=nullable(integer(maximum=2**31 - 1)),
                    height=nullable(integer(maximum=2**31 - 1)),
                    page_count=nullable(integer(maximum=2**31 - 1)))
EXTRACTOR = obj(extractor_id=TOKEN, version=TOKEN)
SOURCE = obj(
    source_id=integer(), session_id=integer(), version=DIGEST,
    kind=choice("message", "document_excerpt"), text=text(),
    provenance=obj(
        origin=choice("whatsapp_evolution", "document_processing"),
        input_contract=choice("channel.v1", "document.v1"), event_id=TOKEN,
        document=nullable(obj(document_id=integer(), version=DIGEST,
                              page=integer(maximum=MAX_PAGES)))))
SOURCES = array(SOURCE, minimum=1)
ITEM = obj(key=TOKEN, text=text(2000),
           basis=choice("source_excerpt", "derived", "simulation"), references=REFERENCES)
ITEMS = array(ITEM, maximum=50)
PARTICIPATION = obj(evidence_id=integer(), version=TOKEN,
                    scope=literal("project_demo"), accepted=literal(True))
QUESTION = obj(
    question_id=choice(*QUESTIONS), prompt=text(1000),
    allowed_fields=array(TOKEN, maximum=20, unique=True),
    required_fields=array(TOKEN, maximum=20, unique=True),
    completion_criteria=array(text(500), maximum=10, minimum=1),
    clarification_limit=literal(2), allow_unknown=BOOL, allow_decline=BOOL,
    skip_rule=choice("never", "routine_visit"))
AI_REQUEST = obj(context_id=DIGEST, participation=PARTICIPATION, script=SCRIPT,
                 question=nullable(QUESTION), prior_answers=ITEMS, sources=SOURCES)
EVALUATION = obj(
    classification=choice("sufficient", "partial", "ambiguous", "contradictory", "off_topic"),
    intent=choice("answer", "unknown", "decline", "correct", "stop"),
    extracted=ITEMS, missing_fields=array(TOKEN, maximum=20, unique=True),
    explanation=text(1000), clarification=nullable(text(1000)), evidence=REFERENCES)


def envelope(version, operation, data, *, unbound=False, definition=False):
    return obj(
        contract_version=literal(version), operation=literal(operation), request_id=TOKEN,
        session_id={"type": "null"} if definition else nullable(integer()) if unbound else integer(),
        expected_revision={"type": "null"} if unbound or definition else integer(0),
        data=data)


def schema(version, operations):
    entries = []
    for operation, data in operations.items():
        entries.append(envelope(version, operation, data,
                                unbound=version == "channel.v1",
                                definition=operation == "define"))
    entries.append(envelope(version, "error", obj(
        code=choice(*ERROR_CODES), retryable=BOOL,
        message=literal("Falha técnica; nenhuma ação autorizada pelo contrato.")),
        unbound=version == "channel.v1"))
    return {"$schema": "https://json-schema.org/draft/2020-12/schema",
            "title": version, "oneOf": entries}


CHANNEL_BASE = dict(
    origin=literal("whatsapp_evolution"), instance_id=TOKEN, participant_ref=TOKEN,
    provider_message_id=text(200), event_version=DIGEST, occurred_at=TIME, received_at=TIME)
CHANNEL = {
    "message_received": obj(**CHANNEL_BASE, direction=choice("inbound", "outbound"),
                            content={"oneOf": [obj(kind=literal("text"), text=text()),
                                               obj(kind=literal("document"), media=INBOUND_MEDIA,
                                                   caption=nullable(text())),
                                               obj(kind=literal("image"), media=INBOUND_MEDIA,
                                                   caption=nullable(text())),
                                               obj(kind=literal("audio"), media=AUDIO_MEDIA)]}),
    "message_edited": obj(**CHANNEL_BASE, direction=choice("inbound", "outbound"),
                          replacement=text()),
    "message_deleted": obj(**CHANNEL_BASE, direction=choice("inbound", "outbound")),
    "delivery_updated": obj(**CHANNEL_BASE, status=choice("accepted", "delivered", "read", "failed")),
    "connection_updated": obj(origin=literal("whatsapp_evolution"), instance_id=TOKEN,
                              event_version=DIGEST, occurred_at=TIME, received_at=TIME,
                              status=choice("connected", "disconnected", "connecting")),
}
INTERVIEW = {
    "define": obj(script=SCRIPT, scope=literal("project_demo"),
                  questions=array(QUESTION, maximum=10, minimum=10)),
    "snapshot": obj(
        script=SCRIPT, state=choice(*SESSION_STATES),
        resume_state=nullable(choice("awaiting_acceptance", "in_progress", "awaiting_confirmation")),
        current_question=nullable(choice(*QUESTIONS)),
        question_state=nullable(choice(*QUESTION_STATES)), clarification_count=integer(0, 2),
        recap_version=nullable(DIGEST), documents=DOCUMENTS,
        answers=array(obj(question_id=choice(*QUESTIONS),
                          outcome=choice("answered", "partial", "unknown", "declined", "not_applicable"),
                          text=nullable(text(2000)), references=array(REFERENCE),
                          reason=nullable(text(500))), maximum=10),
        closure=nullable(obj(confirmed_recap_version=DIGEST, confirmed_at=TIME,
                             confirmation_reference=REFERENCE))),
}
AI = {}
for operation in ("evaluate_answer", "next_question", "extract_structured", "build_summary"):
    AI[operation + ".request"] = deepcopy(AI_REQUEST)
    if operation == "evaluate_answer":
        result = EVALUATION
    elif operation == "next_question":
        result = obj(question_id=choice(*QUESTIONS), question=text(1000), references=REFERENCES)
    elif operation == "extract_structured":
        result = obj(items=ITEMS)
    else:
        result = obj(items=ITEMS, attention_points=ITEMS)
    AI[operation + ".response"] = obj(context_id=DIGEST, result=result)
DOCUMENT = {
    "process.request": obj(document_id=integer(), version=DIGEST, media=MEDIA,
                           extractor=EXTRACTOR, attempt=integer(1, 3)),
    "process.result": obj(document_id=integer(), version=DIGEST, extractor=EXTRACTOR,
                          attempt=integer(1, 3), status=choice("succeeded", "failed", "rejected"),
                          pages=array(obj(number=integer(maximum=MAX_PAGES), text=text(),
                                          version=DIGEST), maximum=MAX_PAGES),
                          error_code=nullable(choice(*ERROR_CODES)),
                          limitations=array(text(500), maximum=20)),
}
OUTBOUND = {
    "send": obj(outbound_id=TOKEN, participant_ref=TOKEN,
                question_id=nullable(choice(*QUESTIONS)),
                purpose=choice("invite", "question", "clarification", "decision", "recap", "closure"),
                text=text(4000), clarification_slot=nullable(integer(1, 2)), attempt=integer(1, 3)),
    "receipt": obj(outbound_id=TOKEN, attempt=integer(1, 3),
                   status=choice("pending", "sending", "accepted", "delivered", "failed", "uncertain", "cancelled"),
                   provider_message_id=nullable(text(200)),
                   error_code=nullable(choice(*ERROR_CODES))),
}
PUBLICATION = {
    "publish": obj(candidate_id=integer(), candidate_version=DIGEST, candidate_context=DIGEST,
                   previous_publication=nullable(obj(publication_id=integer(), revision=integer())),
                   expected_evidence_revision=integer(0), partial=BOOL,
                   pending_documents=DOCUMENTS, failed_documents=DOCUMENTS,
                   acknowledged_documents=DOCUMENTS),
    "withdraw": obj(publication_id=integer(), expected_publication_revision=integer(), reason=text(1000)),
    "receipt": obj(publication_id=integer(), revision=integer(),
                   status=choice("current", "requires_revalidation", "withdrawn"),
                   partial=BOOL, context_id=DIGEST, candidate_id=integer()),
}
REVIEW = {
    "action": obj(publication_id=integer(), publication_revision=integer(),
                  expected_review_revision=integer(0), action=choice("start", "correct", "complete"),
                  item_key=nullable(TOKEN), replacement=nullable(text(2000)),
                  reason=nullable(text(1000)), acknowledged_documents=DOCUMENTS),
    "receipt": obj(review_id=integer(), review_revision=integer(),
                   publication_id=integer(), publication_revision=integer(),
                   state=choice("pending", "in_review", "completed")),
}
EVIDENCE = {
    "changed": obj(document_id=integer(), document_version=DIGEST, result_version=DIGEST,
                   source_ids=array(integer(), minimum=1, unique=True),
                   previous_context=nullable(DIGEST), current_context=DIGEST,
                   change_type=choice("added", "replaced", "removed")),
}
OPERATIONS = {
    "channel.v1": CHANNEL, "interview.v1": INTERVIEW, "ai.v2": AI,
    "document.v1": DOCUMENT, "outbound.v1": OUTBOUND,
    "publication.v1": PUBLICATION, "medical_review.v1": REVIEW,
    "evidence.v1": EVIDENCE,
}
SCHEMAS = {version: schema(version, operations) for version, operations in OPERATIONS.items()}
