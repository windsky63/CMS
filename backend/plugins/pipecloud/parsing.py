"""Design-file parsing uses public files/jobs and an explicit model publication credential."""
from datetime import timedelta
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from pipecloud.models import Project
from pipecloud.services.rbac import require_permission
from platform_core import files, jobs
from platform_core.form_access import resolve
from platform_core.job_views import payload as job_payload
from .models import ParseStage
from .services import Repository

WRITE_ROLES = ('DataSourceFile', 'ParserJob', 'ParserArtifact', 'IdfModelVersion', 'IdfModelPart', 'IdfComponent', 'IdfWeldLookup')


def permissions(ctx):
    from platform_core.applications import require_application
    require_application(ctx.project, ctx.user, 'pipecloud')
    for code in ('pipecloud.run', 'form.view', 'form.record.create', 'form.record.edit'):
        require_permission(ctx.user, ctx.project, code)
    for role in WRITE_ROLES:
        resolve(ctx.project, Repository(ctx.project, ctx.user, role).table.pk, write=True)


def authorize(ctx, payload):
    permissions(ctx)
    if not isinstance(payload, dict) or set(payload) != {'format', 'files'} or payload['format'] not in ('idf', 'pcf'):
        raise ValidationError('解析任务参数无效')
    if not isinstance(payload['files'], list) or not 1 <= len(payload['files']) <= 100:
        raise ValidationError('每次解析接受 1 至 100 个同格式设计文件')
    table_id = Repository(ctx.project, ctx.user, 'DataSourceFile').table.pk
    seen = set()
    for item in payload['files']:
        if not isinstance(item, dict) or set(item) != {'id', 'revision'} or type(item['id']) is not int or item['id'] in seen:
            raise ValidationError('解析输入文件标识无效或重复')
        seen.add(item['id'])
        stored = files.get(ctx, item['id'])
        if stored.project_id != ctx.project.pk or stored.table_id != table_id or stored.revision != item['revision'] or Path(stored.name).suffix.lower() != '.' + payload['format']:
            raise ValidationError('设计文件不属于当前应用、类型不符或版本已变化')


@transaction.atomic
def upload(ctx, uploaded):
    permissions(ctx)
    if not 1 <= len(uploaded) <= 100 or sum(item.size for item in uploaded) > 256 * 1024 * 1024:
        raise ValidationError('每次接受 1 至 100 个文件，总大小不超过 256 MiB')
    formats = {Path(item.name).suffix.lower() for item in uploaded}
    if len(formats) != 1 or not formats <= {'.idf', '.pcf'}:
        raise ValidationError('请上传同一种格式的 IDF 或 PCF 文件')
    table = Repository(ctx.project, ctx.user, 'DataSourceFile').table
    stored = [files.upload(ctx, item, table_id=table.pk) for item in uploaded]
    payload = {'format': formats.pop()[1:], 'files': [{'id': item['id'], 'revision': item['revision']} for item in stored]}
    return {'job': job_payload(jobs.enqueue(ctx, 'pipecloud.parse', payload))}


def execute(job, payload):
    authorize(job.context, payload)
    models, workbooks = [], {}
    input_digest = hashlib.sha256()
    with TemporaryDirectory(prefix='erp-pipecloud-parse-') as directory:
        for index, item in enumerate(payload['files']):
            job.checkpoint(5 + int(index / len(payload['files']) * 75), f'解析设计文件 {index + 1}/{len(payload["files"])}')
            stored = files.get(job.context, item['id'])
            path = Path(directory) / f'{index:04d}-{stored.name}'
            _, content = files.download(job.context, stored.pk, 1)
            try:
                with path.open('wb') as destination:
                    while chunk := content.read(1024 * 1024):
                        destination.write(chunk)
                        input_digest.update(chunk)
            finally:
                content.close()
            if payload['format'] == 'idf':
                from .parsers import idf_pipe_viewer_parser as parser
                model = parser.apply_model_unit_context(parser.parse_idf(path), '')
                if not model.get('components'):
                    raise ValidationError(f'{stored.name} 没有可解析的空间元件，请核对设计文件格式')
                models.append(model)
            else:
                from .parsers import rename_pcf_files_v5 as parser
                structure = parser.load_pcf_structure(path)
                if not structure:
                    raise ValidationError(f'{stored.name} 不是有效的 PCF 文件')
                upper = parser.parse_upper_materials(path, structure)
                lower = parser.parse_materials_section(path, structure)
                parser.enrich_upper_materials_from_lower(upper, lower)
                if not upper and not lower:
                    raise ValidationError(f'{stored.name} 未解析到材料记录')
                workbooks.setdefault('上端数据读取', []).extend(upper)
                workbooks.setdefault('下端数据读取', []).extend(lower)
        if models:
            from .parsers import idf_pipe_viewer_parser as parser
            parser.apply_global_pipe_material_rules(models)
            model = parser.merge_models(models, job.context.project.project_name)
            parser.assign_material_unique_codes(model)
            workbooks = {'材料表': parser.build_material_table_rows(model), '焊口表': parser.build_weld_table_rows(model)}
        else:
            model = None
        result = {'model': model, 'sheets': workbooks, 'inputs': payload['files'], 'hash': input_digest.hexdigest()}
        bindings = {role: {'table_id': repo.table.pk, 'revision': repo.table.revision, 'fields': repo.binding['fields']}
                    for role in WRITE_ROLES for repo in [Repository(job.context.project, job.context.user, role)]}
        with job.atomic():
            authorize(job.context, payload)
            output = ContentFile(json.dumps(result, ensure_ascii=False, allow_nan=False).encode(), name=f'pipecloud-design-{job.job_id}.json')
            stored = files.generate(job.context, output, bindings['DataSourceFile']['table_id'])
            stage = ParseStage.objects.create(project=job.context.project, actor=job.context.user, job_id=job.job_id,
                file_id=stored['id'], format=payload['format'], bindings=bindings, expires_at=timezone.now() + timedelta(hours=24))
            job.complete({'parseToken': str(stage.pk), 'format': payload['format'], 'sheets': list(workbooks),
                          'componentCount': len(model['components']) if model else 0})
    return {}


def stage(ctx, token, *, locked=False):
    if not token:
        raise ValidationError('缺少设计文件解析凭据')
    query = ParseStage.objects.select_for_update() if locked else ParseStage.objects
    item = query.get(pk=token, project=ctx.project)
    if item.actor_id != ctx.user.pk and not ctx.user.is_superuser:
        raise PermissionDenied('无权访问其他用户的待确认模型')
    if item.status != 'committed' and (item.status != 'ready' or item.expires_at <= timezone.now()):
        raise ValidationError('解析结果已失效，请重新解析')
    return item


def contents(ctx, item):
    if not item.file_id:
        raise ValidationError('解析暂存文件已清理，请重新解析')
    _, content = files.download(ctx, item.file_id, 1)
    try:
        return json.load(content)
    finally:
        content.close()


def preview(ctx, params):
    item = stage(ctx, params.get('parseToken'))
    data = contents(ctx, item)
    sheet = params.get('sheet') or next(iter(data['sheets']))
    if sheet not in data['sheets']:
        raise ValidationError('解析工作表不存在')
    records = data['sheets'][sheet]
    model = data['model']
    limit = min(500, max(1, int(params.get('limit', 300))))
    offset = max(0, int(params.get('offset', 0)))
    return {'parseToken': str(item.pk), 'format': item.format, 'confirmed': item.status == 'committed',
            'preview': {'sheet': sheet, 'sheets': list(data['sheets']), 'columns': list(dict.fromkeys(key for row in records for key in row)),
                        'rows': records[offset:offset + limit], 'total': len(records)},
            'model': {**{key: value for key, value in model.items() if key not in ('components', 'segments', 'nodes')},
                      'components': model['components'][offset:offset + limit], 'total': len(model['components']),
                      'offset': offset, 'limit': limit} if model else None}


@transaction.atomic
def confirm(ctx, body):
    permissions(ctx)
    Project.objects.select_for_update().get(pk=ctx.project.pk)
    if not isinstance(body, dict) or set(body) != {'parseToken'}:
        raise ValidationError('模型确认参数无效')
    item = stage(ctx, body['parseToken'], locked=True)
    if item.status == 'committed':
        return item.result
    for role, expected in item.bindings.items():
        active = Repository(ctx.project, ctx.user, role)
        if active.table.pk != expected['table_id'] or active.table.revision != expected['revision'] or active.binding['fields'] != expected['fields']:
            raise ValidationError('解析后表单结构或绑定已变化，请重新解析')
    data = contents(ctx, item)
    prefix = f'parse:{item.pk}'
    def create(role, key, **values):
        repo = Repository(ctx.project, ctx.user, role)
        row = repo.save({'record_key': key, **values}, schema_revision=repo.table.revision, source='pipecloud.parse')
        return repo, row
    source_repo, source = create('DataSourceFile', prefix, source_type='design', source_key=prefix,
                                display_name=f'{item.format.upper()} 解析结果', relative_path=f'erp://files/{item.file_id}')
    files.link(ctx, item.file_id, source.pk, source_repo.binding['fields']['relative_path'])
    for input_file in data['inputs']:
        files.link(ctx, input_file['id'], source.pk, source_repo.binding['fields']['relative_path'])
    create('ParserJob', prefix, job_id=str(item.job_id), file_type=item.format, status='completed', total=len(data['inputs']),
           completed=len(data['inputs']), failed=0, percent=100, input_hash=data['hash'], input_files=data['inputs'], results={'file_id': item.file_id})
    create('ParserArtifact', prefix, job=prefix, source='parse', filename=f'{item.format}-result.json',
           content=f'erp://files/{item.file_id}', file_size=item.file.versions.get(number=1).size, content_hash=data['hash'])
    count = 0
    if model := data.get('model'):
        components = model['components']
        create('IdfModelVersion', prefix, job=prefix, status='ready', part_count=1, component_count=len(components),
               weld_count=sum(component.get('type') == 'weld' for component in components))
        create('IdfModelPart', prefix, model=prefix, subtask_index=1,
               metadata={'file_id': item.file_id, 'source_key': prefix}, component_count=len(components))
        for index, component in enumerate(components):
            key = f'{prefix}:{index}'
            pipeline = str(component.get('pipelineName') or component.get('pipelineId') or '')
            import re
            normalized = re.sub(r'[^\w]', '', pipeline).upper()
            create('IdfComponent', key, model=prefix, part=prefix, subtask_index=1, component_id=component['id'],
                   component_type=component['type'], pipeline_id=component.get('pipelineId', ''), pipeline_name=pipeline,
                   pipeline_key=normalized, payload={'file_id': item.file_id, 'index': index})
            if component['type'] == 'weld':
                create('IdfWeldLookup', key, model=prefix, component=key, line_key=normalized,
                       weld_key=re.sub(r'[^\w]', '', str(component.get('weldNo') or component.get('weldRawNo') or '')).upper())
            count += 1
    item.status = 'committed'
    item.confirmed_at = timezone.now()
    item.result = {'ok': True, 'modelSaved': bool(data.get('model')), 'modelKey': prefix if data.get('model') else None,
                   'componentCount': count, 'message': '设计文件解析结果已确认；初始化焊口数据未改动'}
    item.save(update_fields=['status', 'confirmed_at', 'result'])
    return item.result
