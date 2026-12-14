import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("preconsultas", "0020_whatsapp_event_correlation"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="pilotwhatsappidentitybinding",
            name="provenance",
            field=models.CharField(choices=[
                ("provider_pair", "Provider supplied PN/LID pair"),
                ("operator_confirmed", "Legacy unverified operator assertion"),
                ("independent_voice_call", "Independent voice challenge"),
            ], max_length=24),
        ),
        migrations.CreateModel(
            name="PilotWhatsAppIdentityProof",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False,
                                            verbose_name="ID")),
                ("instance", models.CharField(max_length=64)),
                ("identity_digest", models.CharField(max_length=64)),
                ("challenge_digest", models.CharField(max_length=64)),
                ("state", models.CharField(choices=[("pending", "Pendente"),
                                                     ("awaiting_review", "Aguardando revisão"),
                                                     ("verified", "Verificado"),
                                                     ("reprocessed", "Reprocessado"),
                                                     ("expired", "Expirado")],
                                            default="pending", max_length=16)),
                ("method", models.CharField(default="voice_call", max_length=24)),
                ("call_reference", models.CharField(blank=True, max_length=120)),
                ("evidence_sha256", models.CharField(blank=True, max_length=64)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("expires_at", models.DateTimeField()),
                ("verified_at", models.DateTimeField(blank=True, null=True)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("reprocessed_at", models.DateTimeField(blank=True, null=True)),
                ("clinic", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                              related_name="whatsapp_identity_proofs",
                                              to="preconsultas.clinic")),
                ("event", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                             related_name="identity_proofs",
                                             to="preconsultas.pilotwhatsappquarantinedevent")),
                ("patient", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                               related_name="whatsapp_identity_proofs",
                                               to="preconsultas.patient")),
                ("requested_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                                    related_name="requested_whatsapp_identity_proofs",
                                                    to=settings.AUTH_USER_MODEL)),
                ("reviewed_by", models.ForeignKey(blank=True, null=True,
                                                   on_delete=django.db.models.deletion.PROTECT,
                                                   related_name="reviewed_whatsapp_identity_proofs",
                                                   to=settings.AUTH_USER_MODEL)),
                ("verified_by", models.ForeignKey(blank=True, null=True,
                                                   on_delete=django.db.models.deletion.PROTECT,
                                                   related_name="verified_whatsapp_identity_proofs",
                                                   to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "constraints": [models.UniqueConstraint(
                    condition=models.Q(state__in=("pending", "awaiting_review")), fields=("event",),
                    name="pilot_wa_one_pending_proof_per_event",
                )],
                "indexes": [models.Index(fields=["state", "expires_at"],
                                          name="pilot_wa_identity_proof_ttl")],
            },
        ),
    ]
