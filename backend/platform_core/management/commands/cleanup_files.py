from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import ValidationError
from platform_core.files import cleanup


class Command(BaseCommand):
    help = '清理超过保留期的无引用文件回收站及上传崩溃产生的孤立内容'

    def add_arguments(self, parser):
        parser.add_argument('--days', type=int, default=None)
        parser.add_argument('--orphan-hours', type=int, default=24)

    def handle(self, *args, **options):
        from platform_core.file_retention import policy, cleanup_lock
        try:
            with cleanup_lock(timeout=10) as acquired:
                if not acquired: raise ValidationError('已有文件清理正在执行，请稍后重试')
                count = cleanup(options['days'] if options['days'] is not None else policy().days, options['orphan_hours'])
                from platform_core.resumable_uploads import cleanup as cleanup_uploads
                cleanup_uploads()
        except ValidationError as exc: raise CommandError('；'.join(exc.messages)) from exc
        self.stdout.write(f'已清理 {count} 个过期文件；已检查孤立内容。')
