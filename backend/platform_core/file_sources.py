"""Read-only folder browsing and bounded enumeration for file-consuming applications."""
from platform_core.role_access import permission_read
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import connection
from django.db.models import Q
from django.db.models.expressions import RawSQL
from pipecloud.services.rbac import require_permission
from .pagination import page_number
from . import files, file_folders
from .data_access import authorize
from .form_access import accessible
from .file_listing import metadata
from .models import FileFolder, StoredFile

SALT = 'erp.file-source-selection.v1'
PAGE_SIZE = 50


@permission_read()
def listing(ctx, params, *, extensions=('pcf', 'idf')):
    require_permission(ctx.user, ctx.project, 'project.view')
    tables = accessible(ctx.project, ctx.user).filter(project=ctx.project)
    table_id = file_folders.identifier(params.get('table_id'))
    if table_id:
        table = tables.get(pk=table_id)
        authorize(ctx.project, ctx.user, table, 'read')
    folder = file_folders.get_in_scope(ctx.project.pk, table_id, params.get('folder_id'))
    rows = StoredFile.objects.filter(project=ctx.project, table_id=table_id, deleted_at__isnull=True)
    formats = Q(pk__in=[])
    for extension in extensions: formats |= Q(name__iendswith='.'+extension.lstrip('.'))
    rows = rows.filter(formats)
    search = str(params.get('search', '')).strip()[:120]
    if search: rows = rows.filter(name__icontains=search)
    enumerate_files = 'cursor' in params
    recursive = params.get('recursive') == 'true'
    if recursive and enumerate_files:
        if folder:
            quoted = connection.ops.quote_name(FileFolder._meta.db_table)
            descendants = RawSQL(f'''WITH RECURSIVE source_folders AS (
                SELECT id FROM {quoted} WHERE id=%s AND project_id=%s AND table_id <=> %s
                UNION ALL
                SELECT child.id FROM {quoted} child INNER JOIN source_folders parent ON child.parent_id=parent.id
                WHERE child.project_id=%s AND child.table_id <=> %s
            ) SELECT id FROM source_folders''', [folder.pk, ctx.project.pk, table_id, ctx.project.pk, table_id])
            rows = rows.filter(folder_id__in=descendants)
    else:
        rows = rows.filter(folder=folder)
    rows = metadata(rows).select_related('table', 'folder')

    def payload(item):
        return {**files.payload(item), 'table_name': item.table.name if item.table_id else None,
                'folder_name': item.folder.name if item.folder_id else None}

    if enumerate_files:
        identity = {'actor': ctx.user.pk, 'project': ctx.project.pk, 'table': table_id,
                    'folder': folder.pk if folder else None, 'recursive': recursive, 'search': search}
        token = params.get('cursor')
        after = 0
        ceiling = rows.order_by('-pk').values_list('pk', flat=True).first() or 0
        if token != 'start':
            try: decoded = signing.loads(token, salt=SALT, max_age=3600)
            except (signing.BadSignature, TypeError) as exc: raise ValidationError('文件选择进度已失效，请重新选择') from exc
            if any(decoded.get(key) != value for key, value in identity.items()) or type(decoded.get('after')) is not int or type(decoded.get('ceiling')) is not int:
                raise ValidationError('文件选择进度不属于当前目录')
            after, ceiling = decoded['after'], decoded['ceiling']
        rows = rows.filter(pk__lte=ceiling)
        page = list(rows.filter(pk__gt=after).order_by('pk')[:PAGE_SIZE+1])
        more, page = len(page) > PAGE_SIZE, page[:PAGE_SIZE]
        cursor = signing.dumps({**identity, 'after': page[-1].pk, 'ceiling': ceiling}, salt=SALT, compress=True) if more else None
        return {'files': [payload(item) for item in page], 'total': rows.count(), 'next_cursor': cursor}

    directories = FileFolder.objects.filter(project=ctx.project, table_id=table_id, parent=folder).order_by('name', 'id')
    if search: directories = directories.filter(name__icontains=search)
    folder_total, file_total = directories.count(), rows.count()
    page = page_number(params.get('page', 1), PAGE_SIZE)
    start, end = (page-1)*PAGE_SIZE, page*PAGE_SIZE
    breadcrumbs=file_folders.breadcrumbs(folder)
    return {'folders': [file_folders.payload(item) for item in directories[start:end]],
            'files': [{**payload(item),'folder_path':[part['id'] for part in breadcrumbs]} for item in rows.order_by('name', 'id')[max(0,start-folder_total):max(0,end-folder_total)]],
            'total': folder_total+file_total, 'folder_total': folder_total, 'file_total': file_total, 'page': page, 'page_size': PAGE_SIZE,
            'breadcrumbs': breadcrumbs,
            'scopes': [{'id': None, 'name': '应用文件'}, *tables.order_by('name','id').values('id','name')]}
