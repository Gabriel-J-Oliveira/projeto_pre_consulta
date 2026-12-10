"""Durable inbox and outbox for the invitation and explicit P0 pilot reply."""
from datetime import datetime, timedelta, timezone as utc
import json
import re
from secrets import token_hex

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from . import interview
from .models import InterviewSession, PilotWhatsAppIncoming, PilotWhatsAppInvite
from .pilot_contracts import fingerprint, validate
from .pilot_contracts.validation import event_identity
from .whatsapp_evolution import EvolutionClient, EvolutionConfig, TransportError, phone_jid, valid_message_id

REPLY = re.compile(r"(ACEITO|RECUSO) ([A-F0-9]{12})", re.ASCII | re.IGNORECASE)
MAX_WEBHOOK_BYTES = 65536
CLAIM_TIMEOUT = timedelta(seconds=90)
BACKOFF = (5, 30)


class ChannelError(ValueError):
    pass


def normalize_recipient(number):
    if not isinstance(number, str):
        raise ChannelError("invalid_recipient")
    number = number.strip().removeprefix("+")
    if not re.fullmatch(r"[1-9][0-9]{7,14}", number):
        raise ChannelError("invalid_recipient")
    return number


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ChannelError("invalid_event")
        result[key] = value
    return result


def _bad_constant(_value):
    raise ChannelError("invalid_event")


def _parse(raw, instance):
    try:
        payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_object, parse_constant=_bad_constant)
    except (ValueError, RecursionError):
        raise ChannelError("invalid_event") from None
    if not isinstance(payload, dict):
        raise ChannelError("invalid_event")
    if payload.get("instance") != instance or payload.get("event") != "messages.upsert":
        return None
    data = payload.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("key"), dict):
        raise ChannelError("invalid_event")
    key = data["key"]
    if key.get("fromMe") is not False:
        return None
    recipient = phone_jid(key)
    if recipient is None:
        return None
    message = data.get("message")
    if not isinstance(message, dict):
        return None
    text = message.get("conversation")
    if text is None and isinstance(message.get("extendedTextMessage"), dict):
        text = message["extendedTextMessage"].get("text")
    if not isinstance(text, str) or len(text) > 80:
        return None
    tagged = REPLY.fullmatch(text.strip())
    if tagged is None:
        return None
    provider_id = key.get("id")
    timestamp = data.get("messageTimestamp")
    if not valid_message_id(provider_id) or type(timestamp) is not int:
        raise ChannelError("invalid_event")
    try:
        occurred = datetime.fromtimestamp(timestamp, tz=utc.utc)
    except (ValueError, OSError, OverflowError):
        raise ChannelError("invalid_event") from None
    decision, code = (s.upper() for s in tagged.groups())
    return recipient, code, decision, provider_id, occurred


@transaction.atomic
def queue_invite(session_id, *, actor, expected_revision, recipient, config):
    session, operator = interview._locked(session_id, actor, expected_revision, doctor_only=True)
    if session.state != "created":
        raise ChannelError("not_invitable")
    recipient = normalize_recipient(recipient)
    existing = PilotWhatsAppInvite.objects.filter(session=session).first()
    if existing:
        if (existing.recipient, existing.instance, existing.operator_id) != (
            recipient, config.instance, operator.pk,
        ):
            raise ChannelError("invite_conflict")
        return existing.pk
    return PilotWhatsAppInvite.objects.create(
        session=session, operator=operator, instance=config.instance, recipient=recipient,
        expected_revision=expected_revision, reply_code=token_hex(6).upper(),
    ).pk


@transaction.atomic
def receive_webhook(raw, config):
    parsed = _parse(raw, config.instance)
    if parsed is None:
        return "ignored"
    recipient, code, decision, provider_id, occurred = parsed
    invite = PilotWhatsAppInvite.objects.select_for_update().filter(
        instance=config.instance, recipient=recipient, reply_code=code,
        state__in=("sending", "accepted", "uncertain"),
    ).first()
    if (invite is None or invite.started_at is None
            or occurred < invite.started_at.replace(microsecond=0)):
        return "ignored"
    stable = {"provider_message_id": provider_id, "decision": decision, "occurred_at": occurred.isoformat()}
    event_version = fingerprint(stable)
    event = validate({
        "contract_version": "channel.v1", "operation": "message_received",
        "request_id": f"wa-{event_version}", "session_id": invite.session_id, "expected_revision": None,
        "data": {
            "origin": "whatsapp_evolution", "instance_id": invite.instance,
            "participant_ref": f"pilot-{invite.pk}", "provider_message_id": provider_id,
            "event_version": event_version, "occurred_at": occurred.isoformat(),
            "received_at": timezone.now().isoformat(), "direction": "inbound",
            "content": {"kind": "text", "text": f"{decision} {code}"},
        },
    })
    identity = event_identity(event)
    known, created = PilotWhatsAppIncoming.objects.get_or_create(
        identity=identity, defaults={"invite": invite, "event_version": event_version, "normalized": event},
    )
    if not created and known.event_version != event_version:
        return "conflict"
    return "recorded" if created else "duplicate"


@transaction.atomic
def _claim(invite_id, config):
    invite = PilotWhatsAppInvite.objects.select_for_update().select_related("operator").filter(
        pk=invite_id, instance=config.instance, state="pending", available_at__lte=timezone.now(),
    ).first()
    if invite is None:
        return None
    try:
        session, _ = interview._locked(
            invite.session_id, invite.operator, invite.expected_revision, doctor_only=True,
        )
        if session.state != "created":
            raise ChannelError("not_invitable")
    except (PermissionDenied, ValidationError, ChannelError):
        invite.state, invite.failure_code = "cancelled", "stale_or_unauthorized"
        invite.save(update_fields=["state", "failure_code"])
        return None
    invite.state, invite.started_at = "sending", timezone.now()
    invite.attempts += 1
    invite.save(update_fields=["state", "started_at", "attempts"])
    return invite


@transaction.atomic
def _finalize(invite_id, state, message_id=None, failure=""):
    invite = PilotWhatsAppInvite.objects.select_for_update().select_related("operator").get(pk=invite_id)
    if invite.state != "sending":
        return
    invite.state, invite.failure_code = state, failure
    invite.provider_message_id = message_id
    if state == "retry":
        if invite.attempts > len(BACKOFF):
            invite.state = "failed"
        else:
            invite.state = "pending"
            invite.available_at = timezone.now() + timedelta(seconds=BACKOFF[invite.attempts - 1])
    if state == "accepted":
        try:
            interview.operate(invite.session_id, actor=invite.operator,
                              expected_revision=invite.expected_revision, action="invite")
        except (PermissionDenied, ValidationError):
            # Delivery may already have happened; never resend.
            invite.state, invite.failure_code = "uncertain", "session_changed_after_send"
    invite.save(update_fields=["state", "failure_code", "provider_message_id", "available_at"])


def _dispatch(invite_id, client):
    invite = _claim(invite_id, client.config)
    if invite is None:
        return
    try:
        state = client.state()
    except TransportError as error:
        result = "failed" if error.status in (401, 403, 404) else "retry"
        _finalize(invite.pk, result, failure=error.code)
        return
    if state != "open":
        _finalize(invite.pk, "retry", failure="not_connected")
        return
    try:
        message_id = client.send_invite(invite.recipient, invite.reply_code)
    except TransportError as error:
        result = "failed" if error.status in (401, 403, 404) else "uncertain"
        _finalize(invite.pk, result, failure=error.code)
    else:
        _finalize(invite.pk, "accepted", message_id=message_id)


@transaction.atomic
def apply_reply(reply_id):
    # Lock order is invitation, reply, session across both transport directions.
    invite_id = PilotWhatsAppIncoming.objects.values_list("invite_id", flat=True).get(pk=reply_id)
    invite = PilotWhatsAppInvite.objects.select_for_update().select_related("operator").get(pk=invite_id)
    reply = PilotWhatsAppIncoming.objects.select_for_update().get(pk=reply_id)
    if reply.state != "pending" or invite.state != "accepted":
        return
    try:
        with transaction.atomic():
            session = InterviewSession.objects.select_for_update().get(pk=invite.session_id)
            text = reply.normalized["data"]["content"]["text"]
            interview.record_whatsapp_agreement(
                session.pk, actor=invite.operator, expected_revision=session.revision,
                source_text=text, accepted=text.startswith("ACEITO "), channel_event_id=reply.pk,
            )
    except (PermissionDenied, ValidationError):
        reply.state = "recorded"
    else:
        reply.state = "applied"
    reply.save(update_fields=["state"])


def drain(client=None):
    """Poll committed work; only identifiers are sent through the Celery broker."""
    if client is None:
        config = EvolutionConfig.load()
        if config is None:
            return
        client = EvolutionClient(config)
    instance = client.config.instance
    PilotWhatsAppInvite.objects.filter(
        instance=instance, state="sending", started_at__lt=timezone.now() - CLAIM_TIMEOUT,
    ).update(state="uncertain", failure_code="interrupted_send")
    due = PilotWhatsAppInvite.objects.filter(
        instance=instance, state="pending", available_at__lte=timezone.now(),
    ).order_by("pk").values_list("pk", flat=True)
    for invite_id in list(due[:10]):
        _dispatch(invite_id, client)
    pending = PilotWhatsAppIncoming.objects.filter(
        invite__instance=instance, invite__state="accepted", state="pending",
    ).order_by("pk").values_list("pk", flat=True)
    for reply_id in list(pending[:30]):
        apply_reply(reply_id)
