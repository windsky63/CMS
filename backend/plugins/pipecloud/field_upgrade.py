"""Explicit configuration upgrade for the legacy text welding-status column."""
from platform_core.role_access import permission_read
import json

from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods

from pipecloud.services.rbac import require_permission
from platform_core import boolean_upgrade, jobs
from platform_core.context import Context
from platform_core.job_views import payload as job_payload
from platform_core.models import BooleanFieldUpgrade, Job
from .models import FormBinding


@require_http_methods(['GET', 'POST'])
def endpoint(request):
    try:
        with permission_read():
            ctx = Context.from_request(request, None, plugin_id='pipecloud')
            for code in ('project.edit', 'form.design', 'form.record.edit', 'pipecloud.configure'):
                require_permission(ctx.user, ctx.project, code)
        binding = FormBinding.objects.select_related('table').get(workspace__project=ctx.project, role='WeldingPlanRow')
        if binding.table.project_id != ctx.project.pk:
            raise PermissionDenied('业务状态表单不属于当前应用')
        key = binding.fields['completed_flag']
        field = next(item for item in binding.table.fields if item['key'] == key)
        if request.method == 'GET':
            pending = BooleanFieldUpgrade.objects.filter(table=binding.table, field_key=key,
                status__in=['physical', 'data']).order_by('-pk').first()
            if pending:
                return JsonResponse({'needed': True, 'plan': boolean_upgrade.payload(pending),
                                     'can_resume': pending.actor_id == ctx.user.pk or ctx.user.is_superuser})
            if field['type'] == 'boolean':
                return JsonResponse({'needed': False})
            report = boolean_upgrade.inspect(ctx, binding.table_id, key, binding.table.revision)
            return JsonResponse({'needed': True, 'report': report})
        body = json.loads(request.body or '{}')
        if not isinstance(body, dict) or set(body) - {'action', 'revision', 'plan_id'}:
            raise ValidationError('字段升级参数无效')
        if body.get('action') == 'preview':
            plan = boolean_upgrade.propose(ctx, binding.table_id, key, body.get('revision'))
            return JsonResponse({'plan': boolean_upgrade.payload(plan)})
        if body.get('action') == 'apply':
            plan = BooleanFieldUpgrade.objects.get(pk=body.get('plan_id'), table=binding.table, field_key=key)
            payload = {'plan_id': plan.pk}
            jobs.authorize(ctx, 'platform.boolean_upgrade', payload)
            active = Job.objects.filter(project=ctx.project, actor=ctx.user, kind='platform.boolean_upgrade',
                payload=payload, status__in=['queued', 'running']).order_by('-pk').first()
            job = active or jobs.enqueue(ctx, 'platform.boolean_upgrade', payload)
            return JsonResponse({'job': job_payload(job)})
        raise ValidationError('请选择预览备份或执行升级')
    except PermissionDenied as exc:
        return JsonResponse({'error': str(exc)}, status=403)
    except ObjectDoesNotExist:
        return JsonResponse({'error': '升级记录或业务表单不存在'}, status=404)
    except (ValidationError, ValueError, TypeError, StopIteration) as exc:
        return JsonResponse({'error': '；'.join(exc.messages) if isinstance(exc, ValidationError) else str(exc)}, status=400)
