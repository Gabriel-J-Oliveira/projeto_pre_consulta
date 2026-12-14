import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("preconsultas", "0018_alter_pilotwhatsappoperationalevent_kind"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="pilotwhatsappdeliveryattempt",
            name="provider_identity_result",
            field=models.CharField(blank=True, max_length=32),
        ),
        migrations.CreateModel(
            name="PilotWhatsAppIdentityBinding",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("instance", models.CharField(max_length=64)),
                ("identity_kind", models.CharField(choices=[("pn", "Phone JID"), ("lid", "Linked ID")], max_length=8)),
                ("identity_digest", models.CharField(max_length=64)),
                ("provenance", models.CharField(choices=[("provider_pair", "Provider supplied PN/LID pair"), ("operator_confirmed", "Independently confirmed by operator")], max_length=24)),
                ("verified_at", models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ("clinic", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="whatsapp_identity_bindings", to="preconsultas.clinic")),
                ("patient", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="whatsapp_identity_bindings", to="preconsultas.patient")),
                ("verified_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="verified_whatsapp_identities", to=settings.AUTH_USER_MODEL)),
            ],
            options={"constraints": [models.UniqueConstraint(fields=("instance", "clinic", "identity_digest"), name="pilot_wa_identity_scoped_unique")],
                     "indexes": [models.Index(fields=["instance", "clinic", "identity_digest"], name="pilot_wa_identity_lookup")]},
        ),
        migrations.CreateModel(
            name="PilotWhatsAppQuarantinedEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_digest", models.CharField(max_length=64, unique=True)),
                ("instance", models.CharField(max_length=64)),
                ("provenance", models.CharField(default="whatsapp_evolution_messages_upsert", max_length=48)),
                ("encrypted_payload", models.TextField()),
                ("state", models.CharField(choices=[("pending", "Pendente"), ("reprocessed", "Reprocessado")], default="pending", max_length=16)),
                ("received_at", models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ("expires_at", models.DateTimeField()),
                ("processed_at", models.DateTimeField(blank=True, null=True)),
                ("processed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="reprocessed_whatsapp_events", to=settings.AUTH_USER_MODEL)),
                ("verified_binding", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="reprocessed_events", to="preconsultas.pilotwhatsappidentitybinding")),
            ],
            options={"indexes": [models.Index(fields=["state", "expires_at"], name="pilot_wa_quarantine_ttl")]},
        ),
    ]
