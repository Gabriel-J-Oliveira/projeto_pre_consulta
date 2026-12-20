from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("preconsultas", "0032_quarantine_payload_expiry"),
    ]

    operations = [
        migrations.AddField(
            model_name="pilotwhatsappincoming",
            name="semantic_attempts",
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="pilotwhatsappincoming",
            name="semantic_retry_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
