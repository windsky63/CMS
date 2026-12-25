"""Global trash retention, maintained by the existing MySQL event worker."""
from datetime import timedelta
from contextlib import contextmanager
import logging
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection, transaction
from django.utils import timezone
from .models import FileRetentionPolicy


def policy():
    return FileRetentionPolicy.objects.get_or_create(pk=1)[0]


def payload(item=None):
    item = item or policy()
    return {'days': item.days, 'revision': item.revision, 'last_cleanup_at': item.last_cleanup_at}


def configure(user, body):
    if not user.is_authenticated or not user.is_active or not user.is_superuser:
        raise PermissionDenied('回收站保留时间由系统管理员设置')
    days = body.get('days')
    if type(days) is not int or not 1 <= days <= 3650:
        raise ValidationError('保留时间须为 1 至 3650 天的整数')
    with cleanup_lock(timeout=10) as acquired:
        if not acquired: raise ValidationError('文件清理正在执行，请稍后重试')
        return _configure(body, days)


@transaction.atomic
def _configure(body, days):
    policy()
    item = FileRetentionPolicy.objects.select_for_update().get(pk=1)
    if body.get('revision') != item.revision:
        raise ValidationError('回收站设置已变化，请刷新后重试')
    item.days = days
    item.revision += 1
    item.last_cleanup_at = None
    item.save(update_fields=['days', 'revision', 'last_cleanup_at'])
    return payload(item)


@contextmanager
def cleanup_lock(timeout=0):
    from hashlib import sha256
    name = 'erp_file_cleanup_' + sha256(connection.settings_dict['NAME'].encode()).hexdigest()[:24]
    with connection.cursor() as cursor:
        cursor.execute('SELECT GET_LOCK(%s, %s)', [name, timeout])
        acquired = cursor.fetchone()[0] == 1
    try:
        yield acquired
    finally:
        if acquired:
            with connection.cursor() as cursor:
                cursor.execute('SELECT RELEASE_LOCK(%s)', [name])


def run_due():
    """At most hourly, serialized across workers and configuration changes."""
    item = policy()
    if item.last_cleanup_at and item.last_cleanup_at > timezone.now() - timedelta(hours=1): return False
    with cleanup_lock() as acquired:
        if not acquired: return False
        item = policy()
        if item.last_cleanup_at and item.last_cleanup_at > timezone.now() - timedelta(hours=1): return False
        from .files import cleanup
        cleanup(item.days)
        FileRetentionPolicy.objects.filter(pk=1, revision=item.revision).update(last_cleanup_at=timezone.now())
        return True


def maintain():
    try:
        run_due()
        from .resumable_uploads import cleanup
        cleanup()
    except Exception:
        logging.getLogger(__name__).exception('Automatic file trash cleanup failed; event processing will continue')
