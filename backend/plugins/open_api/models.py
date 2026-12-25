import uuid

from django.conf import settings
from django.db import models


class APIKey(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    purpose = models.CharField(max_length=500, blank=True)
    digest = models.CharField(max_length=64, editable=False)
    kind = models.CharField(max_length=12, choices=[('permanent', '永久'), ('temporary', '临时')])
    expires_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=12, default='active', choices=[('active', '启用'), ('disabled', '停用'), ('revoked', '撤销')])
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    scopes = models.JSONField(default=list)
    rate_limit = models.PositiveIntegerField(default=60)
    window_start = models.DateTimeField(null=True, editable=False)
    window_count = models.PositiveIntegerField(default=0, editable=False)
    last_used_at = models.DateTimeField(null=True, editable=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, editable=False)
    revision = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=(
                models.Q(kind='permanent', expires_at__isnull=True) |
                models.Q(kind='temporary', expires_at__isnull=False)
            ), name='open_api_key_expiry_kind'),
            models.CheckConstraint(condition=models.Q(status__in=['active', 'disabled', 'revoked']), name='open_api_key_status'),
            models.CheckConstraint(condition=models.Q(rate_limit__gte=1, rate_limit__lte=60000), name='open_api_rate_limit'),
        ]


class APIKeyGrant(models.Model):
    key = models.ForeignKey(APIKey, on_delete=models.CASCADE, related_name='grants')
    project = models.ForeignKey('pipecloud.Project', on_delete=models.CASCADE)
    table = models.ForeignKey('pipecloud.BusinessTable', on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['key', 'project', 'table'], name='open_api_unique_grant')]


class APIAudit(models.Model):
    key = models.ForeignKey(APIKey, null=True, on_delete=models.SET_NULL, related_name='audit_entries')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+')
    event = models.CharField(max_length=40)
    request_id = models.UUIDField(default=uuid.uuid4, db_index=True)
    method = models.CharField(max_length=10, blank=True)
    path = models.CharField(max_length=512, blank=True)
    project_id_value = models.PositiveBigIntegerField(null=True)
    table_id_value = models.PositiveBigIntegerField(null=True)
    status_code = models.PositiveSmallIntegerField()
    reason = models.CharField(max_length=64, blank=True)
    ip_address = models.GenericIPAddressField(null=True)
    duration_ms = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-id']

