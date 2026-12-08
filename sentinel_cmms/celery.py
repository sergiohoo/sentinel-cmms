import os

from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'sentinel_cmms.settings')

app = Celery('sentinel_cmms')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()
