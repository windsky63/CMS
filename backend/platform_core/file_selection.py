"""Resolve directory selection rules only when previewing or submitting a run."""
from platform_core.role_access import permission_read
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection
from django.db.models import Q, Case, When, Value, CharField
from django.db.models.expressions import RawSQL
from .pagination import page_number
from . import file_folders, files
from .data_access import authorize
from .form_access import accessible
from .file_listing import metadata
from .models import FileFolder, StoredFile
from pipecloud.services.rbac import require_permission


def unit(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 120:
        raise ValidationError('所属单元无效')
    return value


@permission_read()
def prepare(ctx, explicit, selection):
    require_permission(ctx.user, ctx.project, 'project.view')
    if not isinstance(selection, dict) or set(selection)-{'folders','excluded_folders','excluded_files','units'}:
        raise ValidationError('文件选择条件无效')
    if not isinstance(explicit, list) or any(not isinstance(item,dict) or set(item)!={'id','revision','unit'} or type(item['id']) is not int or type(item['revision']) is not int for item in explicit):
        raise ValidationError('文件选择参数无效')
    chosen={item['id']:item for item in explicit}
    if len(chosen)!=len(explicit): raise ValidationError('文件不能重复选择')
    tables=accessible(ctx.project,ctx.user).filter(project=ctx.project)
    allowed_tables=set(tables.values_list('pk',flat=True))
    readable=StoredFile.objects.filter(project=ctx.project,deleted_at__isnull=True).filter(Q(table__isnull=True)|Q(table_id__in=allowed_tables))
    readable=readable.filter(Q(name__iendswith='.pcf')|Q(name__iendswith='.idf'))
    if readable.filter(pk__in=chosen).count()!=len(chosen): raise PermissionDenied('所选文件不存在或无权读取')
    checked_tables=set()
    def directory(reference):
        if not isinstance(reference,dict) or set(reference)-{'folder_id','table_id','revision','unit'}:
            raise ValidationError('目录选择参数无效')
        table_id=file_folders.identifier(reference.get('table_id'))
        if table_id:
            if table_id not in allowed_tables: raise PermissionDenied('无权读取所选表单文件')
            if table_id not in checked_tables:
                authorize(ctx.project,ctx.user,tables.get(pk=table_id),'read');checked_tables.add(table_id)
        folder=file_folders.get_in_scope(ctx.project.pk,table_id,reference.get('folder_id'))
        if folder and reference.get('revision')!=folder.revision: raise ValidationError('所选文件夹已变化，请重新选择')
        condition=Q(table_id=table_id)
        if folder:
            quoted=connection.ops.quote_name(FileFolder._meta.db_table)
            descendants=RawSQL(f'''WITH RECURSIVE chosen_folders AS (
                SELECT id FROM {quoted} WHERE id=%s AND project_id=%s AND table_id <=> %s
                UNION ALL SELECT child.id FROM {quoted} child INNER JOIN chosen_folders parent ON child.parent_id=parent.id
                WHERE child.project_id=%s AND child.table_id <=> %s
            ) SELECT id FROM chosen_folders''',[folder.pk,ctx.project.pk,table_id,ctx.project.pk,table_id])
            condition &= Q(folder_id__in=descendants)
        return condition,table_id,[part['id'] for part in file_folders.breadcrumbs(folder)]
    roots=selection.get('folders',[]);excluded_directories=selection.get('excluded_folders',[])
    excluded=selection.get('excluded_files',[]);overrides=selection.get('units',[])
    if not all(isinstance(value,list) for value in (roots,excluded_directories,excluded,overrides)):
        raise ValidationError('文件选择条件无效')
    if any(type(pk) is not int or pk<=0 for pk in excluded): raise ValidationError('排除文件标识无效')
    include=Q(pk__in=[])
    unit_cases=[]
    root_rules=[(directory(root),unit(root.get('unit','未指定单元'))) for root in roots]
    excluded_rules=[directory(reference) for reference in excluded_directories]
    for (condition,table_id,path),default_unit in sorted(root_rules,key=lambda rule:len(rule[0][2]),reverse=True):
        # A more specific selected subtree can re-include an excluded subtree.
        for omitted,omit_table,omit_path in excluded_rules:
            if table_id==omit_table and (not path or path[-1] in omit_path): condition &= ~omitted
        condition &= ~Q(pk__in=excluded)
        include |= condition
        unit_cases.append(When(condition,then=Value(default_unit)))
    rows=readable.filter(include|Q(pk__in=chosen)).annotate(_selection_unit=Case(*unit_cases,default=Value('未指定单元'),output_field=CharField()))
    overrides_by_id={}
    for entry in overrides:
        if not isinstance(entry,dict) or set(entry)!={'id','revision','unit'} or type(entry['id']) is not int or type(entry['revision']) is not int:
            raise ValidationError('单元覆盖参数无效')
        unit(entry['unit']);overrides_by_id[entry['id']]=entry
    if len(overrides_by_id)!=len(overrides): raise ValidationError('单元覆盖文件不能重复')
    for entry in chosen.values(): unit(entry['unit'])
    # Overrides for an unselected file cannot silently change another file's unit.
    if rows.filter(pk__in=overrides_by_id).count()!=len(overrides_by_id): raise ValidationError('单元覆盖文件已不在选择范围内')
    def entry(item):
        override=overrides_by_id.get(item.pk) or chosen.get(item.pk)
        if override and item.revision!=override['revision']: raise ValidationError('文件版本已变化，请重新选择')
        return {'id':item.pk,'revision':item.revision,'unit':override['unit'] if override else item._selection_unit}
    return rows,entry


def manifest(ctx,explicit,selection):
    rows,entry=prepare(ctx,explicit,selection)
    return [entry(item) for item in rows.order_by('pk').iterator(chunk_size=500)]


def preview(ctx,explicit,selection,*,search='',page=1):
    rows,entry=prepare(ctx,explicit,selection)
    if search: rows=rows.filter(name__icontains=str(search)[:120])
    page=page_number(page);total=rows.count()
    items=list(metadata(rows).select_related('table','folder').order_by('name','id')[(page-1)*50:page*50])
    parent_map={}
    folder_ids=list({item.folder_id for item in items if item.folder_id})
    if folder_ids:
        quoted=connection.ops.quote_name(FileFolder._meta.db_table)
        placeholders=','.join(['%s']*len(folder_ids))
        with connection.cursor() as cursor:
            cursor.execute(f'''WITH RECURSIVE selection_paths AS (
                SELECT id,parent_id FROM {quoted} WHERE project_id=%s AND id IN ({placeholders})
                UNION ALL SELECT parent.id,parent.parent_id FROM {quoted} parent INNER JOIN selection_paths child ON child.parent_id=parent.id WHERE parent.project_id=%s
            ) SELECT id,parent_id FROM selection_paths''',[ctx.project.pk,*folder_ids,ctx.project.pk])
            parent_map=dict(cursor.fetchall())
    def path(item):
        result=[];current=item.folder_id
        while current is not None:result.append(current);current=parent_map.get(current)
        return list(reversed(result))
    return {'files':[{**files.payload(item),**entry(item),'table_name':item.table.name if item.table_id else None,'folder_name':item.folder.name if item.folder_id else None,'folder_path':path(item)} for item in items],
            'total':total,'page':page,'page_size':50}
