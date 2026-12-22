from django.conf import settings
from django.db import models
from uuid import uuid4


class Workspace(models.Model):
    project = models.OneToOneField('pipecloud.Project', on_delete=models.CASCADE)
    revision = models.PositiveIntegerField(default=0)
    initialization_imported_at = models.DateTimeField(null=True, blank=True)


class InitializationArtifact(models.Model):
    project = models.ForeignKey('pipecloud.Project', on_delete=models.PROTECT)
    file = models.OneToOneField('erp_platform.StoredFile', on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)


class ArrivalImport(models.Model):
    project = models.ForeignKey('pipecloud.Project', on_delete=models.PROTECT)
    file = models.ForeignKey('erp_platform.StoredFile', on_delete=models.PROTECT)
    source_key = models.CharField(max_length=64, unique=True)
    digest = models.CharField(max_length=64)
    active_digest = models.CharField(max_length=64, null=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)
    withdrawn_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, related_name='+')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['project', 'active_digest'], name='pipecloud_active_arrival_digest')]


class FormBinding(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name='bindings')
    role = models.CharField(max_length=80)
    table = models.ForeignKey('pipecloud.BusinessTable', on_delete=models.PROTECT)
    fields = models.JSONField(default=dict)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['workspace', 'role'], name='pipecloud_workspace_role'),
                       models.UniqueConstraint(fields=['workspace', 'table'], name='pipecloud_workspace_table')]


class BindingAudit(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    role = models.CharField(max_length=80)
    previous = models.JSONField(default=dict)
    current = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)


class ProvisionedForm(models.Model):
    """Creation provenance permits recovery without adopting a user's named table."""
    project = models.ForeignKey('pipecloud.Project', on_delete=models.PROTECT)
    role = models.CharField(max_length=80)
    table = models.OneToOneField('pipecloud.BusinessTable', on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['project', 'role'], name='pipecloud_provisioned_role')]


class MenuProvisioningAudit(models.Model):
    project = models.ForeignKey('pipecloud.Project', on_delete=models.PROTECT)
    previous = models.JSONField(default=list)
    current = models.JSONField(default=list)
    previous_revision = models.PositiveIntegerField(default=0)
    revision = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)


class PlanStage(models.Model):
    token = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    project = models.ForeignKey('pipecloud.Project', on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    job = models.OneToOneField('erp_platform.Job', on_delete=models.PROTECT)
    file = models.ForeignKey('erp_platform.StoredFile', on_delete=models.SET_NULL, null=True)
    operation = models.CharField(max_length=40)
    status = models.CharField(max_length=12, default='ready')
    snapshots = models.JSONField(default=dict)
    bindings = models.JSONField(default=dict)
    result = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    confirmed_at = models.DateTimeField(null=True)


class ParseStage(models.Model):
    token = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    project = models.ForeignKey('pipecloud.Project', on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    job = models.OneToOneField('erp_platform.Job', on_delete=models.PROTECT)
    file = models.ForeignKey('erp_platform.StoredFile', on_delete=models.SET_NULL, null=True)
    format = models.CharField(max_length=3)
    bindings = models.JSONField(default=dict)
    status = models.CharField(max_length=12, default='ready')
    result = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    confirmed_at = models.DateTimeField(null=True)
