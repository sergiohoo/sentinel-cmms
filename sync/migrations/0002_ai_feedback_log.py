from django.db import migrations, models
import django.db.models.deletion
import uuid


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0002_alert'),
        ('sync', '0001_initial'),
        ('accounts', '0002_specialty_user_avatar_user_company_user_division_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='AIFeedbackLog',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('original_text', models.TextField()),
                ('assistant_response', models.TextField(blank=True, null=True)),
                ('correction', models.TextField()),
                ('source', models.CharField(default='OFFLINE', max_length=20)),
                ('locale', models.CharField(blank=True, default='es', max_length=10)),
                ('metadata', models.JSONField(blank=True, default=dict)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('company', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='ai_feedback_logs', to='core.company')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='ai_feedback_logs', to='accounts.user')),
            ],
            options={
                'db_table': 'sync_ai_feedback_log',
                'ordering': ['-created_at'],
            },
        ),
    ]
