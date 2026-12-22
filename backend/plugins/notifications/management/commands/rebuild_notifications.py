from django.core.management.base import BaseCommand
from pipecloud.models import WorkflowInstance
from plugins.notifications.handlers import changed

class Command(BaseCommand):
    help='Idempotently reconcile approval notifications after delivery failures.'
    def handle(self,*args,**options):
        for instance in WorkflowInstance.objects.only('id','revision').iterator(chunk_size=500):
            changed(instance.pk,instance.revision)
        self.stdout.write(self.style.SUCCESS('Notifications reconciled'))
