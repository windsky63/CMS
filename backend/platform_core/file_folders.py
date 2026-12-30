"""Scoped file organization; moving metadata leaves content revisions and references intact."""
from platform_core.role_access import permission_read
import re
from django.core.exceptions import ValidationError, PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from pipecloud.models import Project
from pipecloud.services.rbac import require_permission
from .pagination import page_number
from .data_access import authorize
from .form_access import resolve
from .models import FileFolder, StoredFile, FileUploadSession


def identifier(value):
    if value in (None, '', 'root'): return None
    if isinstance(value, bool): raise ValidationError('文件夹标识无效')
    try: result = int(value)
    except (ValueError, TypeError): raise ValidationError('文件夹标识无效')
    if result <= 0 or str(result) != str(value): raise ValidationError('文件夹标识无效')
    return result


@permission_read()
def scope(ctx, table_id=None, *, write=False):
    table_id = identifier(table_id)
    if table_id:
        table = resolve(ctx.project, table_id, write=write)
        authorize(ctx.project, ctx.user, table, 'update' if write else 'read')
        return table.project_id, table.pk
    require_permission(ctx.user, ctx.project, 'project.edit' if write else 'project.view')
    return ctx.project.pk, None


def get_in_scope(owner, table_id, folder_id):
    folder_id = identifier(folder_id)
    if folder_id is None: return None
    return FileFolder.objects.get(pk=folder_id, project_id=owner, table_id=table_id)


def payload(folder):
    return {'id': folder.pk, 'name': folder.name, 'parent_id': folder.parent_id, 'revision': folder.revision}


def breadcrumbs(folder):
    result = []
    while folder is not None:
        result.append(payload(folder))
        folder = folder.parent if folder.parent_id else None
    return list(reversed(result))


def name(value):
    if not isinstance(value, str): raise ValidationError('请输入文件夹名称')
    value = value.strip()
    if not value or len(value) > 120 or value in ('.', '..') or value.endswith('.') or re.search(r'[\\/:*?"<>|\x00-\x1f\x7f]', value):
        raise ValidationError('文件夹名称无效，请勿使用路径或特殊字符')
    return value


def listing(ctx, *, table_id=None, parent_id=None, page=1):
    owner, table_id = scope(ctx, table_id)
    parent = get_in_scope(owner, table_id, parent_id)
    rows = FileFolder.objects.filter(project_id=owner, table_id=table_id, parent=parent).order_by('name', 'id')
    page = page_number(page)
    return {'folders': [payload(folder) for folder in rows[(page-1)*50:page*50]],
            'total': rows.count(), 'page': page, 'breadcrumbs': breadcrumbs(parent)}


@transaction.atomic
def save(ctx, body, folder_id=None):
    owner, table_id = scope(ctx, body.get('table_id'), write=True)
    Project.objects.select_for_update().get(pk=owner)
    item = get_in_scope(owner, table_id, folder_id) if folder_id is not None else None
    if item and body.get('revision') != item.revision: raise ValidationError('文件夹已变化，请刷新')
    parent = get_in_scope(owner, table_id, body.get('parent_id', item.parent_id if item else None))
    own_name = name(body.get('name', item.name if item else ''))
    ancestor = parent
    while ancestor is not None:
        if item and ancestor.pk == item.pk: raise ValidationError('文件夹不能移动到自身或下级文件夹')
        ancestor = ancestor.parent if ancestor.parent_id else None
    siblings = FileFolder.objects.filter(project_id=owner, table_id=table_id, parent=parent, name__iexact=own_name)
    if item: siblings = siblings.exclude(pk=item.pk)
    if siblings.exists(): raise ValidationError('同一位置已存在同名文件夹')
    if item:
        item.name, item.parent = own_name, parent
        item.revision += 1
        item.save(update_fields=['name', 'parent', 'revision'])
    else:
        item = FileFolder.objects.create(project_id=owner, table_id=table_id, parent=parent, name=own_name)
    from .events import publish
    publish('file.folder_saved', project_id=owner, folder_id=item.pk, actor_id=ctx.user.pk)
    return payload(item)


@transaction.atomic
def remove(ctx, folder_id, body):
    owner, table_id = scope(ctx, body.get('table_id'), write=True)
    from .role_access import require
    require(ctx.user, ctx.project, 'files.delete', resolve(ctx.project, table_id) if table_id else None)
    Project.objects.select_for_update().get(pk=owner)
    item = get_in_scope(owner, table_id, folder_id)
    if body.get('revision') != item.revision: raise ValidationError('文件夹已变化，请刷新')
    if item.children.exists() or item.files.exists(): raise ValidationError('只能删除空文件夹，请先移出文件和子文件夹（含回收站文件）')
    if FileUploadSession.objects.filter(folder=item, status='uploading', expires_at__gt=timezone.now()).exists():
        raise ValidationError('该文件夹仍有未完成的上传')
    item.delete()
    return {'deleted': True}


@transaction.atomic
def move_files(ctx, body):
    owner, table_id = scope(ctx, body.get('table_id'), write=True)
    Project.objects.select_for_update().get(pk=owner)
    folder = get_in_scope(owner, table_id, body.get('folder_id'))
    entries, directory_entries = body.get('files', []), body.get('folders', [])
    if not isinstance(entries, list) or not isinstance(directory_entries, list) or not (entries or directory_entries):
        raise ValidationError('请选择要移动的文件或文件夹')
    if any(not isinstance(entry, dict) or type(entry.get('id')) is not int or type(entry.get('location_revision')) is not int for entry in entries):
        raise ValidationError('文件移动参数无效')
    expected = {entry['id']: entry['location_revision'] for entry in entries}
    if len(expected) != len(entries): raise ValidationError('文件不能重复选择')
    if any(not isinstance(entry, dict) or type(entry.get('id')) is not int or type(entry.get('revision')) is not int for entry in directory_entries):
        raise ValidationError('文件夹移动参数无效')
    directory_versions = {entry['id']: entry['revision'] for entry in directory_entries}
    if len(directory_versions) != len(directory_entries): raise ValidationError('文件夹不能重复选择')
    directories = list(FileFolder.objects.select_for_update().filter(pk__in=directory_versions, project_id=owner, table_id=table_id))
    if len(directories) != len(directory_entries): raise PermissionDenied('只能移动当前范围内的文件夹')
    if any(item.revision != directory_versions[item.pk] for item in directories): raise ValidationError('文件夹已变化，请刷新')
    items = list(StoredFile.objects.select_for_update().filter(pk__in=expected, project_id=owner, table_id=table_id, deleted_at__isnull=True))
    if len(items) != len(entries): raise PermissionDenied('只能移动当前范围内的有效文件')
    if any(item.location_revision != expected[item.pk] for item in items): raise ValidationError('文件位置已变化，请刷新')
    parent_cache = {item.pk: item.parent_id for item in directories}
    def inside_selection(parent_id):
        while parent_id is not None:
            if parent_id in directory_versions: return True
            if parent_id not in parent_cache:
                parent_cache[parent_id] = FileFolder.objects.get(pk=parent_id, project_id=owner, table_id=table_id).parent_id
            parent_id = parent_cache[parent_id]
        return False
    if folder and inside_selection(folder.pk): raise ValidationError('文件夹不能移动到自身或下级文件夹')
    # Selecting an ancestor already includes its descendants; keep that hierarchy intact.
    roots = [item for item in directories if not inside_selection(item.parent_id)]
    direct_files = [item for item in items if not inside_selection(item.folder_id)]
    names = set()
    conflicts = Q(pk__in=[])
    for item in roots:
        if item.name.casefold() in names:
            raise ValidationError('目标位置已存在同名文件夹，整批移动未执行')
        names.add(item.name.casefold())
        conflicts |= Q(name__iexact=item.name) & ~Q(pk=item.pk)
    if roots and FileFolder.objects.filter(project_id=owner, table_id=table_id, parent=folder).filter(conflicts).exists():
        raise ValidationError('目标位置已存在同名文件夹，整批移动未执行')
    target_id = folder.pk if folder else None
    moved_directories = [item for item in roots if item.parent_id != target_id]
    for item in moved_directories:
        previous = item.parent_id
        item.parent_id = target_id
        item.revision += 1
        from .events import publish
        publish('file.folder_saved', project_id=owner, folder_id=item.pk, actor_id=ctx.user.pk, previous_parent_id=previous, parent_id=target_id)
    if moved_directories: FileFolder.objects.bulk_update(moved_directories, ['parent', 'revision'])
    moved_files = [item for item in direct_files if item.folder_id != target_id]
    from .files import audit
    for item in moved_files:
        previous = item.folder_id
        item.folder = folder
        item.location_revision += 1
        audit(ctx, item, 'moved', previous_folder_id=previous, folder_id=folder.pk if folder else None)
    if moved_files: StoredFile.objects.bulk_update(moved_files, ['folder', 'location_revision'])
    return {'moved': len(moved_files)+len(moved_directories), 'moved_files': len(moved_files), 'moved_folders': len(moved_directories)}
