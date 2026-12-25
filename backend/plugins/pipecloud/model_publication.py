"""Publish a completed shared-parser model into the current construction app."""
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import re

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from pipecloud.models import Project
from pipecloud.services.rbac import require_permission
from platform_core import files
from platform_core.applications import require_application
from platform_core.form_access import resolve
from plugins.pcf_idf.api import parsed_result, authorize_inputs
from .models import ParseStage
from .services import Repository

WRITE_ROLES = ('DataSourceFile', 'ParserJob', 'ParserArtifact', 'IdfModelVersion', 'IdfModelPart', 'IdfComponent', 'IdfWeldLookup')


def index_identity(value):
    text = str(value)
    return text if len(text) <= 255 else 'pcf-idf:' + hashlib.sha256(text.encode()).hexdigest()


@transaction.atomic
def publish(ctx, body):
    require_application(ctx.project, ctx.user, 'pipecloud')
    for code in ('pipecloud.run', 'project.edit', 'form.view', 'form.record.create', 'form.record.edit'):
        require_permission(ctx.user, ctx.project, code)
    if not isinstance(body, dict) or set(body) != {'job_id'} or type(body['job_id']) is not int or body['job_id'] <= 0:
        raise ValidationError('请指定已完成的解析任务')
    Project.objects.select_for_update().get(pk=ctx.project.pk)
    job, reference, data = parsed_result(ctx, body['job_id'])
    previous = ParseStage.objects.select_for_update().filter(job=job, project=ctx.project, status='committed').first()
    if previous:
        return previous.result
    authorize_inputs(ctx, job.payload)
    model = data.get('model')
    if not model or not model.get('components'):
        raise ValidationError('解析结果没有可发布的模型')
    bindings = {}
    for role in WRITE_ROLES:
        repo = Repository(ctx.project, ctx.user, role)
        resolve(ctx.project, repo.table.pk, write=True)
        bindings[role] = {'table_id': repo.table.pk, 'revision': repo.table.revision, 'fields': repo.binding['fields']}
    formats = {Path(files.get(ctx, entry['id']).name).suffix.lower()[1:] for entry in job.payload['files']}
    file_format = next(iter(formats)) if len(formats) == 1 else 'mix'
    item = ParseStage.objects.create(project=ctx.project, actor=ctx.user, job=job,
                                    file_id=reference['id'], format=file_format, bindings=bindings,
                                    expires_at=timezone.now() + timedelta(hours=24))
    prefix = f'parse:{item.pk}'

    def create(role, key, **values):
        repo = Repository(ctx.project, ctx.user, role)
        row = repo.save({'record_key': key, **values}, schema_revision=repo.table.revision, source='pipecloud.models.publish')
        return repo, row

    inputs = job.payload['files']
    input_hashes = [files.get(ctx, entry['id']).versions.get(number=entry['revision']).sha256 for entry in inputs]
    input_hash = hashlib.sha256(json.dumps(input_hashes).encode()).hexdigest()
    source_repo, source = create('DataSourceFile', prefix, source_type='design', source_key=prefix,
                                display_name='PCF/IDF 模型', relative_path=f'erp://files/{item.file_id}')
    files.link(ctx, item.file_id, source.pk, source_repo.binding['fields']['relative_path'])
    for entry in inputs:
        files.link(ctx, entry['id'], source.pk, source_repo.binding['fields']['relative_path'])
    create('ParserJob', prefix, job_id=str(job.pk), file_type=file_format, status='completed', total=len(inputs),
           completed=len(inputs), failed=0, percent=100, input_hash=input_hash, input_files=inputs,
           results={'file_id': item.file_id})
    version = files.get(ctx, item.file_id).versions.get(number=reference['revision'])
    create('ParserArtifact', prefix, job=prefix, source='parse', filename='model-result.json',
           content=f'erp://files/{item.file_id}', file_size=version.size, content_hash=version.sha256)
    components = model['components']
    create('IdfModelVersion', prefix, job=prefix, status='ready', part_count=1, component_count=len(components),
           weld_count=sum(component.get('type') == 'weld' for component in components))
    create('IdfModelPart', prefix, model=prefix, subtask_index=1,
           metadata={'file_id': item.file_id, 'source_key': prefix}, component_count=len(components))
    for index, component in enumerate(components):
        key = f'{prefix}:{index}'
        pipeline = str(component.get('pipelineName') or component.get('pipelineId') or '')
        normalized = re.sub(r'[^\w]', '', pipeline).upper()
        create('IdfComponent', key, model=prefix, part=prefix, subtask_index=1, component_id=index_identity(component['id']),
               component_type=component['type'], pipeline_id=index_identity(component.get('pipelineId', '')), pipeline_name=pipeline,
               pipeline_key=normalized, payload={'file_id': item.file_id, 'index': index})
        if component['type'] == 'weld':
            create('IdfWeldLookup', key, model=prefix, component=key, line_key=normalized,
                   weld_key=re.sub(r'[^\w]', '', str(component.get('weldNo') or component.get('weldRawNo') or '')).upper())
    item.status = 'committed'
    item.confirmed_at = timezone.now()
    item.result = {'ok': True, 'modelSaved': True, 'modelKey': prefix,
                   'componentCount': len(components), 'message': '模型已发布，初始化焊口数据未改动'}
    item.save(update_fields=['status', 'confirmed_at', 'result'])
    return item.result
