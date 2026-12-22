import os
import socket
import time
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from platform_core.job_worker import run_one
from platform_core.models import WorkerHeartbeat


class Command(BaseCommand):
    help = '运行公共任务工作进程与定时调度；默认处理一项，--watch 持续运行'

    def add_arguments(self, parser):
        parser.add_argument('--watch',action='store_true')
        parser.add_argument('--interval',type=int,default=2)

    def handle(self, *args, **options):
        if not 1<=options['interval']<=60: raise CommandError('轮询间隔须为 1 至 60 秒')
        worker=f'jobs:{socket.gethostname()}:{os.getpid()}';count=0
        try:
            while True:
                WorkerHeartbeat.objects.update_or_create(worker_id=worker,defaults={'last_seen':timezone.now(),'processed':count})
                processed=run_one(worker);count+=int(processed)
                if not options['watch']: break
                if not processed: time.sleep(options['interval'])
        except KeyboardInterrupt: self.stdout.write('工作进程已停止')
        self.stdout.write(f'已处理 {count} 项任务')
