from django.conf import settings
from django.db import models


class ExcelFormPlan(models.Model):
    project = models.ForeignKey('pipecloud.Project', on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    filename = models.CharField(max_length=240)
    sheet = models.CharField(max_length=120)
    headers = models.JSONField(default=list)
    fields = models.JSONField(default=list)
    rows = models.JSONField(default=list)
    options = models.JSONField(default=dict)
    table = models.ForeignKey('pipecloud.BusinessTable', on_delete=models.SET_NULL, null=True)
    job = models.ForeignKey('erp_platform.Job', on_delete=models.SET_NULL, null=True)
    attempts = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=24, default='proposed')
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True)


class RecordComment(models.Model):
    project = models.ForeignKey('pipecloud.Project', on_delete=models.CASCADE)
    row = models.ForeignKey('pipecloud.BusinessTableRow', on_delete=models.CASCADE)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    request_id = models.UUIDField(unique=True)


class DesignDraft(models.Model):
    table = models.ForeignKey('pipecloud.BusinessTable', on_delete=models.CASCADE)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    schema_revision = models.PositiveIntegerField()
    revision = models.PositiveIntegerField(default=1)
    definition = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['table','actor'],name='listing_design_draft_actor')]
