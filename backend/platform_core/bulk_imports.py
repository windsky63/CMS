"""Asynchronous preflight and resumable 100-row commits, bounded to 10,000 rows."""
import csv,io
from datetime import timedelta
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.core.files.base import ContentFile
from pipecloud.models import Project
from pipecloud.services.business_tables import normalize,key_value
from . import imports,files,jobs
from .models import BulkImport
from .data import DataContext
from .form_access import resolve

CHUNK=100


def authorize(ctx,payload):
    if set(payload)!={'run_id'} or type(payload['run_id'])is not int:raise ValidationError('批量导入标识无效')
    run=BulkImport.objects.get(pk=payload['run_id'],project=ctx.project,actor=ctx.user)
    plan=run.plan;table=resolve(ctx.project,plan['table_id'],write=True)
    for code in ['form.view','form.record.create']+(['form.record.edit'] if plan['mode']=='update' else []):DataContext(ctx.user,ctx.project).require(code)
    if table.revision!=plan['schema_revision']:raise ValidationError('表结构已变化，请重新预检')
    files.get(ctx,plan['file_id'])
    return run


@transaction.atomic
def create(ctx,plan):
    run=BulkImport.objects.create(project=ctx.project,actor=ctx.user,plan=plan)
    job=jobs.enqueue(ctx,'platform.preflight_import',{'run_id':run.pk})
    run.job=job;run.save(update_fields=['job'])
    return {'bulk_run_id':run.pk,'job_id':job.pk,'async':True}


def report(ctx,run,errors):
    output=io.StringIO();writer=csv.writer(output);writer.writerow(['原文件行号','错误'])
    for error in errors:
        message=error['error'];writer.writerow([error['row'],"'"+message if message.lstrip().startswith(('=','+','-','@')) else message])
    return files.generate(ctx,ContentFile(output.getvalue().encode('utf-8-sig'),name='批量导入错误.csv'),run.plan['table_id'])


def preflight(job,payload):
    job.check();run=authorize(job.context,payload)
    if run.status!='preparing' or run.job_id!=job.job_id:raise ValidationError('预检任务已被替换或批次状态已变化')
    headers,rows=imports.read(job.context,run.plan['file_id'],run.plan['version'],10000)
    table=resolve(job.context.project,run.plan['table_id'],write=True)
    fields={field['key']:field for field in table.fields};unique={key:set() for key in run.plan['mapping'].values() if fields[key]['unique']}
    errors=[];versions=[];counts={'created':0,'updated':0,'skipped':0}
    # Catch unique collisions across chunks, not only within each rolled-back chunk.
    for number,source in rows:
        for column,key in run.plan['mapping'].items():
            if key not in unique:continue
            try:value=normalize(fields[key],source[column])
            except (ValueError,ValidationError):continue
            if value is None:continue
            text=key_value(value)
            if text in unique[key]:errors.append({'row':number,'error':f'{fields[key]["label"]}在文件中重复'})
            unique[key].add(text)
    for start in range(0,len(rows),CHUNK):
        job.checkpoint(min(95,int(start/len(rows)*95)),'预检分批校验')
        with transaction.atomic():
            Project.objects.select_for_update().get(pk=table.project_id)
            result=imports.apply(job.context,run.plan,records=rows[start:start+CHUNK])
            transaction.set_rollback(True)
        versions.extend(result['versions']);errors.extend(result['errors'])
        for key in counts:counts[key]+=result[key]
        if len(errors)>=1000:break
    with job.atomic():
        run=BulkImport.objects.select_for_update().get(pk=run.pk)
        if run.status!='preparing' or run.job_id!=job.job_id:raise ValidationError('预检执行权已变化')
        run.total=len(rows);run.versions=versions;run.counts=counts;run.status='invalid' if errors else 'ready';run.prepared_at=timezone.now();run.save()
        output={'bulk_run_id':run.pk,'preflight':{'total':len(rows),**counts},'valid':not errors}
        if errors:
            item=report(job.context,run,errors[:1000]);output.update(file_id=item['id'],file_version=item['version'])
        job.complete(output)
    return {}


@transaction.atomic
def retry_preflight(ctx,run_id):
    run=authorize(ctx,{'run_id':run_id});run=BulkImport.objects.select_for_update().get(pk=run.pk)
    if run.status!='preparing' or not run.job or run.job.status not in {'failed','cancelled'}:raise ValidationError('该预检不可重试，请重新上传')
    job=jobs.enqueue(ctx,'platform.preflight_import',{'run_id':run.pk})
    run.job=job;run.save(update_fields=['job']);return job


@transaction.atomic
def start(ctx,run_id):
    run=authorize(ctx,{'run_id':run_id})
    run=BulkImport.objects.select_for_update().get(pk=run.pk)
    if run.status=='completed':raise ValidationError('此批次已完成')
    if run.job and run.job.status in {'queued','running'}:raise ValidationError('当前批次任务尚未结束')
    if run.status not in {'ready','running'}:raise ValidationError('请先通过后台预检')
    if run.status=='ready' and run.prepared_at<timezone.now()-timedelta(minutes=30):raise ValidationError('预检已过期，请重新上传预检')
    job=jobs.enqueue(ctx,'platform.bulk_import',{'run_id':run.pk})
    run.job=job;run.status='running'
    if not run.completed:run.counts={'created':0,'updated':0,'skipped':0}
    run.save();return job


def execute(job,payload):
    job.check();run=authorize(job.context,payload)
    if run.status!='running' or run.job_id!=job.job_id:raise ValidationError('批次尚未确认或已有其他执行任务')
    rows=imports.read(job.context,run.plan['file_id'],run.plan['version'],10000)[1]
    if len(rows)!=run.total:raise ValidationError('源文件记录数变化')
    while run.completed<run.total:
        job.checkpoint(min(99,int(run.completed/run.total*100)),f'已提交 {run.completed}/{run.total} 行，分批提交模式')
        with job.atomic():
            run=BulkImport.objects.select_for_update().get(pk=run.pk)
            if run.job_id!=job.job_id:raise ValidationError('当前批次执行权已变化')
            offset=run.completed
            result=imports.apply(job.context,run.plan,run.versions[offset:offset+CHUNK],records=rows[offset:offset+CHUNK])
            if result['errors']:raise ValidationError([f'第 {item["row"]} 行：{item["error"]}；此前已提交 {offset} 行，修正冲突后续跑' for item in result['errors']])
            run.completed+=min(CHUNK,run.total-offset)
            for key in ('created','updated','skipped'):run.counts[key]+=result[key]
            run.save()
    with job.atomic():
        run.status='completed';run.save(update_fields=['status'])
        job.complete({'bulk_run_id':run.pk,'import':run.counts,'committed_rows':run.completed})
    return {}
