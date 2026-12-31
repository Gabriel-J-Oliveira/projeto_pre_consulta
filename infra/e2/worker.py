"""Celery worker for the isolated pilot."""
import os

from celery import Celery

from preconsultas.document_extraction import DEADLINE_SECONDS

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "medprep.settings")
app = Celery("preconsulta_e2", broker=os.environ["CELERY_BROKER_URL"])
app.conf.update(
    accept_content=["json"],
    task_serializer="json",
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
    worker_prefetch_multiplier=1,
)
if os.environ.get("PILOT_DOCUMENT_ROOT"):
    app.conf.task_routes = {
        "pilot.documents.drain": {"queue": "pilot_documents"},
        "pilot.media.drain": {"queue": "pilot_documents"},
    }
    app.conf.beat_schedule["poll-pilot-documents"] = {
        "task": "pilot.documents.drain",
        "schedule": 5.0,
        "options": {"expires": 5},
    }
    app.conf.beat_schedule["poll-pilot-conversation-media"] = {
        "task": "pilot.media.drain",
        "schedule": 5.0,
        "options": {"expires": 5},
    }
    app.conf.beat_schedule["expire-pilot-media-provider-payloads"] = {
        "task": "pilot.media.provider-payloads.expire",
        "schedule": 300.0,
        "options": {"expires": 300},
    }
if os.environ.get("PILOT_WA_ENABLED") == "1":
    app.conf.beat_schedule["poll-pilot-whatsapp"] = {
        "task": "pilot.whatsapp.drain",
        "schedule": 3.0,
        "options": {"expires": 5},
    }
    app.conf.beat_schedule["expire-whatsapp-identity-quarantine"] = {
        "task": "pilot.whatsapp.quarantine.expire",
        "schedule": 300.0,
        "options": {"expires": 300},
    }


@app.task(name="pilot.whatsapp.drain")
def drain_whatsapp():
    from preconsultas.whatsapp import drain

    drain()


@app.task(name="pilot.whatsapp.dispatch_invite")
def dispatch_whatsapp_invite(invite_id):
    """Dispatch one already-committed invitation intent; database claim is idempotent."""
    from preconsultas.whatsapp import dispatch_invite

    dispatch_invite(invite_id)


@app.task(name="pilot.whatsapp.quarantine.expire")
def expire_whatsapp_identity_quarantine():
    from preconsultas.whatsapp import expire_quarantined_events

    expire_quarantined_events()


@app.task(name="pilot.documents.drain", time_limit=DEADLINE_SECONDS + 15)
def drain_documents():
    from preconsultas.pilot_documents import drain

    drain()


@app.task(name="pilot.media.drain", time_limit=DEADLINE_SECONDS + 15)
def drain_conversation_media():
    """Process one private inbound media artifact on the existing document queue."""
    from preconsultas import audio_transcription
    from preconsultas.conversation_media import drain_media
    from preconsultas.whatsapp_evolution import EvolutionClient, EvolutionConfig

    config = EvolutionConfig.load_for_media()
    media_client = EvolutionClient(config) if config is not None else None
    drain_media(media_client=media_client, transcriber=audio_transcription.configured_transcriber())


@app.task(name="pilot.media.provider-payloads.expire")
def expire_media_provider_payloads():
    from preconsultas.conversation_media import expire_provider_media_payloads

    expire_provider_media_payloads()
