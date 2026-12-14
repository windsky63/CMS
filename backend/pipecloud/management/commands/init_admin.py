import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


class Command(BaseCommand):
    help = '使用 .env 中的 ERP_ADMIN_* 创建管理员并同步密码。'

    def add_arguments(self, parser):
        parser.add_argument('--check', action='store_true', help='仅校验配置和已有账号，不创建')

    @transaction.atomic
    def handle(self, *args, **options):
        username = os.environ.get('ERP_ADMIN_USERNAME', '').strip()
        password = os.environ.get('ERP_ADMIN_PASSWORD', '')
        email = os.environ.get('ERP_ADMIN_EMAIL', '').strip()
        if not username or not password:
            raise CommandError('请在 backend/.env 中填写 ERP_ADMIN_USERNAME 和 ERP_ADMIN_PASSWORD。')
        User = get_user_model()
        existing = User.objects.filter(username=username).first()
        if existing:
            if not (existing.is_active and existing.is_staff and existing.is_superuser):
                raise CommandError('配置的用户名已被非活动管理员账号占用，不会自动修改权限。')
            if not existing.check_password(password):
                if options['check']:
                    self.stdout.write('管理员密码与 .env 不一致，启动时将同步。')
                    return
                existing.set_password(password)
                existing.save(update_fields=['password'])
                self.stdout.write(self.style.SUCCESS('管理员密码已同步为 .env 配置。'))
                return
            self.stdout.write('管理员账号和密码与 .env 一致。')
            return
        user = User(username=username, email=email, is_staff=True, is_superuser=True)
        try:
            user.full_clean(exclude=['password'])
            validate_password(password, user)
        except ValidationError as exc:
            # Never include validation details that could echo credential values.
            raise CommandError('管理员配置无效，请检查用户名、邮箱及密码强度（至少 8 位，避免常见或纯数字密码）。') from None
        if options['check']:
            self.stdout.write('管理员配置检查通过，启动时将创建账号。')
            return
        User.objects.create_superuser(username=username, email=email, password=password)
        self.stdout.write(self.style.SUCCESS('已根据 .env 创建初始管理员。'))
