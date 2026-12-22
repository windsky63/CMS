from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import ValidationError, ObjectDoesNotExist
from platform_core.lifecycle import preflight, apply
from platform_core.registry import configured_ids
import json

class Command(BaseCommand):
    help = 'Check the plugin deployment or apply an audited plan. Run activation during a maintenance window, then restart all workers.'
    def add_arguments(self, parser):
        parser.add_argument('--enabled', help='Comma-separated desired plugin IDs')
        parser.add_argument('--apply', type=int, dest='plan_id')
        parser.add_argument('--source-only', action='store_true', help='Development diagnostics only; release plans always require a built frontend')
    def handle(self, *args, **options):
        try:
            if options['plan_id'] and options['source_only']: raise CommandError('Activation always requires a built frontend')
            report = apply(options['plan_id']) if options['plan_id'] else preflight(
                options['enabled'].split(',') if options['enabled'] is not None and options['enabled'] else list(configured_ids()) if options['enabled'] is None else [], require_build=not options['source_only'])
        except (ValidationError, ObjectDoesNotExist) as exc: raise CommandError(str(exc)) from exc
        self.stdout.write(json.dumps(report, ensure_ascii=False, indent=2))
