"""Private versioned files, authorized by existing application/form permissions."""
from platform_core.role_access import permission_read
import hashlib
import mimetypes
import re
import uuid
from datetime import timedelta
from pathlib import PurePosixPath
from tempfile import SpooledTemporaryFile
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.core.files import File
from django.core.files.storage import FileSystemStorage
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from pipecloud.models import BusinessTableRow, Project
from pipecloud.services.rbac import require_permission
from .pagination import page_number
from .data_access import authorize
from .form_access import resolve
from .models import StoredFile, FileVersion, FileReference, FileAudit


def storage():
    return FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT)


def filename(value):
    # File names are display metadata only, never a path supplied to storage.
    name = str(value).replace('\\', '/').split('/')[-1].strip()
    if not name or len(name) > 240 or re.search(r'[\x00-\x1f\x7f]', name):
        raise ValidationError('文件名无效或过长')
    extension = PurePosixPath(name).suffix.lower()
    if extension not in settings.ERP_FILE_EXTENSIONS:
        raise ValidationError('不支持此文件类型')
    return name


def check(ctx, item, write=False):
    return _check(item, ctx.project.pk,
                  lambda table: authorize(ctx.project, ctx.user, table, 'update' if write else 'read'),
                  lambda: require_permission(ctx.user, ctx.project, 'project.edit' if write else 'project.view'),
                  lambda: item.references.select_related('row__table'))


def _check(item, project_id, table_check, project_check, references):
    if item.table_id:
        table_check(item.table)
        return
    if item.project_id == project_id:
        try:
            project_check()
            return
        except PermissionDenied:
            pass
    # A shared form grants access to its attachments, not the owner's other files.
    for link in references():
        try:
            table_check(link.row.table)
            return
        except (PermissionDenied, ObjectDoesNotExist):
            continue
    raise PermissionDenied('无权访问此应用文件')


def get(ctx, file_id, write=False, include_deleted=False):
    item = StoredFile.objects.select_related('table').get(pk=file_id)
    check(ctx, item, write)
    if item.deleted_at and not include_deleted:
        raise ValidationError('文件已在回收站中')
    return item


@permission_read()
def get_many(ctx, file_ids, write=False, include_deleted=False):
    """Authorize one file batch with fresh grants and preloaded version metadata."""
    ids = list(dict.fromkeys(file_ids))
    if not ids: return {}
    rows = StoredFile.objects.filter(pk__in=ids).select_related('table').prefetch_related('versions')
    items = {item.pk: item for item in rows}
    if len(items) != len(ids): raise StoredFile.DoesNotExist('文件不存在')
    checked = {}
    def once(key, operation):
        if key not in checked:
            try: operation(); checked[key] = None
            except (PermissionDenied, ObjectDoesNotExist) as exc: checked[key] = exc
        if checked[key] is not None: raise checked[key]
    def table_check(table):
        once(('table', table.pk), lambda: authorize(ctx.project, ctx.user, table, 'update' if write else 'read'))
    def project_check():
        once(('project', ctx.project.pk), lambda: require_permission(ctx.user, ctx.project, 'project.edit' if write else 'project.view'))
    references = None
    def links(item):
        nonlocal references
        if references is None:
            references = {}
            unbound = [entry.pk for entry in items.values() if not entry.table_id]
            for link in FileReference.objects.filter(file_id__in=unbound).select_related('row__table'):
                references.setdefault(link.file_id, []).append(link)
        return references.get(item.pk, [])
    for pk in ids:
        item = items[pk]
        _check(item, ctx.project.pk, table_check, project_check, lambda: links(item))
        if item.deleted_at and not include_deleted: raise ValidationError('文件已在回收站中')
    return items


@permission_read()
def capabilities(ctx, item):
    writable = True
    try: check(ctx, item, write=True)
    except (PermissionDenied, ObjectDoesNotExist): writable = False
    replace = writable and not item.deleted_at
    from .record_rules import assert_mutable
    for reference in item.references.select_related('row__table', 'row__platform_metadata'):
        try:
            authorize(ctx.project, ctx.user, reference.row.table, 'update')
            assert_mutable(reference.row.table, reference.row)
            if getattr(reference.row, 'platform_metadata', None) and reference.row.platform_metadata.deleted_at: replace = False
        except (PermissionDenied, ObjectDoesNotExist, ValidationError): replace = False
    from .models import BooleanFieldUpgrade
    from .role_access import allows
    return {'can_replace': bool(replace), 'can_restore': bool(writable and item.deleted_at),
        'can_delete': bool(writable and allows(ctx.user,ctx.project,'files.delete',item.table) and not item.deleted_at and not item.references.exists() and not BooleanFieldUpgrade.objects.filter(backup=item).exists())}


def payload(item, ctx=None, policy=None):
    current = None if hasattr(item,'_current_number') else item.versions.order_by('-number').first()
    return {'id': item.pk, 'name': item.name, 'revision': item.revision, 'table_id': item.table_id,
            'folder_id': item.folder_id, 'location_revision': item.location_revision,
            'size': (item._current_size or 0) if hasattr(item,'_current_size') else current.size if current else 0, 'version': (item._current_number or 0) if hasattr(item,'_current_number') else current.number if current else 0,
            'created_at': item.created_at, 'deleted_at': item.deleted_at,
            'references': (item._reference_count or 0) if hasattr(item,'_reference_count') else item.references.count(), **({'capabilities': policy(item) if policy else capabilities(ctx, item)} if ctx else {})}


def audit(ctx, item, action, **detail):
    FileAudit.objects.create(file_id_value=item.pk, project_id_value=item.project_id,
                             actor=ctx.user, action=action, detail=detail)
    from .events import publish
    publish('file.' + action, file_id=item.pk, project_id=item.project_id, actor_id=ctx.user.pk, **detail)


def listing(ctx, page=1, table_id=None, deleted=False, *, folder_id=None, search='', extension='', order='recent'):
    if table_id:
        table = resolve(ctx.project, table_id)
        authorize(ctx.project, ctx.user, table)
        items = StoredFile.objects.filter(Q(table=table) | Q(references__row__table=table)).distinct()
    else:
        require_permission(ctx.user, ctx.project, 'project.view')
        # Table files may be visible through stricter form permissions.
        items = StoredFile.objects.filter(project=ctx.project, table__isnull=True)
    items = items.filter(deleted_at__isnull=not deleted)
    folders, ancestors, folder_total = None, [], 0
    if folder_id is not None and not deleted:
        from . import file_folders
        from .models import FileFolder
        owner, scoped_table = file_folders.scope(ctx, table_id)
        folder = file_folders.get_in_scope(owner, scoped_table, folder_id)
        folders = FileFolder.objects.filter(project_id=owner, table_id=scoped_table, parent=folder)
        ancestors = file_folders.breadcrumbs(folder)
        # Application attachments referenced by this form are visible at the form root.
        items = items.filter(Q(folder=folder) | (Q(table__isnull=True) if scoped_table and folder is None else Q(pk__in=[])))
        if search: folders = folders.filter(name__icontains=str(search)[:120])
        if extension: folders = folders.none()
        folders = folders.order_by('name', 'id')
        folder_total = folders.count()
    if search: items = items.filter(name__icontains=str(search)[:120])
    if extension:
        extension = str(extension).lower()
        if extension not in settings.ERP_FILE_EXTENSIONS: raise ValidationError('文件类型无效')
        items = items.filter(name__iendswith=extension)
    items = items.order_by(*({'name': ['name', 'id'], 'oldest': ['id'], 'recent': ['-id']}.get(order, ['-id'])))
    total = items.count() + folder_total; page = page_number(page)
    start, end = (page-1)*50, page*50
    from .file_listing import metadata,page_policy
    page_items=list(metadata(items).select_related('table')[max(0,start-folder_total):max(0,end-folder_total)])
    policy=page_policy(ctx,page_items)
    return {'files': [payload(item, ctx, policy) for item in page_items], 'total': total, 'page': page,
            'folders': [file_folders.payload(folder) for folder in folders[start:end]] if folders is not None else [], 'breadcrumbs': ancestors,
            'max_size': None, 'extensions': sorted(settings.ERP_FILE_EXTENSIONS)}


def readable_listing(ctx, *, extensions=(), search='', page=1):
    """Owned application files, including readable form attachments, without grants."""
    require_permission(ctx.user, ctx.project, 'project.view')
    from .form_access import accessible
    tables = accessible(ctx.project, ctx.user).filter(project=ctx.project)
    rows = StoredFile.objects.filter(project=ctx.project, deleted_at__isnull=True).filter(
        Q(table__isnull=True) | Q(table__in=tables),
    ).select_related('table').order_by('-id')
    if extensions:
        formats = Q(pk__in=[])
        for extension in extensions:
            formats |= Q(name__iendswith='.' + extension.lstrip('.'))
        rows = rows.filter(formats)
    if search:
        rows = rows.filter(name__icontains=str(search)[:120])
    page = page_number(page)
    from .file_listing import metadata
    return {'files': [{**payload(item), 'table_name': item.table.name if item.table_id else None}
                      for item in metadata(rows)[(page - 1) * 50:page * 50]], 'total': rows.count(), 'page': page}


def validate_upload(content, *, enforce_size_limit=True):
    if content is None:
        raise ValidationError('请选择文件')
    if enforce_size_limit and content.size > settings.ERP_MAX_FILE_SIZE:
        raise ValidationError('文件超过大小限制')
    return filename(content.name)


def inspect_upload(content, *, destination=None, enforce_size_limit=True):
    """Check actual bytes before parsing or storing an upload. Never trust a supplied digest."""
    name = validate_upload(content, enforce_size_limit=enforce_size_limit)
    size, digest = 0, hashlib.sha256()
    for chunk in content.chunks():
        size += len(chunk)
        if enforce_size_limit and size > settings.ERP_MAX_FILE_SIZE:
            raise ValidationError('文件超过大小限制')
        digest.update(chunk)
        if destination is not None:
            destination.write(chunk)
    if not size:
        raise ValidationError('不能上传空文件')
    if destination is None:
        content.seek(0)
    return name, size, digest.hexdigest()


def upload(ctx, content, file_id=None, revision=None, table_id=None, *, enforce_size_limit=True, folder_id=None, lock_nowait=False):
    return _upload(ctx, content, file_id, revision, table_id, enforce_size_limit=enforce_size_limit, folder_id=folder_id, lock_nowait=lock_nowait)


def generate(ctx, content, table_id):
    """Store a report produced from a readable form, including for read-only users."""
    if not table_id: raise ValidationError('生成报表需要表单范围')
    return _upload(ctx, content, table_id=table_id, generated=True)


def _upload(ctx, content, file_id=None, revision=None, table_id=None, generated=False, *, enforce_size_limit=True, folder_id=None, lock_nowait=False):
    key = None
    try:
        with SpooledTemporaryFile(max_size=1024*1024) as spool:
            name, size, digest = inspect_upload(content, destination=spool, enforce_size_limit=enforce_size_limit)
            spool.seek(0)
            # Copy bytes before taking the application lock. Recheck authorization,
            # revisions and directory existence inside the short metadata transaction.
            if file_id:
                destination = get(ctx, file_id, write=True)
                if destination.revision != revision: raise ValidationError('文件版本已变化，请刷新')
                owner = destination.project_id
            else:
                destination = resolve(ctx.project, table_id, write=not generated) if table_id else None
                with permission_read():
                    if destination:
                        if generated: authorize(ctx.project, ctx.user, destination, 'read')
                        else:
                            try: authorize(ctx.project, ctx.user, destination, 'create')
                            except PermissionDenied: authorize(ctx.project, ctx.user, destination, 'update')
                    else: require_permission(ctx.user, ctx.project, 'project.edit')
                owner = destination.project_id if destination else ctx.project.pk
            key = storage().save(f'files/{owner}/{uuid.uuid4().hex}', File(spool))
            with transaction.atomic():
                if file_id:
                    item = get(ctx, file_id, write=True)
                    Project.objects.select_for_update().get(pk=item.project_id)
                    item = get(ctx, file_id, write=True)
                    if item.revision != revision: raise ValidationError('文件版本已变化，请刷新')
                    from .record_rules import assert_mutable
                    # A new version affects every reference, including those outside the selected form.
                    with permission_read():
                        checked_tables = {item.table_id}
                        for reference in item.references.select_related('row__table', 'row__platform_metadata'):
                            if reference.row.table_id not in checked_tables:
                                try:
                                    authorize(ctx.project, ctx.user, reference.row.table, 'update')
                                except (PermissionDenied, ObjectDoesNotExist) as exc:
                                    raise PermissionDenied('替换文件需要有权修改所有引用该文件的表单') from exc
                                checked_tables.add(reference.row.table_id)
                            assert_mutable(reference.row.table, reference.row)
                            if getattr(reference.row, 'platform_metadata', None) and reference.row.platform_metadata.deleted_at:
                                raise ValidationError('回收站记录引用的附件不能替换')
                    number = item.versions.order_by('-number').values_list('number', flat=True).first() + 1
                    item.revision += 1; item.name = name; item.save(update_fields=['revision', 'name'])
                else:
                    table = resolve(ctx.project, table_id, write=not generated) if table_id else None
                    with permission_read():
                        if table:
                            if generated: authorize(ctx.project, ctx.user, table, 'read')
                            else:
                                try: authorize(ctx.project, ctx.user, table, 'create')
                                except PermissionDenied: authorize(ctx.project, ctx.user, table, 'update')
                        else: require_permission(ctx.user, ctx.project, 'project.edit')
                    owner = table.project_id if table else ctx.project.pk
                    Project.objects.select_for_update(nowait=lock_nowait).get(pk=owner)
                    if table: resolve(ctx.project, table.pk, write=not generated)
                    from .file_folders import get_in_scope
                    folder = get_in_scope(owner, table.pk if table else None, folder_id)
                    item = StoredFile.objects.create(project_id=owner, table=table, folder=folder, name=name, created_by=ctx.user)
                    number = 1
                FileVersion.objects.create(file=item, number=number, storage_key=key, size=size,
                    sha256=digest, content_type=mimetypes.guess_type(name)[0] or 'application/octet-stream',
                    name=name, created_by=ctx.user)
                audit(ctx, item, 'uploaded', version=number)
                return payload(item)
    except BaseException:
        if key: storage().delete(key)
        raise


@transaction.atomic
def change_deleted(ctx, file_id, revision, deleted=True):
    if deleted:
        from .role_access import require
        item = get(ctx, file_id, write=True, include_deleted=True)
        require(ctx.user, ctx.project, 'files.delete', item.table)
    item = get(ctx, file_id, write=True, include_deleted=True)
    Project.objects.select_for_update().get(pk=item.project_id)
    item = get(ctx, file_id, write=True, include_deleted=True)
    if revision != item.revision: raise ValidationError('文件版本已变化，请刷新')
    if deleted:
        from .models import BooleanFieldUpgrade
        if BooleanFieldUpgrade.objects.filter(backup=item).exists():
            raise ValidationError('字段升级的原值备份必须保留，不能删除')
    if deleted and item.references.exists(): raise ValidationError('文件仍被记录引用，不能删除')
    if bool(item.deleted_at) == deleted: raise ValidationError('文件状态已变化，请刷新')
    item.deleted_at = timezone.now() if deleted else None
    item.revision += 1; item.save(update_fields=['deleted_at', 'revision'])
    audit(ctx, item, 'deleted' if deleted else 'restored')
    return payload(item)


@transaction.atomic
def link(ctx, file_id, row_id, field, remove=False):
    row = BusinessTableRow.objects.select_related('table').get(pk=row_id)
    authorize(ctx.project, ctx.user, row.table, 'update')
    Project.objects.select_for_update().get(pk=row.table.project_id)
    row = BusinessTableRow.objects.select_related('table').get(pk=row_id)
    authorize(ctx.project, ctx.user, row.table, 'update')
    from .record_rules import assert_mutable
    assert_mutable(row.table, row)
    item = get(ctx, file_id, write=True)
    if item.project_id != row.table.project_id or item.table_id and item.table_id != row.table_id:
        raise ValidationError('附件必须属于记录所在的应用与表单')
    if not isinstance(field, str) or field not in {f['key'] for f in row.table.fields}:
        raise ValidationError('附件字段不存在')
    if next(f for f in row.table.fields if f['key']==field)['type']=='attachment':
        raise ValidationError('原生附件字段请随记录保存，不能单独修改引用')
    if remove:
        FileReference.objects.filter(file=item, row=row, field=field).delete()
    else:
        FileReference.objects.get_or_create(file=item, row=row, field=field)
    audit(ctx, item, 'unlinked' if remove else 'linked', row_id=row.pk, field=field)
    return payload(item)


def download(ctx, file_id, number=None):
    item = get(ctx, file_id)
    versions = item.versions.all()
    version = versions.get(number=number) if number else versions.order_by('-number').first()
    if not version: raise ObjectDoesNotExist('文件内容不存在')
    return version, storage().open(version.storage_key, 'rb')


def sync_record(project,table,row,previous):
    """Keep native attachment values and protected references in one transaction."""
    from .record_context import current
    from .context import Context
    actor=current().actor
    fields=[field['key'] for field in table.fields if field['type']=='attachment']
    if not fields:return
    desired={(field,pk) for field in fields for pk in (row.values.get(field) or [])}
    items={item.pk:item for item in StoredFile.objects.filter(pk__in={pk for _,pk in desired},deleted_at__isnull=True)}
    check_ids=set()
    for field in fields:
        for pk in row.values.get(field) or []:
            item=items.get(pk)
            if not item or item.project_id!=table.project_id or item.table_id and item.table_id!=table.pk:
                raise ValidationError('附件不存在或不属于当前应用与表单')
            if actor and item.created_by_id!=actor.pk and pk not in (previous.get(field) or []):check_ids.add(pk)
    if check_ids:get_many(Context(actor,project),check_ids)
    existing={(field,pk):identity for identity,field,pk in row.attachments.filter(field__in=fields).values_list('pk','field','file_id')}
    stale=[identity for key,identity in existing.items() if key not in desired]
    if stale:FileReference.objects.filter(pk__in=stale).delete()
    missing=desired-existing.keys()
    if missing:FileReference.objects.bulk_create([FileReference(row=row,field=field,file_id=pk) for field,pk in sorted(missing)])


def cleanup(days=30, orphan_hours=24):
    """Delete expired, unreferenced trash and crash leftovers; never live versions."""
    if type(days) is not int or not 1 <= days <= 3650 or orphan_hours < 1: raise ValidationError('清理保留天数须为 1 至 3650')
    count = 0
    ids = StoredFile.objects.filter(deleted_at__lt=timezone.now()-timedelta(days=days)).values_list('id', flat=True)
    for pk in list(ids):
        with transaction.atomic():
            item = StoredFile.objects.select_for_update().filter(pk=pk).first()
            if not item or item.references.exists() or not item.deleted_at or item.deleted_at >= timezone.now()-timedelta(days=days): continue
            from .models import BooleanFieldUpgrade
            if BooleanFieldUpgrade.objects.filter(backup=item).exists(): continue
            keys = list(item.versions.values_list('storage_key', flat=True))
            FileAudit.objects.create(file_id_value=item.pk, project_id_value=item.project_id,
                                     actor=None, action='purge', detail={'retention_days': days, 'name': item.name})
            item.delete()
            for key in keys: transaction.on_commit(lambda key=key: storage().delete(key))
            count += 1
    store = storage(); cutoff = timezone.now()-timedelta(hours=orphan_hours)
    def walk(prefix):
        try: directories, names = store.listdir(prefix)
        except FileNotFoundError: return
        for name in names:
            key = f'{prefix}/{name}'
            if store.get_modified_time(key) < cutoff and not FileVersion.objects.filter(storage_key=key).exists():
                store.delete(key)
        for directory in directories: walk(f'{prefix}/{directory}')
    walk('files')
    return count
