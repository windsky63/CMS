from django.core.management.base import BaseCommand
from platform_core.application_deletion import cleanup
from platform_core.models import ApplicationDeletion


class Command(BaseCommand):
    help = 'Retry physical storage cleanup for confirmed permanent application deletions.'

    def handle(self, **options):
        for deletion in ApplicationDeletion.objects.exclude(status='completed'):
            cleanup(deletion)
            self.stdout.write(f'{deletion.project_id_value}: {deletion.status}')
