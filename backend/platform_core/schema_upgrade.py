"""Explicit additive upgrades. DDL is recoverable; backfill is transactional."""
from platform_core.role_access import permission_read
from contextlib import contextmanager
from django.core.exceptions import PermissionDenied,ValidationError
from django.db import connection,transaction
from django.utils import timezone
from pipecloud.models import BusinessTable,Project
from pipecloud.services import business_tables as forms,business_table_storage as storage
from .data import DataContext,batch
from .models import SchemaUpgrade,FormConfigurationAudit
from .role_access import require


@permission_read()
def owned(ctx,table_id):
    ctx.require('form.design')
    table=BusinessTable.objects.get(pk=table_id,project=ctx.project)
    from .role_access import require
    require(ctx.actor, ctx.project, 'form.design', table)
    return table


def payload(plan):
    return {'id':plan.pk,'status':plan.status,'error':plan.error,'before':plan.before,'name':plan.before.get('target_name',plan.before['name']),'fields':plan.target_fields,'defaults':plan.defaults,'copy_from':plan.copy_from,'processed':plan.processed,'created_at':plan.created_at,'completed_at':plan.completed_at}


@transaction.atomic
def propose(ctx,table_id,body):
    table=owned(ctx,table_id)
    Project.objects.select_for_update().get(pk=ctx.project.pk)
    table.refresh_from_db()
    if table.schema_busy or body.get('revision')!=table.revision:raise ValidationError('表结构变化或正在升级，请刷新')
    additions=body.get('fields');defaults=body.get('defaults',{})
    definition=body.get('definition')
    if not isinstance(defaults,dict):raise ValidationError('请提供新增字段和默认值')
    existing={field['key'] for field in table.fields}
    target_name=table.name
    if definition is not None:
        if not isinstance(definition,dict):raise ValidationError('表单设计必须是对象')
        target_name,fields=forms.validate_definition(ctx.project,definition,table)
        if not existing <= {field['key'] for field in fields}:raise ValidationError('历史数据处理不能删除原字段')
        additions=[field for field in fields if field['key'] not in existing]
        if not additions:raise ValidationError('请提供新增字段')
    else:
        if not isinstance(additions,list) or not additions:raise ValidationError('请提供新增字段和默认值')
        fields=forms.validate_fields(ctx.project,[*table.fields,*additions],table)
        additions=fields[len(table.fields):]
        if any(field['key'] in existing or field['required'] or field['unique'] or field.get('reference') or field.get('lookup') or field['type'] in {'attachment','member'} for field in additions):raise ValidationError('本升级流程只允许新增非必填、非唯一的普通字段；关联和人员结构请单独设计')
    from .form_design import assert_definition
    assert_definition(table,fields)
    added={field['key']:field for field in fields if field['key'] not in existing}
    if set(defaults)-added.keys():raise ValidationError('回填只能作用于本次新增字段')
    defaults={key:forms.normalize(added[key],value) for key,value in defaults.items()}
    copies=body.get('copy_from',{})
    if not isinstance(copies,dict) or set(copies)-added.keys() or set(copies)&set(defaults) or any(not isinstance(source,str) or source not in existing for source in copies.values()):raise ValidationError('转换映射须从原字段复制到本次新增字段，不能与默认值重叠')
    if definition is not None and any(added[key]['required'] or added[key]['unique'] or added[key].get('reference') or added[key].get('lookup') or added[key]['type'] in {'json','attachment','member'} for key in set(defaults)|set(copies)):
        raise ValidationError('历史数据只能回填到新增的非必填、非唯一普通字段')
    source_fields={field['key']:field for field in table.fields}
    if any(source_fields[source]['type'] in {'json','attachment','member'} for source in copies.values()):raise ValidationError('转换复制仅支持普通标量来源')
    total=table.rows.count()
    if (defaults or copies) and total>10000:raise ValidationError('单个升级计划最多回填 10000 条，请制定更大规模的独立升级方案')
    if defaults or copies:
        with permission_read():
            require(ctx.actor, ctx.project, 'form.view', table)
            require(ctx.actor, ctx.project, 'form.record.edit', table)
    errors=[]
    if copies:
        for pk,values in table.rows.values_list('pk','values').iterator(chunk_size=500):
            for target,source in copies.items():
                try:forms.normalize(added[target],values.get(source))
                except (ValueError,ValidationError):errors.append(f'记录 {pk}：{source} 无法转换为 {added[target]["type"]}')
            if len(errors)>=20:break
        if errors:raise ValidationError(errors)
    highest=table.rows.order_by('-pk').values_list('pk',flat=True).first() or 0
    before={'name':table.name,'fields':table.fields,'revision':table.revision,'rows':total,'max_row_id':highest}
    if definition is not None:before['target_name']=target_name
    if definition and definition.get('emptyTrashVersion') is not None:
        from .record_lifecycle import check_empty_request
        check_empty_request(ctx.project, ctx.actor, table, definition['emptyTrashVersion'])
        before['empty_trash_version'] = definition['emptyTrashVersion']
    elif definition is not None and 'recycleBinEnabled' in definition:
        before['target_recycle_bin'] = definition['recycleBinEnabled']
    if definition is not None and 'layout' in definition:
        from .form_layout import validate_layout
        before['target_layout'] = validate_layout(definition['layout'], fields)
    return SchemaUpgrade.objects.create(table=table,actor=ctx.actor,before=before,target_fields=fields,defaults=defaults,copy_from=copies)


@contextmanager
def lock(table_id):
    key=f'erp.schema.{table_id}'
    with connection.cursor() as cursor:
        cursor.execute('SELECT GET_LOCK(%s,0)',[key]);acquired=cursor.fetchone()[0]
    if acquired!=1:raise ValidationError('该表已有升级进程运行')
    try:yield
    finally:
        with connection.cursor() as cursor:cursor.execute('SELECT RELEASE_LOCK(%s)',[key])


def apply(ctx,table_id,plan_id,job=None):
    table=owned(ctx,table_id)
    plan=SchemaUpgrade.objects.get(pk=plan_id,table=table)
    if plan.status=='completed':return plan
    if plan.defaults or plan.copy_from:
        with permission_read():
            require(ctx.actor, ctx.project, 'form.view', table)
            require(ctx.actor, ctx.project, 'form.record.edit', table)
    if (plan.defaults or plan.copy_from) and plan.before['rows']>500 and job is None:raise ValidationError('超过 500 行的回填必须通过后台任务执行')
    if connection.in_atomic_block:raise ValidationError('MySQL 结构升级必须在外层事务外执行')
    with lock(table.pk):
        plan.refresh_from_db();table.refresh_from_db()
        if plan.status=='completed':return plan
        try:
            from .form_design import assert_definition
            assert_definition(table,plan.target_fields)
            if table.fields==plan.before['fields'] and table.revision==plan.before['revision']:
                # Retain metadata on DDL failure so a retry can introspect partial columns.
                with transaction.atomic():
                    Project.objects.select_for_update().get(pk=table.project_id)
                    table.refresh_from_db()
                    assert_definition(table,plan.target_fields)
                    if table.fields!=plan.before['fields'] or table.revision!=plan.before['revision']:raise ValidationError('结构已被其他操作改变')
                    if 'target_name' in plan.before:
                        forms.validate_definition(ctx.project,{'name':plan.before['target_name'],'fields':plan.target_fields},table)
                        table.name=plan.before['target_name']
                    table.recycle_bin_enabled = plan.before.get('target_recycle_bin', table.recycle_bin_enabled)
                    table.fields=plan.target_fields;table.revision+=1;table.schema_busy=True;table.save()
                    plan.status='schema';plan.error='';plan.save()
            elif table.fields!=plan.target_fields or table.revision!=plan.before['revision']+1:
                raise ValidationError('结构不匹配，禁止覆盖其他人的结构改动')
            storage.sync_structure(table,plan.before['fields'])
            if 'target_layout' in plan.before:
                from .form_layout import save_layout
                save_layout(table, plan.before['target_layout'])
            BusinessTable.objects.filter(pk=table.pk).update(schema_busy=False)
            table.refresh_from_db()
            if job:
                backfill_batches(ctx,table,plan,job)
                return plan
            with transaction.atomic():
                Project.objects.select_for_update().get(pk=table.project_id)
                table.refresh_from_db()
                if table.fields!=plan.target_fields or table.revision!=plan.before['revision']+1:raise ValidationError('回填前结构已变化')
                if (plan.defaults or plan.copy_from) and table.rows.count()>500:raise ValidationError('记录数超过原子回填限制')
                processed=0;records=[]
                for row in table.rows.filter(pk__lte=plan.before.get('max_row_id',2**63-1)).order_by('pk') if plan.defaults or plan.copy_from else []:
                    values=converted(plan,row)
                    if values:records.append({'id':row.pk,'revision':row.revision,'values':values})
                    processed+=1
                    if len(records)==200:
                        batch(ctx,table.pk,{'schemaRevision':table.revision,'records':records});records=[]
                if records:batch(ctx,table.pk,{'schemaRevision':table.revision,'records':records})
                plan.processed=processed
                if 'empty_trash_version' in plan.before:
                    from .record_lifecycle import empty_and_disable
                    empty_and_disable(ctx.project, ctx.actor, table, plan.before['empty_trash_version'])
                plan.status='completed';plan.error='';plan.completed_at=timezone.now();plan.save()
                FormConfigurationAudit.objects.create(project_id_value=table.project_id,table_id_value=table.pk,actor=ctx.actor,kind='schema_upgrade',previous=plan.before,current={'fields':table.fields,'revision':table.revision,'plan_id':plan.pk})
        except Exception as exc:
            plan.status='failed';plan.error=str(exc)[:2000];plan.save(update_fields=['status','error'])
            raise
    return plan


def converted(plan,row):
    fields={field['key']:field for field in plan.target_fields}
    values={key:value for key,value in plan.defaults.items() if row.values.get(key) is None}
    for target,source in plan.copy_from.items():
        if row.values.get(target) is None:values[target]=forms.normalize(fields[target],row.values.get(source))
    return values


def backfill_batches(ctx,table,plan,job):
    while True:
        job.checkpoint(min(99,int(plan.processed/max(1,plan.before['rows'])*100)),f'分批回填，已检查 {plan.processed} 条；原字段保留')
        with job.atomic():
            Project.objects.select_for_update().get(pk=table.project_id)
            table.refresh_from_db()
            if table.fields!=plan.target_fields or table.revision!=plan.before['revision']+1:raise ValidationError('回填结构已改变')
            plan.refresh_from_db()
            rows=list(table.rows.filter(pk__gt=plan.last_row_id,pk__lte=plan.before.get('max_row_id',0)).order_by('pk')[:100])
            if not rows:
                if 'empty_trash_version' in plan.before:
                    from .record_lifecycle import empty_and_disable
                    empty_and_disable(ctx.project, ctx.actor, table, plan.before['empty_trash_version'])
                plan.status='completed';plan.completed_at=timezone.now();plan.error='';plan.save()
                FormConfigurationAudit.objects.create(project_id_value=table.project_id,table_id_value=table.pk,actor=ctx.actor,kind='schema_upgrade',previous=plan.before,current={'fields':table.fields,'revision':table.revision,'plan_id':plan.pk})
                job.complete({'schema_plan_id':plan.pk,'processed':plan.processed,'table_id':table.pk});return
            records=[]
            for row in rows:
                values=converted(plan,row)
                if values:records.append({'id':row.pk,'revision':row.revision,'values':values})
            if records:batch(ctx,table.pk,{'schemaRevision':table.revision,'records':records})
            plan.last_row_id=rows[-1].pk;plan.processed+=len(rows);plan.status='backfill';plan.save()


@permission_read()
def authorize_job(ctx,payload):
    if set(payload)!={'table_id','plan_id'} or any(type(value)is not int for value in payload.values()):raise ValidationError('升级任务参数无效')
    from .data import DataContext
    context=DataContext(ctx.user,ctx.project,'schema_upgrade')
    table=owned(context,payload['table_id']);plan=SchemaUpgrade.objects.get(pk=payload['plan_id'],table=table)
    if plan.defaults or plan.copy_from:
        require(context.actor, context.project, 'form.view', table)
        require(context.actor, context.project, 'form.record.edit', table)
    return context,plan


def execute_job(job,payload):
    job.check();context,plan=authorize_job(job.context,payload)
    if plan.status=='completed':return {'schema_plan_id':plan.pk,'processed':plan.processed}
    apply(context,payload['table_id'],plan.pk,job=job)
    return {}


@transaction.atomic
def enqueue(ctx,table_id,plan_id):
    from . import jobs
    from .context import Context
    from .models import Job
    table=owned(ctx,table_id)
    Project.objects.select_for_update().get(pk=ctx.project.pk)
    plan=SchemaUpgrade.objects.get(pk=plan_id,table=table)
    payload={'table_id':table_id,'plan_id':plan_id}
    context=Context(ctx.actor,ctx.project)
    jobs.authorize(context,'platform.schema_upgrade',payload)
    active=Job.objects.filter(project=ctx.project,kind='platform.schema_upgrade',payload=payload,status__in=['queued','running']).first()
    return active or jobs.enqueue(context,'platform.schema_upgrade',payload)
