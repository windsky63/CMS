from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import ValidationError
from platform_core.files import cleanup


class Command(BaseCommand):
    help = '清理超过保留期的无引用文件回收站及上传崩溃产生的孤立内容'

    def add_arguments(self, parser):
        parser.add_argument('--days', type=int, default=30)
        parser.add_argument('--orphan-hours', type=int, default=24)

    def handle(self, *args, **options):
        try: count = cleanup(options['days'], options['orphan_hours'])
        except ValidationError as exc: raise CommandError('；'.join(exc.messages)) from exc
        self.stdout.write(f'已清理 {count} 个过期文件；已检查孤立内容。')
