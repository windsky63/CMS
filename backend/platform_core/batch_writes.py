"""Bounded creation through CMS validation, storage, audit and transactional outbox."""
from .role_access import permission_read
from contextlib import nullcontext
from django.db import IntegrityError, connection, transaction
from pipecloud.models import BusinessTableRow, BusinessTableKey, BusinessTableLink
from pipecloud.services import business_tables as forms, business_table_storage as storage
from . import data_access, record_rules, record_lifecycle
from .form_access import resolve
from .record_context import current
from .write_preparation import prepared_table, prepared_tables, prepared_writes


def create_rows(project, table_id, payloads):
    if not isinstance(payloads, list) or not 1 <= len(payloads) <= 500 or any(
            not isinstance(payload, dict) for payload in payloads):
        raise forms.TableError('批量新增需要 1 至 500 条记录')
    try:
        with transaction.atomic():
            table = resolve(project, table_id, write=True)
            manager = nullcontext() if prepared_table(project, table_id) is table else prepared_writes(project, [table_id])
            with manager:
                table = resolve(project, table_id, write=True)
                if not record_rules.supports_batch_creation():
                    return [forms.save_row(project, table_id, payload) for payload in payloads]
                with permission_read():
                    values = [forms.prepare_row_values(project, table, payload)[0] for payload in payloads]
                unique = [field for field in table.fields if field['unique']]
                for field in unique:
                    keys = [forms.key_value(item[field['key']]) for item in values if item[field['key']] is not None]
                    if any(len(key) > 255 for key in keys):
                        raise forms.TableError('唯一键最多为 255 个字符')
                    # Let MySQL apply its own collation, including case/accent equality.
                    if BusinessTableKey.objects.filter(table=table, field=field['key'], value__in=keys).exists():
                        raise forms.TableError(f'{field["label"]}不能重复')
                references = _references(project, table, values)
                rows = [BusinessTableRow(table=table, values=item) for item in values]
                last_id = (BusinessTableRow.all_objects.filter(table=table).order_by('-pk')
                           .values_list('pk', flat=True).first() or 0) if not connection.features.can_return_rows_from_bulk_insert else None
                BusinessTableRow.all_objects.bulk_create(rows, batch_size=500)
                if any(row.pk is None for row in rows):
                    identity = next(field['key'] for field in unique if field['required'])
                    # The table owner's application lock serializes every writer.
                    # Read actual IDs after its previous maximum, without deriving
                    # auto-increment IDs or scanning JSON fields in all prior rows.
                    found = list(BusinessTableRow.all_objects.filter(table=table, pk__gt=last_id))
                    by_key = {forms.key_value(row.values[identity]): row for row in found}
                    if len(found) != len(values) or len(by_key) != len(values):
                        raise forms.TableError('批量记录的唯一标识重复或无法确认')
                    rows = [by_key[forms.key_value(item[identity])] for item in values]
                    for row in rows:
                        row.table = table
                BusinessTableKey.objects.bulk_create([
                    BusinessTableKey(table=table, row=row, field=field['key'], value=forms.key_value(row.values[field['key']]))
                    for row in rows for field in unique if row.values[field['key']] is not None
                ], batch_size=500)
                BusinessTableLink.objects.bulk_create([
                    BusinessTableLink(source=rows[index], field=field, target=target)
                    for index, field, target in references
                ], batch_size=500)
                storage.create_rows(table, rows)
                from .files import sync_record
                for row in rows:
                    sync_record(project, table, row, {})
                record_lifecycle.after_create_many(project, table, rows)
                return rows
    except IntegrityError as error:
        raise forms.TableError('批量新增存在重复键或数据关联冲突') from error


@permission_read()
def _references(project, table, values):
    links = []
    actor = current().actor
    for field in table.fields:
        reference = field.get('reference')
        pending = [(index, item[field['key']]) for index, item in enumerate(values) if reference and item[field['key']] is not None]
        if not pending:
            continue
        target = forms.target_descriptor(project, reference['table'])
        if 'table' not in target:
            for _, value in pending:
                forms.resolve_reference(project, reference, value)
            continue
        if reference['field'] not in {item['key'] for item in target['fields']}:
            from django.core.exceptions import PermissionDenied
            raise PermissionDenied('关联字段不可访问')
        query = data_access.scoped_rows(project, actor, target['table'])
        records = BusinessTableKey.objects.filter(table=target['table'], field=reference['field'],
            value__in=[forms.key_value(value) for _, value in pending], row__in=query).select_related('row').select_for_update()
        by_key = {record.value: record.row for record in records}
        for index, value in pending:
            # Recheck authorization; only the lookup data is reused, never grants.
            data_access.readable_fields(project, actor, target['table'])
            data_access.authorize(project, actor, target['table'])
            row = by_key.get(forms.key_value(value))
            if row is None:
                # Preserve database collation semantics for differently cased keys.
                _, row = forms.resolve_reference(project, reference, value)
            links.append((index, field['key'], row))
    return links


def update_rows(project, table_id, payloads):
    """Fast updates keep identity/reference keys stable; complex edits stay sequential."""
    from django.db.models import Exists, OuterRef
    from django.utils import timezone
    from pipecloud.models import WorkflowInstance
    from .write_preparation import prepared_writes
    if not isinstance(payloads, list) or not 1 <= len(payloads) <= 500 or any(
            not isinstance(item, dict) or type(item.get('id')) is not int for item in payloads):
        raise forms.TableError('批量更新需要 1 至 500 条有效记录')
    manager = nullcontext() if prepared_table(project, table_id) is not None else prepared_writes(project, [table_id])
    with manager:
        table = resolve(project, table_id, write=True)
        def sequential():
            result = []
            for item in payloads:
                row = BusinessTableRow.objects.filter(table=table, pk=item['id']).first()
                if row is None: raise forms.TableError('记录不存在')
                if not isinstance(item.get('values'), dict): raise forms.TableError('记录字段无效')
                result.append(forms.save_row(project, table_id,
                    {**item, 'values': {**row.values, **item['values']}}, row.pk))
            return result
        if not record_rules.supports_batch_creation() or len({item['id'] for item in payloads}) != len(payloads):
            return sequential()
        query = BusinessTableRow.objects.filter(table=table, pk__in=[item['id'] for item in payloads])
        query = query.select_related('platform_metadata').annotate(_platform_workflow_locked=Exists(
            WorkflowInstance.objects.filter(row_id=OuterRef('pk'), status__in=['running', 'approved'])))
        by_id = {row.pk: row for row in query}
        for row in by_id.values(): row.table = table
        if len(by_id) != len(payloads): raise forms.TableError('记录不存在或不属于当前表单')
        rows, values, previous = [], [], []
        with permission_read():
            for item in payloads:
                row = by_id[item['id']]
                if not isinstance(item.get('values'), dict): raise forms.TableError('记录字段无效')
                value, before = forms.prepare_row_values(project, table,
                    {**item, 'values': {**row.values, **item['values']}}, row)
                if any(row.values.get(field['key']) != value.get(field['key'])
                       for field in table.fields if field['unique'] or field.get('reference')):
                    break
                rows.append(row); values.append(value); previous.append(before)
        if len(rows) != len(payloads): return sequential()
        references = _references(project, table, values)
        now = timezone.now()
        for row, value in zip(rows, values):
            row.values = value; row.revision += 1; row.updated_at = now
        BusinessTableRow.all_objects.bulk_update(rows, ['values', 'revision', 'updated_at'], batch_size=200)
        BusinessTableLink.objects.filter(source__in=rows).delete()
        BusinessTableLink.objects.bulk_create([BusinessTableLink(source=rows[index], field=field, target=target)
            for index, field, target in references], batch_size=500)
        storage.update_rows(table, rows)
        from .files import sync_record
        for row, before in zip(rows, previous): sync_record(project, table, row, before['values'])
        record_lifecycle.after_update_many(project, table, rows, previous)
        return rows
