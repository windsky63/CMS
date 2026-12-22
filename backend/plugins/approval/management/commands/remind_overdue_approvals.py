from django.core.management.base import BaseCommand
from plugins.approval.services.timeouts import process


class Command(BaseCommand):
    help='投递逾期审批提醒，保持原审批状态；可重复执行'
    def handle(self,*args,**options):self.stdout.write(f'已提醒 {process()} 项逾期审批')
