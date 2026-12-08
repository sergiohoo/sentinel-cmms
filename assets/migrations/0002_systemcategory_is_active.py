from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('assets', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='systemcategory',
            name='is_active',
            field=models.BooleanField(default=True),
        ),
        migrations.AlterModelOptions(
            name='systemcategory',
            options={'ordering': ['code'], 'verbose_name_plural': 'system categories'},
        ),
    ]
