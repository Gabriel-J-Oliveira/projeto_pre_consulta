# Generated for the auditable, reversible external-AI demo session gate.
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("preconsultas", "0024_pilotwhatsappoperationalevent_outbound"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PilotConversationalAISessionGateEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("enabled", models.BooleanField()),
                ("reason", models.CharField(max_length=300)),
                ("fictitious_data_confirmed", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("operator", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="conversational_ai_gate_events", to=settings.AUTH_USER_MODEL,
                )),
                ("session", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="conversational_ai_gate_events", to="preconsultas.interviewsession",
                )),
            ],
            options={
                "indexes": [models.Index(fields=["session", "id"], name="ai_session_gate_latest")],
            },
        ),
    ]
