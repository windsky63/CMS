from django.db import models
from django.conf import settings
from django.core.validators import RegexValidator


class BusinessTable(models.Model):
    project = models.ForeignKey('Project', on_delete=models.CASCADE, related_name='business_tables')
    name = models.CharField('表名', max_length=120)
    fields = models.JSONField('字段定义', default=list)
    recycle_bin_enabled = models.BooleanField(default=False)
    trash_revision = models.PositiveBigIntegerField(default=0)
    schema_busy = models.BooleanField(default=False)
    revision = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['project', 'name'], name='business_table_project_name')]

class BusinessTableRow(models.Model):
    from platform_core.record_manager import LiveRecordManager
    objects = LiveRecordManager()
    all_objects = models.Manager()
    table = models.ForeignKey(BusinessTable, on_delete=models.CASCADE, related_name='rows')
    values = models.JSONField('字段值', default=dict)
    revision = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        base_manager_name = 'all_objects'
        default_manager_name = 'objects'

class BusinessTableKey(models.Model):
    table = models.ForeignKey(BusinessTable, on_delete=models.CASCADE)
    row = models.ForeignKey(BusinessTableRow, on_delete=models.CASCADE, related_name='keys')
    field = models.CharField(max_length=64)
    value = models.CharField(max_length=255)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['table', 'field', 'value'], name='business_table_unique_key')]

class BusinessTableLink(models.Model):
    source = models.ForeignKey(BusinessTableRow, on_delete=models.CASCADE, related_name='links')
    field = models.CharField(max_length=64)
    target = models.ForeignKey(BusinessTableRow, on_delete=models.RESTRICT, related_name='incoming_links')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['source', 'field'], name='business_table_row_link')]

class AccessRole(models.Model):
    name = models.CharField(max_length=100, unique=True)
    permissions = models.JSONField(default=list)
    builtin = models.BooleanField(default=False)

class UserProjectRole(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='project_roles')
    project = models.ForeignKey('Project', on_delete=models.CASCADE, related_name='user_roles')
    role = models.ForeignKey(AccessRole, on_delete=models.PROTECT, related_name='assignments')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'project', 'role'], name='user_project_role_unique')]

class AssistantConversationHistory(models.Model):
    owner = models.CharField(max_length=64, unique=True)
    conversations = models.JSONField(default=list)
    revision = models.PositiveBigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

class Project(models.Model):
    sort_order = models.PositiveIntegerField('显示顺序', default=0, db_index=True)
    icon = models.CharField(max_length=32, default='document')
    icon_background = models.CharField(max_length=7, blank=True, default='', validators=[RegexValidator(r'^#[0-9A-Fa-f]{6}$', '请选择有效的 RGB 颜色')])
    project_name = models.CharField('项目名称', max_length=255)
    start_date = models.DateField('开始日期', null=True, blank=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        ordering = ['sort_order', 'id']
        verbose_name = '项目'
        verbose_name_plural = '项目'
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(project_name=''),
                name='pipecloud_project_name_required',
            ),
        ]

    def __str__(self):
        return self.project_name or f'项目 {self.pk}'

class ProjectDataDashboard(models.Model):
    project = models.OneToOneField(Project, on_delete=models.CASCADE, related_name='data_dashboard')
    config = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)
    version = models.PositiveIntegerField(default=0)

class ProjectDashboardMember(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='dashboard_members')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=[('viewer', '查看者'), ('editor', '编辑者')])

    class Meta:
        constraints = [models.UniqueConstraint(fields=['project', 'user'], name='dashboard_member_unique')]

class DashboardRevision(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='dashboard_revisions')
    version = models.PositiveIntegerField()
    config = models.JSONField(default=dict)
    actor = models.CharField(max_length=150)
    restored_from = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-version']
        constraints = [models.UniqueConstraint(fields=['project', 'version'], name='dashboard_revision_unique')]

class OperationLog(models.Model):
    user_name = models.CharField('用户', max_length=150, default='匿名用户')
    action = models.CharField('操作', max_length=255)
    method = models.CharField('请求方法', max_length=12)
    path = models.CharField('请求路径', max_length=500)
    project_id_value = models.PositiveBigIntegerField('项目 ID', null=True, blank=True)
    project_name = models.CharField('项目名称', max_length=255, blank=True)
    status_code = models.PositiveSmallIntegerField('响应状态码', default=200)
    succeeded = models.BooleanField('是否成功', default=True)
    detail = models.JSONField('操作详情', default=dict, blank=True)
    ip_address = models.GenericIPAddressField('IP 地址', null=True, blank=True)
    user_agent = models.TextField('用户代理', blank=True)
    created_at = models.DateTimeField('操作时间', auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at', '-id']
        verbose_name = '用户操作日志'
        verbose_name_plural = '用户操作日志'
from .workflow_models import WorkflowDefinition, WorkflowInstance, WorkflowTask, WorkflowEvent


class ApplicationMenu(models.Model):
    project = models.OneToOneField(Project, on_delete=models.CASCADE, related_name='application_menu')
    nodes = models.JSONField(default=list)
    revision = models.PositiveIntegerField(default=1)


class FormPresentation(models.Model):
    table = models.OneToOneField(BusinessTable, on_delete=models.CASCADE, related_name='presentation')
    columns = models.JSONField(default=list)
    views = models.JSONField(default=dict, blank=True)
    layout = models.JSONField(default=list)
    description = models.TextField(blank=True)
    title_field = models.CharField(max_length=64, blank=True)
    revision = models.PositiveIntegerField(default=1)
