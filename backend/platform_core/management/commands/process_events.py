import time
import os
import socket
from django.utils import timezone
from django.core.management.base import BaseCommand, CommandError
from platform_core.events import process
from platform_core.models import Delivery, DeliveryAttempt, WorkerHeartbeat
from django.db import transaction
import getpass

class Command(BaseCommand):
    help = 'Deliver persistent events; --watch runs a worker, --retry-dead requeues failed deliveries.'
    def add_arguments(self, parser):
        parser.add_argument('--watch', action='store_true')
        parser.add_argument('--retry-dead', action='store_true')
        parser.add_argument('--interval', type=int, default=5)
    def handle(self, *args, **options):
        if not 1 <= options['interval'] <= 60: raise CommandError('interval must be 1..60')
        if options['retry_dead']:
            with transaction.atomic():
                rows=list(Delivery.objects.select_for_update().filter(status='dead'))
                DeliveryAttempt.objects.bulk_create([DeliveryAttempt(delivery=row,status='requeued',error=f'CLI operator: {getpass.getuser()}') for row in rows])
                Delivery.objects.filter(pk__in=[row.pk for row in rows]).update(status='pending',attempts=0,next_attempt_at=None)
        worker_id=f'{socket.gethostname()}:{os.getpid()}'
        processed=0
        try:
            while True:
                if options['watch']:WorkerHeartbeat.objects.update_or_create(worker_id=worker_id,defaults={'last_seen':timezone.now(),'processed':processed})
                count=process();processed+=count
                from platform_core.file_retention import maintain
                maintain()
                self.stdout.write(f'Delivered: {count}')
                if not options['watch']: break
                time.sleep(options['interval'])
        except KeyboardInterrupt: self.stdout.write('Worker stopped')
