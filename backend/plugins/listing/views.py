import json
from platform_core.list_views import list_views
from platform_core.form_templates import valid_title
from django.core.exceptions import PermissionDenied, ValidationError, ObjectDoesNotExist
from django.db import transaction
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from pipecloud.models import Project, BusinessTable, ApplicationMenu, FormPresentation
from pipecloud.services.rbac import require_permission, permissions_for


@require_http_methods(['PATCH'])
def presentation(request, project_id, table_id):
    if not request.user.is_authenticated or not request.user.is_active: return JsonResponse({'error': '请先登录'}, status=401)
    try:
        project = Project.objects.get(pk=project_id)
        require_permission(request.user, project, 'form.design')
        body = json.loads(request.body)
        if not isinstance(body, dict): raise ValidationError('请求无效')
        with transaction.atomic():
            Project.objects.select_for_update().get(pk=project.pk)
            table = BusinessTable.objects.get(pk=table_id, project=project)
            from platform_core.role_access import require
            require(request.user, project, 'form.design', table)
            if table.schema_busy:
                raise ValidationError('表单结构正在更新，请稍后重试')
            config = FormPresentation.objects.filter(table=table).first()
            if body.get('revision') != (config.revision if config else 0): raise ValidationError('设置已更新，请刷新后重试')
            columns, description, title = body.get('columns'), body.get('description', ''), body.get('title_field', '')
            fields = {f['key'] for f in table.fields}
            if not isinstance(columns, list) or not columns or any(not isinstance(key, str) or key not in fields for key in columns) or len(set(columns)) != len(columns): raise ValidationError('请选择有效且不重复的列表字段')
            if not isinstance(description, str) or len(description) > 2000 or not valid_title(title, fields): raise ValidationError('表单说明或数据标题字段无效')
            if not config: config = FormPresentation(table=table, revision=0)
            if 'views' in body:
                config.views = list_views(body['views'], table.fields)
            config.columns, config.description, config.title_field = columns, description, title
            config.revision += 1; config.save()
        return JsonResponse({'saved': True, 'revision': config.revision})
    except PermissionDenied as exc: return JsonResponse({'error': str(exc)}, status=403)
    except ObjectDoesNotExist: return JsonResponse({'error': '应用或表单不存在'}, status=404)
    except (ValueError, TypeError, ValidationError) as exc:
        return JsonResponse({'error': '；'.join(exc.messages) if isinstance(exc, ValidationError) else '请求无效'}, status=400)
