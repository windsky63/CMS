from django.conf import settings
from django.db import models
import uuid


class AccountRole(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='account_roles')
    role = models.ForeignKey('pipecloud.AccessRole', on_delete=models.PROTECT, related_name='account_members')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'role'], name='account_role_unique')]


class RoleApplicationAccess(models.Model):
    role = models.ForeignKey('pipecloud.AccessRole', on_delete=models.CASCADE, related_name='application_access')
    project = models.ForeignKey('pipecloud.Project', on_delete=models.CASCADE)
    all_forms = models.BooleanField(default=False)
    groups = models.JSONField(default=list)
    tables = models.JSONField(default=list)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['role', 'project'], name='role_application_access_unique')]


class RegistrationPolicy(models.Model):
    default_role = models.ForeignKey('pipecloud.AccessRole', on_delete=models.PROTECT)


class PresetRole(models.Model):
    key = models.CharField(max_length=40, primary_key=True)
    role = models.OneToOneField('pipecloud.AccessRole', on_delete=models.PROTECT)


class FormTemplate(models.Model):
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    definition = models.JSONField(default=dict)
    revision = models.PositiveIntegerField(default=1)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class FormCollectionLink(models.Model):
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    table = models.ForeignKey('pipecloud.BusinessTable', on_delete=models.CASCADE)
    name = models.CharField(max_length=120)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    enabled = models.BooleanField(default=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    revision = models.PositiveIntegerField(default=1)
    submission_count = models.PositiveIntegerField(default=0)
    window_started_at = models.DateTimeField(null=True)
    window_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)


class FormCollectionSubmission(models.Model):
    link = models.ForeignKey(FormCollectionLink, on_delete=models.CASCADE)
    request_key = models.UUIDField()
    row = models.ForeignKey('pipecloud.BusinessTableRow', null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['link', 'request_key'], name='collection_submission_unique')]


class RoleScopePolicy(models.Model):
    role = models.OneToOneField('pipecloud.AccessRole', on_delete=models.CASCADE, primary_key=True)
    all_applications = models.BooleanField(default=False)


class ApplicationDeletion(models.Model):
    project_id_value = models.PositiveBigIntegerField(unique=True)
    project_name = models.CharField(max_length=255)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    impact = models.JSONField(default=dict)
    default_plugins = models.JSONField(default=list)
    physical_tables = models.JSONField(default=list)
    storage_keys = models.JSONField(default=list)
    status = models.CharField(max_length=24, default='pending_cleanup')
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True)


class Event(models.Model):
    name = models.CharField(max_length=120)
    payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)


class Delivery(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='deliveries')
    subscriber = models.CharField(max_length=160)
    status = models.CharField(max_length=16, default='pending', db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['event', 'subscriber'], name='event_subscriber_unique')]


class PluginPlan(models.Model):
    enabled = models.JSONField(default=list)
    base_enabled = models.JSONField(default=list)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    fingerprint = models.CharField(max_length=64)
    status = models.CharField(max_length=16, default='proposed')
    created_at = models.DateTimeField(auto_now_add=True)
    applied_at = models.DateTimeField(null=True)


class PluginConfiguration(models.Model):
    project = models.ForeignKey('pipecloud.Project', on_delete=models.CASCADE)
    plugin_id = models.CharField(max_length=40)
    version = models.PositiveIntegerField(default=1)
    revision = models.PositiveIntegerField(default=1)
    values = models.JSONField(default=dict)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['project','plugin_id'], name='plugin_project_config_unique')]


class ConfigurationAudit(models.Model):
    configuration = models.ForeignKey(PluginConfiguration, on_delete=models.CASCADE)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    previous = models.JSONField(default=dict)
    current = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)


class DeliveryAttempt(models.Model):
    delivery = models.ForeignKey(Delivery, on_delete=models.CASCADE)
    status = models.CharField(max_length=16)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class WorkerHeartbeat(models.Model):
    worker_id = models.CharField(max_length=200, unique=True)
    last_seen = models.DateTimeField()
    processed = models.PositiveBigIntegerField(default=0)


class FormShare(models.Model):
    table = models.ForeignKey('pipecloud.BusinessTable', on_delete=models.CASCADE, related_name='shared_access')
    project = models.ForeignKey('pipecloud.Project', on_delete=models.CASCADE)
    mode = models.CharField(max_length=8, choices=[('read', '只读'), ('write', '可写'), ('none', '已撤销')])
    revision = models.PositiveIntegerField(default=1)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['table', 'project'], name='form_share_application')]


class PluginApplication(models.Model):
    plugin_id = models.CharField(max_length=40, primary_key=True)
    project = models.OneToOneField('pipecloud.Project', on_delete=models.PROTECT, related_name='plugin_application')
    initialized_version = models.PositiveIntegerField(default=0)


class ApplicationInstance(models.Model):
    """Additional project applications; the plugin's default application remains stable."""
    project = models.OneToOneField('pipecloud.Project', primary_key=True, on_delete=models.PROTECT, related_name='application_instance')
    plugin_id = models.CharField(max_length=40, db_index=True)
    initialized_version = models.PositiveIntegerField(default=0)


class ApplicationPlugin(models.Model):
    """Optional capabilities enabled within an existing application."""
    project = models.ForeignKey('pipecloud.Project', on_delete=models.PROTECT, related_name='enabled_plugins')
    plugin_id = models.CharField(max_length=40)
    initialized_version = models.PositiveIntegerField(default=0)
    revision = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['project', 'plugin_id'], name='application_plugin_unique')]


class BooleanFieldUpgrade(models.Model):
    table = models.ForeignKey('pipecloud.BusinessTable', on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    field_key = models.CharField(max_length=64)
    before = models.JSONField(default=dict)
    target_fields = models.JSONField(default=list)
    backup = models.ForeignKey('erp_platform.StoredFile', on_delete=models.PROTECT)
    fingerprint = models.CharField(max_length=64)
    status = models.CharField(max_length=16, default='proposed')
    processed = models.PositiveIntegerField(default=0)
    last_row_id = models.PositiveBigIntegerField(default=0)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True)


class RecordMetadata(models.Model):
    row = models.OneToOneField('pipecloud.BusinessTableRow', on_delete=models.CASCADE, related_name='platform_metadata')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    state = models.CharField(max_length=40, default='draft')
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    deleted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')


class RecordRevision(models.Model):
    table_id_value = models.PositiveBigIntegerField(db_index=True)
    row_id_value = models.PositiveBigIntegerField(db_index=True)
    project_id_value = models.PositiveBigIntegerField(db_index=True)
    access_project_id_value = models.PositiveBigIntegerField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    actor_name = models.CharField(max_length=150, blank=True)
    source = models.CharField(max_length=80)
    action = models.CharField(max_length=80)
    previous = models.JSONField(default=dict)
    current = models.JSONField(default=dict)
    schema_revision = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class FormBehavior(models.Model):
    table = models.OneToOneField('pipecloud.BusinessTable', on_delete=models.CASCADE)
    rules = models.JSONField(default=list)
    formulas = models.JSONField(default=dict)
    transitions = models.JSONField(default=dict)
    locked_states = models.JSONField(default=list)
    revision = models.PositiveIntegerField(default=1)


class FormConfigurationAudit(models.Model):
    project_id_value = models.PositiveBigIntegerField()
    table_id_value = models.PositiveBigIntegerField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    kind = models.CharField(max_length=24)
    previous = models.JSONField(default=dict)
    current = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)


class FileFolder(models.Model):
    project = models.ForeignKey('pipecloud.Project', on_delete=models.CASCADE)
    table = models.ForeignKey('pipecloud.BusinessTable', on_delete=models.CASCADE, null=True, blank=True)
    parent = models.ForeignKey('self', on_delete=models.RESTRICT, null=True, blank=True, related_name='children')
    name = models.CharField(max_length=120)
    revision = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=['project', 'table', 'parent', 'name'], name='file_folder_children')]


class StoredFile(models.Model):
    project = models.ForeignKey('pipecloud.Project', on_delete=models.CASCADE)
    table = models.ForeignKey('pipecloud.BusinessTable', on_delete=models.PROTECT, null=True, blank=True)
    folder = models.ForeignKey(FileFolder, on_delete=models.RESTRICT, null=True, blank=True, related_name='files')
    location_revision = models.PositiveIntegerField(default=1)
    name = models.CharField(max_length=240)
    revision = models.PositiveIntegerField(default=1)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        indexes = [models.Index(fields=['project', 'table', 'folder', 'deleted_at', 'id'], name='file_folder_page')]


class FileVersion(models.Model):
    file = models.ForeignKey(StoredFile, on_delete=models.CASCADE, related_name='versions')
    number = models.PositiveIntegerField()
    storage_key = models.CharField(max_length=240, unique=True)
    size = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64)
    content_type = models.CharField(max_length=120)
    name = models.CharField(max_length=240)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['file', 'number'], name='file_version_number')]


class FileUploadSession(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    project=models.ForeignKey('pipecloud.Project',on_delete=models.CASCADE)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    table=models.ForeignKey('pipecloud.BusinessTable',on_delete=models.CASCADE,null=True)
    folder=models.ForeignKey(FileFolder,on_delete=models.SET_NULL,null=True,blank=True)
    target=models.ForeignKey(StoredFile,on_delete=models.CASCADE,null=True)
    expected_revision=models.PositiveIntegerField(null=True)
    name=models.CharField(max_length=240)
    fingerprint=models.CharField(max_length=160)
    expected_size=models.PositiveBigIntegerField()
    received=models.PositiveBigIntegerField(default=0)
    status=models.CharField(max_length=16,default='uploading')
    result=models.JSONField(default=dict)
    expires_at=models.DateTimeField(db_index=True)
    created_at=models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes=[models.Index(fields=['actor','project','fingerprint'],name='file_upload_resume')]


class FileReference(models.Model):
    file = models.ForeignKey(StoredFile, on_delete=models.PROTECT, related_name='references')
    row = models.ForeignKey('pipecloud.BusinessTableRow', on_delete=models.CASCADE, related_name='attachments')
    field = models.CharField(max_length=64)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['file', 'row', 'field'], name='file_record_reference')]


class FileAudit(models.Model):
    file_id_value = models.PositiveBigIntegerField(db_index=True)
    project_id_value = models.PositiveBigIntegerField(db_index=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=24)
    detail = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)


class Job(models.Model):
    project = models.ForeignKey('pipecloud.Project', on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    kind = models.CharField(max_length=120)
    title = models.CharField(max_length=160)
    payload = models.JSONField(default=dict)
    result = models.JSONField(default=dict)
    status = models.CharField(max_length=16, default='queued', db_index=True)
    progress = models.PositiveSmallIntegerField(default=0)
    message = models.CharField(max_length=240, blank=True)
    error = models.TextField(blank=True)
    attempts = models.PositiveIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=3)
    timeout = models.PositiveIntegerField(default=600)
    cancel_requested = models.BooleanField(default=False)
    lease_token = models.CharField(max_length=32, blank=True)
    lease_until = models.DateTimeField(null=True)
    run_after = models.DateTimeField(db_index=True)
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    key = models.CharField(max_length=160, null=True)
    retry_of = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, related_name='+')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['project', 'actor', 'kind', 'key'], name='job_idempotency_key')]


class JobAttempt(models.Model):
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name='history')
    number = models.PositiveIntegerField()
    token = models.CharField(max_length=32, unique=True)
    status = models.CharField(max_length=24, default='running')
    error = models.TextField(blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True)


class JobSchedule(models.Model):
    project = models.ForeignKey('pipecloud.Project', on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    kind = models.CharField(max_length=120)
    title = models.CharField(max_length=160)
    payload = models.JSONField(default=dict)
    interval = models.PositiveIntegerField()
    next_run = models.DateTimeField(db_index=True)
    enabled = models.BooleanField(default=True)
    revision = models.PositiveIntegerField(default=1)
    last_job = models.ForeignKey(Job, on_delete=models.SET_NULL, null=True, related_name='+')
    error = models.TextField(blank=True)


class Department(models.Model):
    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=120)
    parent = models.ForeignKey('self', on_delete=models.PROTECT, null=True, blank=True, related_name='children')
    manager = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    revision = models.PositiveIntegerField(default=1)


class ApplicationPerson(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    department = models.ForeignKey(Department, on_delete=models.PROTECT, null=True, blank=True, related_name='people')
    revision = models.PositiveIntegerField(default=1)


class Dictionary(models.Model):
    code = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=120)
    items = models.JSONField(default=list)
    revision = models.PositiveIntegerField(default=1)


class FileRetentionPolicy(models.Model):
    days = models.PositiveIntegerField(default=30)
    revision = models.PositiveIntegerField(default=1)
    last_cleanup_at = models.DateTimeField(null=True, blank=True)


class DirectoryAudit(models.Model):
    project_id_value = models.PositiveBigIntegerField(null=True)
    object_id_value = models.PositiveBigIntegerField()
    kind = models.CharField(max_length=24)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    previous = models.JSONField(default=dict)
    current = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)


class SchemaUpgrade(models.Model):
    table = models.ForeignKey('pipecloud.BusinessTable', on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    before = models.JSONField(default=dict)
    target_fields = models.JSONField(default=list)
    defaults = models.JSONField(default=dict)
    copy_from = models.JSONField(default=dict)
    last_row_id = models.PositiveBigIntegerField(default=0)
    processed = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=24, default='proposed')
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True)


class PackFormBinding(models.Model):
    project = models.ForeignKey('pipecloud.Project', on_delete=models.PROTECT)
    plugin_id = models.CharField(max_length=40)
    role = models.CharField(max_length=64)
    table = models.ForeignKey('pipecloud.BusinessTable', on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['project','plugin_id','role'],name='pack_form_role_unique')]


class ToolPlan(models.Model):
    project = models.ForeignKey('pipecloud.Project',on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    tool = models.CharField(max_length=100)
    arguments = models.JSONField(default=dict)
    baseline = models.JSONField(default=dict)
    fingerprint = models.CharField(max_length=64)
    status = models.CharField(max_length=16,default='proposed')
    result = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    executed_at = models.DateTimeField(null=True)


class BulkImport(models.Model):
    project = models.ForeignKey('pipecloud.Project',on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    plan = models.JSONField(default=dict)
    versions = models.JSONField(default=list)
    status = models.CharField(max_length=20,default='preparing')
    total = models.PositiveIntegerField(default=0)
    completed = models.PositiveIntegerField(default=0)
    counts = models.JSONField(default=dict)
    job = models.ForeignKey(Job,on_delete=models.SET_NULL,null=True)
    prepared_at = models.DateTimeField(null=True)


class FormSerialCounter(models.Model):
    table = models.ForeignKey('pipecloud.BusinessTable', on_delete=models.CASCADE)
    period = models.CharField(max_length=8)
    last_value = models.PositiveBigIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['table', 'period'], name='form_serial_period_unique')]
