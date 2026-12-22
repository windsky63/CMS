from django.core.management.base import BaseCommand
from platform_core.jobs import execute


class Command(BaseCommand):
    help = '任务工作进程内部入口，必须携带有效租约'

    def add_arguments(self, parser):
        parser.add_argument('job_id',type=int)
        parser.add_argument('token')

    def handle(self, *args, **options):
        execute(options['job_id'], options['token'])
