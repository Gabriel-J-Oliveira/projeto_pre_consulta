from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [
        ('preconsultas', '0036_pilot_media_provider_message_envelope'),
    ]

    operations = [
        migrations.CreateModel(
            name='PilotSemanticWork',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('source_version', models.CharField(max_length=64)),
                ('expected_revision', models.PositiveBigIntegerField()),
                ('state', models.CharField(choices=[('queued', 'Aguardando interpretação'), ('processing', 'Interpretando'), ('retrying', 'Aguardando provedor'), ('applied', 'Aplicado à entrevista'), ('no_fields', 'Sem novos campos relevantes'), ('obsolete', 'Revisão obsoleta'), ('blocked', 'Bloqueado por política'), ('needs_attention', 'Intervenção necessária')], default='queued', max_length=20)),
                ('attempt_count', models.PositiveSmallIntegerField(default=0)),
                ('available_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('lease_until', models.DateTimeField(blank=True, null=True)),
                ('failure_code', models.CharField(blank=True, default='', max_length=64)),
                ('provider_id', models.CharField(blank=True, default='', max_length=80)),
                ('model_id', models.CharField(blank=True, default='', max_length=120)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('completed_at', models.DateTimeField(blank=True, null=True)),
                ('incoming', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='semantic_work', to='preconsultas.pilotwhatsappincoming')),
                ('media', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='semantic_work_items', to='preconsultas.pilotconversationmedia')),
            ],
        ),
        migrations.CreateModel(
            name='PilotSemanticAttempt',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('number', models.PositiveSmallIntegerField()),
                ('source_version', models.CharField(max_length=64)),
                ('expected_revision', models.PositiveBigIntegerField()),
                ('provider_id', models.CharField(blank=True, default='', max_length=80)),
                ('model_id', models.CharField(blank=True, default='', max_length=120)),
                ('state', models.CharField(choices=[('processing', 'Em andamento'), ('proposed', 'Proposta validada'), ('applied', 'Aplicada'), ('retrying', 'Retentativa agendada'), ('no_fields', 'Sem campos relevantes'), ('rejected', 'Contrato rejeitado'), ('obsolete', 'Resultado obsoleto'), ('blocked', 'Bloqueada'), ('failed', 'Falha terminal')], default='processing', max_length=16)),
                ('failure_code', models.CharField(blank=True, default='', max_length=64)),
                ('result', models.JSONField(blank=True, null=True)),
                ('result_version', models.CharField(blank=True, default='', max_length=64)),
                ('latency_ms', models.PositiveIntegerField(blank=True, null=True)),
                ('retry_at', models.DateTimeField(blank=True, null=True)),
                ('started_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('completed_at', models.DateTimeField(blank=True, null=True)),
                ('work', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='attempts', to='preconsultas.pilotsemanticwork')),
            ],
        ),
        migrations.AddConstraint(
            model_name='pilotsemanticattempt',
            constraint=models.UniqueConstraint(fields=('work', 'number'), name='pilot_semantic_attempt_unique'),
        ),
        migrations.AddIndex(
            model_name='pilotsemanticwork',
            index=models.Index(fields=['state', 'available_at', 'id'], name='pilot_semantic_ready'),
        ),
        migrations.AddIndex(
            model_name='pilotsemanticwork',
            index=models.Index(fields=['state', 'lease_until'], name='pilot_semantic_lease'),
        ),
        migrations.AddIndex(
            model_name='pilotsemanticattempt',
            index=models.Index(fields=['state', 'started_at'], name='pilot_semantic_attempt_state'),
        ),
    ]
