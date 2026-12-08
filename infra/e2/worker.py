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
    app.conf.task_routes = {"pilot.documents.drain": {"queue": "pilot_documents"}}
    app.conf.beat_schedule["poll-pilot-documents"] = {
        "task": "pilot.documents.drain",
        "schedule": 5.0,
        "options": {"expires": 5},
    }
if os.environ.get("PILOT_WA_ENABLED") == "1":
    app.conf.beat_schedule["poll-pilot-whatsapp"] = {
        "task": "pilot.whatsapp.drain",
        "schedule": 3.0,
        "options": {"expires": 5},
    }


@app.task(name="pilot.whatsapp.drain")
def drain_whatsapp():
    from preconsultas.whatsapp import drain

    drain()


@app.task(name="pilot.documents.drain", time_limit=DEADLINE_SECONDS + 15)
def drain_documents():
    from preconsultas.pilot_documents import drain

    drain()
