from platform_core.role_access import permission_read
import json
from functools import wraps
from django.core.exceptions import PermissionDenied, ValidationError, ObjectDoesNotExist
from django.db import transaction, IntegrityError
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from pipecloud.models import Project
from pipecloud.services.business_tables import TableError, record_payload
from .pagination import page_number
from .context import Context
from .data import DataContext, query, write, batch, receipt
from .form_access import resolve
from .models import FormBehavior, FormConfigurationAudit, RecordRevision, RecordMetadata
from .data_access import scoped_rows, row_fields
from .record_rules import validate_behavior
from .record_context import mutation
from . import record_lifecycle


def endpoint(methods):
    def decorate(fn):
        @wraps(fn)
        @require_http_methods(methods)
        def wrapped(request, table_id, **kwargs):
            try:
                ctx=Context.from_request(request,None)
                from .role_access import require
                table = resolve(ctx.project, table_id)
                code = {'behavior': 'form.design', 'schema_plans': 'form.design', 'apply_schema': 'form.design',
                    'trash': 'form.record.edit', 'action': 'form.record.edit'}.get(fn.__name__, 'form.view')
                require(ctx.user, ctx.project, code, table)
                body=json.loads(request.body or '{}') if request.method!='GET' else {}
                if not isinstance(body,dict): raise ValidationError('请求必须是对象')
                with mutation(ctx.user,ctx.project,source='http'):
                    return JsonResponse(fn(request,DataContext(ctx.user,ctx.project,'http'),table_id,body,**kwargs),safe=False)
            except PermissionDenied as exc:return JsonResponse({'error':str(exc)},status=403)
            except ObjectDoesNotExist:return JsonResponse({'error':'表单或记录不存在或不可访问'},status=404)
            except (ValidationError,TableError,ValueError,TypeError) as exc:return JsonResponse({'error':'；'.join(exc.messages) if isinstance(exc,ValidationError) else str(exc)},status=400)
            except IntegrityError:return JsonResponse({'error':'唯一键或并发版本冲突'},status=409)
        return wrapped
    return decorate


@endpoint(['GET','POST'])
def records(request,ctx,table_id,body):
    spec=json.loads(request.GET.get('spec','{}')) if request.method=='GET' else body
    result = query(ctx,table_id,spec)
    if 'runtime' in request.GET:
        # Reuse the row query's authorised descriptor, never trust client-side grants.
        from hashlib import sha256
        table = result['table']
        config = FormBehavior.objects.filter(table_id=table_id).only('revision','transitions','formulas').first()
        stamp = [ctx.actor.pk,ctx.project.pk,table_id,table['revision'],table['permissions'],config.revision if config else 0]
        result['runtimeVersion'] = sha256(json.dumps(stamp).encode()).hexdigest()
        if request.GET['runtime'] != result['runtimeVersion']:
            result['capabilities'] = runtime_payload(ctx,table['fields'],config,set(table['permissions']))
    return result


@endpoint(['GET','POST'])
def master_detail(request,ctx,table_id,body):
    from . import master_detail as service
    if request.method=='POST':return service.save(ctx,table_id,body)
    if request.GET.get('summary'):
        return service.summary(ctx,table_id,int(request.GET.get('row_id','')),request.GET['summary'])
    return service.children(ctx,table_id,int(request.GET.get('row_id','')),int(request.GET.get('child_table_id','')),request.GET.get('field'))


@endpoint(['GET','POST'])
def schema_plans(request,ctx,table_id,body):
    from . import schema_upgrade as service
    service.owned(ctx,table_id)
    if request.method=='POST':return {'plan':service.payload(service.propose(ctx,table_id,body))}
    return {'plans':[service.payload(plan) for plan in service.SchemaUpgrade.objects.filter(table_id=table_id).order_by('-id')[:50]]}


@endpoint(['POST'])
def apply_schema(request,ctx,table_id,body,plan_id):
    from . import schema_upgrade as service
    table=service.owned(ctx,table_id);plan=service.SchemaUpgrade.objects.get(pk=plan_id,table=table)
    from .trash_jobs import large
    if plan.status!='completed' and (((plan.defaults or plan.copy_from) and plan.before['rows']>500)
            or ('empty_trash_version' in plan.before and large(table))):
        job=service.enqueue(ctx,table_id,plan_id)
        return {'plan':service.payload(plan),'job_id':job.pk,'async':True}
    return {'plan':service.payload(service.apply(ctx,table_id,plan_id))}


@endpoint(['POST'])
def batch_records(request,ctx,table_id,body):
    return {'rows':batch(ctx,table_id,body)}


@endpoint(['POST'])
@transaction.atomic
def batch_delete(request,ctx,table_id,body):
    ctx.require('form.record.delete')
    table=resolve(ctx.project,table_id,write=True)
    Project.objects.select_for_update().get(pk=table.project_id)
    records=body.get('records')
    if body.get('schemaRevision')!=table.revision:raise ValidationError('表结构已变化，请刷新')
    if not isinstance(records,list) or not 1<=len(records)<=500:raise ValidationError('每批接受1至500条记录')
    if any(not isinstance(item,dict) or set(item)!={'id','revision'} or type(item['id'])is not int or type(item['revision'])is not int for item in records):raise ValidationError('删除参数须包含记录及版本')
    if len({item['id'] for item in records})!=len(records):raise ValidationError('批量记录不能重复')
    record_lifecycle.delete_many(ctx.project,ctx.actor,table_id,records,schema_revision=body['schemaRevision'])
    return {'deleted':len(records)}


@endpoint(['POST'])
def preview_formulas(request,ctx,table_id,body):
    from .record_rules import prepare, formula
    from .role_access import require
    table = resolve(ctx.project,table_id)
    values = body.get('values',{})
    if not isinstance(values,dict) or len(values)>80:
        raise ValidationError('公式预览参数无效')
    from pipecloud.services.business_tables import normalize
    sample = {f['key']:normalize(dict(f,required=False),values.get(f['key']))
              for f in table.fields if f['type'] in ('number','integer','money','date','text','boolean') and not f.get('serial')}
    if 'expression' in body:
        require(ctx.actor,ctx.project,'form.design',table)
        return {'result':formula(body['expression'],sample)}
    config = FormBehavior.objects.filter(table=table).first()
    result = prepare(table,sample)
    return {'values':{key:result[key] for key in config.formulas} if config else {}}


@endpoint(['GET'])
@permission_read()
def capabilities(request,ctx,table_id,body):
    from .role_access import scoped_codes
    ctx.require('form.view');table=resolve(ctx.project,table_id)
    config=FormBehavior.objects.filter(table=table).first()
    permissions=scoped_codes(ctx.actor,ctx.project,table) if config and config.transitions else set()
    return runtime_payload(ctx,table.fields,config,permissions)


def runtime_payload(ctx, fields, config, permissions):
    return {'actor_id':ctx.actor.pk,'behavior_revision':config.revision if config else 0,'has_formulas':bool(config and config.formulas),'computed_fields':(list(config.formulas) if config else []) + [f['key'] for f in fields if f.get('serial')],
        'actions':[{'id':key,'label':value.get('label') or key,'from':value['from'],'to':value['to']}
            for key,value in (config.transitions.items() if config else []) if value['permission'] in permissions and 'form.record.edit' in permissions]}


@endpoint(['GET','PUT'])
@transaction.atomic
def behavior(request,ctx,table_id,body):
    ctx.require('form.design')
    table=resolve(ctx.project,table_id)
    if table.project_id!=ctx.project.pk:raise PermissionDenied('业务规则由表单所属应用管理')
    Project.objects.select_for_update().get(pk=table.project_id)
    config=FormBehavior.objects.filter(table=table).first()
    if request.method=='PUT':
        if body.get('revision')!=(config.revision if config else 0):raise ValidationError('业务规则已变化')
        values=validate_behavior(table,body)
        previous={key:getattr(config,key) for key in values} if config else {}
        if config:
            for key,value in values.items():setattr(config,key,value)
            config.revision+=1;config.save()
        else:config=FormBehavior.objects.create(table=table,**values)
        FormConfigurationAudit.objects.create(project_id_value=ctx.project.pk,table_id_value=table.pk,actor=ctx.actor,kind='behavior',previous=previous,current=values)
    from pipecloud.services.rbac import PERMISSIONS
    return {'permission_options':[{'code':code,'name':title} for code,(_,title) in PERMISSIONS.items()],'revision':config.revision if config else 0,**({key:getattr(config,key) for key in ('rules','formulas','transitions','locked_states')} if config else {'rules':[],'formulas':{},'transitions':{},'locked_states':[]})}


@endpoint(['GET'])
def history(request,ctx,table_id,body,row_id):
    ctx.require('form.view');table=resolve(ctx.project,table_id)
    row=scoped_rows(ctx.project,ctx.actor,table,include_deleted=True).filter(pk=row_id).first()
    if row is None and not ctx.actor.is_superuser:raise PermissionDenied('记录不在可见范围')
    from .data_access import readable_fields
    fields=row_fields(ctx.project,ctx.actor,table,row) if row else readable_fields(ctx.project,ctx.actor,table)
    result=[]
    for revision in RecordRevision.objects.filter(table_id_value=table_id,row_id_value=row_id).order_by('-id')[:200]:
        def redact(snapshot):return {**snapshot,'values':{key:value for key,value in snapshot.get('values',{}).items() if key in fields}}
        result.append({'id':revision.pk,'actor':revision.actor_name,'source':revision.source,'action':revision.action,
                       'previous':redact(revision.previous),'current':redact(revision.current),'created_at':revision.created_at})
    return {'revisions':result}


@endpoint(['GET'])
def trash(request,ctx,table_id,body):
    ctx.require('form.view');ctx.require('form.record.edit');table=resolve(ctx.project,table_id)
    if not table.recycle_bin_enabled: raise ValidationError('表单未启用回收站')
    rows=scoped_rows(ctx.project,ctx.actor,table,include_deleted=True).filter(platform_metadata__deleted_at__isnull=False).order_by('-platform_metadata__deleted_at')
    page=page_number(request.GET.get('page',1));total=rows.count()
    return {'total':total,'page':page,'rows':[record_payload(row) for row in rows[(page-1)*50:page*50]]}


@endpoint(['POST'])
def restore(request,ctx,table_id,body,row_id):
    row=record_lifecycle.restore(ctx.project,ctx.actor,table_id,row_id,body.get('revision'),body.get('schemaRevision'))
    return {'row':receipt(ctx,row)}


@endpoint(['DELETE'])
def purge(request,ctx,table_id,body,row_id):
    return record_lifecycle.delete(ctx.project,ctx.actor,table_id,row_id,body.get('revision'),purge=True)


@endpoint(['POST'])
@transaction.atomic
def action(request,ctx,table_id,body,row_id,action_id):
    from .record_actions import perform
    return perform(ctx,table_id,body,row_id,action_id)
