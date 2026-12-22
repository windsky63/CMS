"""Read the persisted heartbeat for this worker container only."""
from datetime import timedelta
import os
import socket
import sys

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.production')
import django
django.setup()
from django.utils import timezone
from platform_core.models import WorkerHeartbeat

prefix = ('jobs:' if sys.argv[1] == 'jobs' else '') + socket.gethostname() + ':'
healthy = WorkerHeartbeat.objects.filter(worker_id__startswith=prefix,
    last_seen__gte=timezone.now() - timedelta(seconds=90)).exists()
raise SystemExit(0 if healthy else 1)
