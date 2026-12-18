from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("preconsultas", "0028_consultation_reception_priority_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="pilotwhatsappinvite",
            name="reply_code",
            field=models.CharField(blank=True, max_length=12, null=True, unique=True),
        ),
    ]
