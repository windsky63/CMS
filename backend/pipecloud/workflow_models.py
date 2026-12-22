from django.db import models
from django.conf import settings


class WorkflowDefinition(models.Model):
    table = models.OneToOneField('BusinessTable', on_delete=models.PROTECT, related_name='workflow')
    name = models.CharField(max_length=120)
    nodes = models.JSONField(default=list)
    enabled = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)


class WorkflowInstance(models.Model):
    definition = models.ForeignKey(WorkflowDefinition, on_delete=models.PROTECT)
    row = models.ForeignKey('BusinessTableRow', on_delete=models.PROTECT, related_name='workflows')
    starter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    title = models.CharField(max_length=200)
    snapshot = models.JSONField(default=dict)
    nodes = models.JSONField(default=list)
    definition_version = models.PositiveIntegerField()
    status = models.CharField(max_length=20, default='running', choices=[('running', '审批中'), ('approved', '已通过'), ('rejected', '已驳回'), ('withdrawn', '已撤回')])
    position = models.PositiveIntegerField(default=0)
    revision = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class WorkflowTask(models.Model):
    instance = models.ForeignKey(WorkflowInstance, on_delete=models.CASCADE, related_name='tasks')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    position = models.PositiveIntegerField()
    kind = models.CharField(max_length=12)
    status = models.CharField(max_length=16, default='pending')
    completed_at = models.DateTimeField(null=True)
    due_at = models.DateTimeField(null=True,blank=True,db_index=True)
    reminded_at = models.DateTimeField(null=True,blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['instance', 'position', 'user'], name='workflow_task_unique')]


class WorkflowEvent(models.Model):
    instance = models.ForeignKey(WorkflowInstance, on_delete=models.CASCADE, related_name='events')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=20)
    node_name = models.CharField(max_length=120, blank=True)
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
