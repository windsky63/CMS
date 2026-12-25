import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from pipecloud.services.initialization import apply_plan, build_plan


class Command(BaseCommand):
    help = '从版本化 JSON 初始化业务空间、动态业务表和基础数据；不覆盖已有内容。'
    requires_migrations_checks = True

    def add_arguments(self, parser):
        parser.add_argument('--config', type=Path, default=settings.BASE_DIR / 'initial_data' / 'erp.json')
        parser.add_argument('--project', help='覆盖配置中的业务空间名称（名称必须唯一）')
        parser.add_argument('--check', action='store_true', help='只校验配置和已有结构、数据，不写入')

    def handle(self, *args, **options):
        try:
            config = json.loads(options['config'].read_text(encoding='utf-8-sig'))
            plan = build_plan(config, options['project'])
            if options['check']:
                self.stdout.write(self.style.SUCCESS('配置和已有内容检查通过（未写入）。'))
                return
            apply_plan(plan, self.stdout.write)
            from platform_core.preset_roles import ensure
            ensure()
            from platform_core.role_access import default_role
            default_role()
            from platform_core.applications import ensure_applications
            ensure_applications()
        except (OSError, ValueError, DatabaseError) as exc:
            raise CommandError(
                f'初始化失败：{exc}。请确认已执行 migrate；若执行中途失败，可能已有部分内容创建，'
                '修复原因后可重试。'
            ) from exc
        self.stdout.write(self.style.SUCCESS('初始化完成；未修改已有表和数据。'))
