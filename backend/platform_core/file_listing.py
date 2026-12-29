"""Batch metadata and capability checks for one authorized file page."""
from django.db.models import OuterRef,Subquery,Count,Q
from pipecloud.models import BusinessTable
from pipecloud.services.rbac import permissions_for,permissions_by_project
from .models import FileVersion,FileReference,BooleanFieldUpgrade,FormBehavior
from .role_access import grants,allowed_codes
from .form_access import accessible
from .record_context import current


def metadata(queryset):
    versions=FileVersion.objects.filter(file_id=OuterRef('pk')).order_by('-number')
    counts=FileReference.objects.filter(file_id=OuterRef('pk')).values('file_id').annotate(n=Count('pk')).values('n')
    return queryset.annotate(_current_size=Subquery(versions.values('size')[:1]),_current_number=Subquery(versions.values('number')[:1]),_reference_count=Subquery(counts[:1]))


def page_policy(ctx,items):
    ids=[item.pk for item in items]
    references=FileReference.objects.filter(file_id__in=ids)
    by_file={}
    for file_id,table_id in references.values_list('file_id','row__table_id').distinct():
        by_file.setdefault(file_id,set()).add(table_id)
    table_ids=set().union(*by_file.values()) if by_file else set()
    table_ids.update(item.table_id for item in items if item.table_id)
    tables={table.pk:table for table in BusinessTable.objects.filter(pk__in=table_ids)}
    backups=set(BooleanFieldUpgrade.objects.filter(backup_id__in=ids).values_list('backup_id',flat=True))
    snapshot=grants(ctx.user,ctx.project) if not ctx.user.is_superuser else []
    available=(permissions_for(ctx.user,ctx.project) if ctx.user.is_superuser else
               permissions_by_project(ctx.user,ctx.project,snapshot={ctx.project.pk:snapshot}).get(ctx.project.pk,set()))
    writable={};group_cache={};context=current()
    write_ids=set(accessible(ctx.project,write=True).filter(pk__in=table_ids).values_list('pk',flat=True))
    def table_write(table):
        if table.pk not in writable:
            writable[table.pk]=(table.pk in write_ids and 'form.record.edit' in allowed_codes(
                ctx.user,ctx.project,{'form.record.edit'},table,snapshot=snapshot,group_cache=group_cache))
        return writable[table.pk]
    denied={pk for pk,table in tables.items() if not table_write(table)}
    blocked=Q(row__table_id__in=denied)|Q(row__platform_metadata__deleted_at__isnull=False)
    blocked |= Q(row__workflows__status__in=['running','approved']) & ~Q(row_id__in=context.workflow_rows)
    if not context.action:
        for behavior in FormBehavior.objects.filter(table_id__in=table_ids):
            states=Q(row__platform_metadata__state__in=behavior.locked_states)
            if 'draft' in behavior.locked_states:states |= Q(row__platform_metadata__isnull=True)
            blocked |= Q(row__table_id=behavior.table_id)&states
    blocked_files=set(references.filter(blocked).values_list('file_id',flat=True).distinct())
    def capabilities(item):
        referenced_tables=by_file.get(item.pk,set())
        if item.table_id:can_write=table_write(item.table)
        else:can_write=(item.project_id==ctx.project.pk and 'project.edit' in available) or bool(referenced_tables-denied)
        replace=can_write and not item.deleted_at and item.pk not in blocked_files
        delete='files.delete' in allowed_codes(ctx.user,ctx.project,available,item.table,snapshot=snapshot,group_cache=group_cache)
        return {'can_replace':bool(replace),'can_restore':bool(can_write and item.deleted_at),'can_delete':bool(can_write and delete and not item.deleted_at and not referenced_tables and item.pk not in backups)}
    return capabilities
