from django.core.management.base import BaseCommand, CommandError
from django.conf import settings
from platform_core.boundaries import violations

class Command(BaseCommand):
    def handle(self, *args, **options):
        errors = violations(settings.BASE_DIR.parent)
        if errors: raise CommandError('\n'.join(errors))
        self.stdout.write('Plugin import boundaries passed')
