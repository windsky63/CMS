"""Mapped file imports validated through real writes in rollback-only transactions."""
from platform_core.role_access import permission_read
import csv
import io
import json
import zipfile
from datetime import date, datetime
from pathlib import PurePosixPath
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import transaction
from pipecloud.models import Project, BusinessTableKey
from pipecloud.services.business_tables import key_value, normalize, TableError
from . import files
from .data import DataContext, write
from .form_access import resolve
from .write_preparation import prepared_import

SALT='platform.import.v1'


def open_workbook(stream, *, max_bytes=100 * 1024 * 1024, data_only=False):
    """Open a size-checked workbook for streaming. The caller closes it after reading."""
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException
    try:
        with zipfile.ZipFile(stream) as archive:
            if sum(item.file_size for item in archive.infolist()) > max_bytes:
                raise ValidationError('工作簿解压内容过大')
        stream.seek(0)
        return load_workbook(stream, read_only=True, data_only=data_only)
    except (zipfile.BadZipFile, InvalidFileException, KeyError, IndexError, OSError, ValueError) as exc:
        raise ValidationError('工作簿损坏或格式无效') from exc


def read(ctx,file_id,version,limit=500):
    try:return _read(ctx,file_id,version,limit)
    except (zipfile.BadZipFile,KeyError,IndexError,OSError) as exc:raise ValidationError('导入文件损坏或格式无效') from exc


def _read(ctx,file_id,version,limit):
    metadata,stream=files.download(ctx,file_id,version)
    with stream:
        suffix=PurePosixPath(metadata.name).suffix.lower()
        if suffix=='.csv':
            try:
                rows=[]
                for row in csv.reader(io.TextIOWrapper(stream,encoding='utf-8-sig',newline=''),strict=True):
                    if len(rows)>limit or len(row)>80:raise ValidationError(f'文件最多 {limit} 行数据、80 列')
                    rows.append(row)
            except (UnicodeError,csv.Error) as exc:raise ValidationError('CSV 需要 UTF-8 编码及有效格式') from exc
        elif suffix=='.xlsx':
            workbook = open_workbook(stream)
            try:
                sheet=workbook.worksheets[0]
                rows=[]
                for cells in sheet.iter_rows():
                    if len(rows)>limit:raise ValidationError(f'文件最多 {limit} 行数据')
                    if len(cells)>80:raise ValidationError('文件最多 80 列')
                    if any(cell.data_type=='f' for cell in cells):raise ValidationError('导入文件不能包含公式，请先转换为值')
                    rows.append([cell.value for cell in cells])
            finally:workbook.close()
        else:raise ValidationError('请选择 CSV 或 XLSX 文件')
    if not rows:raise ValidationError('文件为空')
    headers=[str(value or '').strip() for value in rows[0]]
    if not 1<=len(headers)<=80 or any(not key for key in headers) or len(set(headers))!=len(headers):raise ValidationError('列名不能为空或重复，最多 80 列')
    records=[]
    for number,row in enumerate(rows[1:],2):
        if not any(value is not None and value!='' for value in row):continue
        if len(row)>len(headers):raise ValidationError(f'第 {number} 行列数超过表头')
        records.append((number,dict(zip(headers,[*row,*([None]*(len(headers)-len(row)))]))))
        if len(records)>limit:raise ValidationError(f'文件最多 {limit} 行数据')
    if not records:raise ValidationError('文件没有数据行')
    return headers,records


@permission_read()
def authorize(ctx,payload):
    if set(payload)!={'token'} or not isinstance(payload['token'],str):raise ValidationError('需要有效导入预检计划')
    plan=decode(ctx,payload['token'])
    table=resolve(ctx.project,plan['table_id'],write=True)
    require_import(ctx,table,plan['mode'])
    if table.revision!=plan['schema_revision']:raise ValidationError('表结构已变化，请重新预检')
    files.get(ctx,plan['file_id'])
    return plan


def decode(ctx,token):
    try:plan=signing.loads(token,salt=SALT,max_age=1800)
    except signing.BadSignature as exc:raise ValidationError('导入预检计划已失效，请重新预检') from exc
    if plan['actor']!=ctx.user.pk or plan['project']!=ctx.project.pk:raise ValidationError('导入计划不属于当前用户与应用')
    return plan


@prepared_import
def apply(ctx,plan,expected=None,records=None):
    table=resolve(ctx.project,plan['table_id'],write=True)
    if table.revision!=plan['schema_revision']:raise ValidationError('表结构在预检后变化，请重新预检')
    rows=records if records is not None else read(ctx,plan['file_id'],plan['version'])[1]
    optimized = _apply_batch(ctx, plan, table, rows, expected)
    if optimized is not None:
        return optimized
    mapping=plan['mapping'];fields={field['key']:field for field in table.fields}
    key=plan['key'];seen=set();errors=[];versions=[];created=updated=skipped=0
    for index,(number,source) in enumerate(rows):
        try:
            with transaction.atomic():
                values={target:source[column] for column,target in mapping.items()}
                for field,value in list(values.items()):
                    kind=fields[field]['type']
                    if value in ('',None):values[field]=None
                    elif kind in {'json','attachment'} and isinstance(value,str):values[field]=json.loads(value)
                    elif kind=='boolean' and isinstance(value,str):
                        if value.lower() not in {'true','false','是','否','1','0'}:raise ValidationError('布尔值须为 true/false、是/否或 1/0')
                        values[field]=value.lower() in {'true','是','1'}
                    elif isinstance(value,(datetime,date)):values[field]=value.isoformat()
                row = None
                if key is not None:
                    unique=key_value(normalize(fields[key],values.get(key)))
                    if unique in seen:raise ValidationError('文件内唯一键重复')
                    seen.add(unique)
                    existing=BusinessTableKey.objects.select_related('row').filter(table=table,field=key,value=unique).first()
                    row=existing.row if existing else None
                if row and getattr(row,'platform_metadata',None) and row.platform_metadata.deleted_at:raise ValidationError('唯一键已被回收站记录占用')
                snapshot=[row.pk,row.revision] if row else None
                if expected is not None and expected[index]!=snapshot:raise ValidationError('记录在预检后发生变化，请重新预检')
                versions.append(snapshot)
                if row and plan['mode']=='skip':skipped+=1;continue
                if row and plan['mode']=='error':raise ValidationError('唯一键已存在')
                write(DataContext(ctx.user,ctx.project,'import'),table.pk,{'schemaRevision':table.revision,'revision':row.revision if row else None,'values':values},row.pk if row else None)
                if row:updated+=1
                else:created+=1
        except (ValidationError,TableError,ValueError,TypeError) as exc:
            errors.append({'row':number,'error':'；'.join(exc.messages) if isinstance(exc,ValidationError) else str(exc)})
            if len(errors)>=50:break
    return {'created':created,'updated':updated,'skipped':skipped,'errors':errors,'versions':versions}


def _apply_batch(ctx, plan, table, rows, expected):
    """Use the shared writer; preserve exact per-line errors via rollback fallback."""
    from .record_rules import supports_batch_creation
    from .data import batch
    if not rows or len(rows) > 500 or not supports_batch_creation():
        return None
    fields = {field['key']: field for field in table.fields}
    prepared, keys, seen = [], [], set()
    try:
        for number, source in rows:
            values = {target: source[column] for column, target in plan['mapping'].items()}
            for field, value in list(values.items()):
                kind = fields[field]['type']
                if value in ('', None): values[field] = None
                elif kind in {'json', 'attachment'} and isinstance(value, str): values[field] = json.loads(value)
                elif kind == 'boolean' and isinstance(value, str):
                    if value.lower() not in {'true', 'false', '是', '否', '1', '0'}: return None
                    values[field] = value.lower() in {'true', '是', '1'}
                elif isinstance(value, (datetime, date)): values[field] = value.isoformat()
            key = number if plan['key'] is None else key_value(normalize(fields[plan['key']], values.get(plan['key'])))
            if key in seen: return None
            seen.add(key); keys.append(key); prepared.append(values)
        matches = [] if plan['key'] is None else list(BusinessTableKey.objects.filter(table=table, field=plan['key'], value__in=keys)
                       .select_related('row__platform_metadata'))
        by_key = {item.value: item.row for item in matches}
        # Noncanonical case/accent equality must retain MySQL's matching semantics.
        if any(item.value not in seen for item in matches): return None
        work, versions = [], []
        created = updated = skipped = 0
        for index, (key, values) in enumerate(zip(keys, prepared)):
            row = by_key.get(key)
            if row and getattr(row, 'platform_metadata', None) and row.platform_metadata.deleted_at: return None
            snapshot = [row.pk, row.revision] if row else None
            if expected is not None and expected[index] != snapshot: return None
            versions.append(snapshot)
            if row and plan['mode'] == 'skip': skipped += 1; continue
            if row and plan['mode'] == 'error': return None
            work.append({'values': values, **({'id': row.pk, 'revision': row.revision} if row else {})})
            if row: updated += 1
            else: created += 1
        if work:
            with transaction.atomic():
                batch(DataContext(ctx.user, ctx.project, 'import'), table.pk,
                      {'schemaRevision': table.revision, 'records': work})
        return {'created': created, 'updated': updated, 'skipped': skipped, 'errors': [], 'versions': versions}
    except (ValidationError, TableError, ValueError, TypeError):
        # The failed batch savepoint is rolled back before the existing row-wise
        # path reports source line numbers and honours the 50-error limit.
        return None


@permission_read()
def require_import(ctx, table, mode):
    from .role_access import require
    require(ctx.user,ctx.project,'form.view',table)
    if mode is not None: require(ctx.user,ctx.project,'form.record.create',table)
    if mode=='update': require(ctx.user,ctx.project,'form.record.edit',table)


def inspect(ctx,body):
    table=resolve(ctx.project,body.get('table_id'),write=True)
    require_import(ctx,table,body.get('mode','error') if body.get('mapping') is not None else None)
    item=files.get(ctx,body.get('file_id'));version=item.versions.order_by('-number').first()
    headers,rows=read(ctx,item.pk,version.number,10000 if body.get('bulk') else 500)
    mapping=body.get('mapping')
    if mapping is None:return {'headers':headers,'sample':[[str(source[key]) if source.get(key) is not None else '' for key in headers] for _,source in rows[:5]],'total':len(rows)}
    fields={field['key']:field for field in table.fields}
    if not isinstance(mapping,dict) or not mapping or any(column not in headers or not isinstance(target,str) or target not in fields for column,target in mapping.items()) or len(set(mapping.values()))!=len(mapping):raise ValidationError('字段映射无效或重复')
    key=body.get('key');mode=body.get('mode','error')
    if any(fields[target].get('serial') for target in mapping.values()):
        raise ValidationError('流水号由系统生成，不能映射导入列')
    automatic = key is None and mode == 'error' and any(f.get('serial') and f['required'] for f in table.fields)
    if not automatic and (not isinstance(key, str) or key not in fields or not fields[key]['unique'] or not fields[key]['required'] or key not in mapping.values() or mode not in {'error','skip','update'}):raise ValidationError('请选择已映射的必填唯一键及重复处理方式')
    plan={'actor':ctx.user.pk,'project':ctx.project.pk,'table_id':table.pk,'schema_revision':table.revision,'file_id':item.pk,'version':version.number,'mapping':mapping,'key':key,'mode':mode}
    if body.get('bulk'):
        from .bulk_imports import create
        return create(ctx,plan)
    with transaction.atomic():
        Project.objects.select_for_update().get(pk=table.project_id)
        result=apply(ctx,plan,records=rows)
        transaction.set_rollback(True)
    if not result['errors']:plan['versions']=result['versions']
    report=None
    if result['errors']:
        output=io.StringIO();writer=csv.writer(output);writer.writerow(['原文件行号','错误'])
        for entry in result['errors']:
            message=entry['error'];message="'"+message if message.lstrip().startswith(('=','+','-','@')) else message
            writer.writerow([entry['row'],message])
        from django.core.files.base import ContentFile
        report=files.generate(ctx,ContentFile(output.getvalue().encode('utf-8-sig'),name='导入错误.csv'),table.pk)
    return {key:value for key,value in result.items() if key!='versions'}|{'error_file':report,'token':signing.dumps(plan,salt=SALT,compress=True) if not result['errors'] else None}


def execute(job,payload):
    job.checkpoint(5,'校验导入计划')
    plan=authorize(job.context,payload)
    records=read(job.context,plan['file_id'],plan['version'])[1]
    with job.atomic():
        ctx=job.context;plan=authorize(ctx,payload)
        table=resolve(ctx.project,plan['table_id'],write=True)
        Project.objects.select_for_update().get(pk=table.project_id)
        result=apply(ctx,plan,plan['versions'],records=records)
        if result['errors']:raise ValidationError([f'第 {entry["row"]} 行：{entry["error"]}' for entry in result['errors']])
        result.pop('versions');result.pop('errors')
        job.complete({'import':result,'table_id':table.pk})
    return {}
