"""Trusted plugin tools; model calls can prepare writes but cannot confirm them."""
import hashlib,json
from django.core.serializers.json import DjangoJSONEncoder
from datetime import timedelta
from django.core.exceptions import PermissionDenied,ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.module_loading import import_string
from pipecloud.services.rbac import require_permission
from .registry import installed
from .models import ToolPlan


def registry():return {name:(plugin,spec) for plugin in installed() for name,spec in plugin.ai_tools.items()}


def bounded(value):
    if not isinstance(value,dict) or len(json.dumps(value,ensure_ascii=False,allow_nan=False,cls=DjangoJSONEncoder).encode())>65536:raise ValidationError('工具参数或结果须为不超过 64 KiB 的对象')
    return json.loads(json.dumps(value,cls=DjangoJSONEncoder,allow_nan=False))


def authorize(ctx,name,arguments):
    require_permission(ctx.user,ctx.project,'assistant.use')
    entry=registry().get(name)
    if not entry:raise ValidationError('插件工具未启用')
    plugin,spec=entry
    import_string(spec['authorize'])(ctx,bounded(arguments))
    return plugin,spec


def fingerprint(plugin,spec):return hashlib.sha256(json.dumps({'id':plugin.id,'version':plugin.version,'spec':spec},sort_keys=True).encode()).hexdigest()


def definitions(ctx):
    require_permission(ctx.user,ctx.project,'assistant.use')
    return [{'type':'function','function':{'name':name,'description':spec['description']+('（仅生成待用户确认的计划）' if spec['mode']=='write' else ''),'parameters':spec['parameters']}} for name,(_,spec) in registry().items()]


def execute(ctx,name,arguments):
    plugin,spec=authorize(ctx,name,arguments)
    if spec['mode']=='read':return {'result':bounded(import_string(spec['handler'])(ctx,arguments))}
    with transaction.atomic():
        baseline=bounded(import_string(spec['prepare'])(ctx,arguments))
        plan=ToolPlan.objects.create(project=ctx.project,actor=ctx.user,tool=name,arguments=arguments,baseline=baseline,fingerprint=fingerprint(plugin,spec))
    return {'plan':{'id':plan.pk,'tool':name,'arguments':arguments,'preview':baseline,'expires_at':(plan.created_at+timedelta(minutes=30)).isoformat()}}


@transaction.atomic
def confirm(ctx,plan_id):
    plan=ToolPlan.objects.select_for_update().get(pk=plan_id,project=ctx.project,actor=ctx.user)
    plugin,spec=authorize(ctx,plan.tool,plan.arguments)
    if plan.fingerprint!=fingerprint(plugin,spec):raise ValidationError('工具代码版本已变化，请重新生成计划')
    if plan.status=='executed':return {'result':plan.result,'already_executed':True}
    if plan.status!='proposed' or plan.created_at<timezone.now()-timedelta(minutes=30):raise ValidationError('操作计划已失效，请重新生成')
    current=bounded(import_string(spec['prepare'])(ctx,plan.arguments))
    if current!=plan.baseline:raise ValidationError('计划依赖的配置或数据已变化，请重新生成')
    result=bounded(import_string(spec['handler'])(ctx,plan.arguments,plan.baseline))
    plan.result=result;plan.status='executed';plan.executed_at=timezone.now();plan.save()
    return {'result':result,'already_executed':False}


@transaction.atomic
def cancel(ctx,plan_id):
    require_permission(ctx.user,ctx.project,'assistant.use')
    plan=ToolPlan.objects.select_for_update().get(pk=plan_id,project=ctx.project,actor=ctx.user)
    if plan.status=='executed':raise ValidationError('已执行的计划不能取消')
    plan.status='cancelled';plan.save(update_fields=['status'])
    return {'cancelled':True}
