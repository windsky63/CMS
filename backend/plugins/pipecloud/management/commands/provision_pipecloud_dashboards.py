from django.core.management.base import BaseCommand
from plugins.pipecloud.dashboard import provision
from plugins.pipecloud.models import Workspace


class Command(BaseCommand):
    help = 'Add the standard application dashboard to existing PipeCloud applications without overwriting configuration.'

    def handle(self, *args, **options):
        added = 0
        for workspace in Workspace.objects.select_related('project').order_by('pk'):
            added += bool(provision(workspace.project))
        self.stdout.write(self.style.SUCCESS(f'Created {added} PipeCloud application dashboards.'))
