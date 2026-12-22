from datetime import timedelta
import getpass
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from platform_core.models import Event
from pipecloud.models import OperationLog

class Command(BaseCommand):
    help='Preview completed event retention. --apply deletes only old events with no pending/dead deliveries and writes an operation audit.'
    def add_arguments(self, parser):
        parser.add_argument('--days',type=int,default=90)
        parser.add_argument('--apply',action='store_true')
    def handle(self,*args,**options):
        if options['days']<7:raise CommandError('Retention must be at least seven days')
        cutoff=timezone.now()-timedelta(days=options['days'])
        def query():return Event.objects.filter(created_at__lt=cutoff).exclude(deliveries__status__in=['pending','dead']).distinct()
        count=query().count()
        if not options['apply']:
            self.stdout.write(f'Preview only: {count} completed events eligible; no data changed');return
        removed=0
        while True:
            with transaction.atomic():
                ids=list(query().order_by('id').values_list('id',flat=True)[:500])
                if not ids:break
                Event.objects.filter(pk__in=ids).delete();removed+=len(ids)
                OperationLog.objects.create(user_name=getpass.getuser(),action='Prune completed plugin events',method='CLI',path='management/prune_events',detail={'days':options['days'],'events':len(ids)})
        self.stdout.write(f'Removed {removed} completed events; pending and dead deliveries retained')
