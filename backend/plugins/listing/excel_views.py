import json
from zipfile import BadZipFile
from xml.etree.ElementTree import ParseError
from functools import wraps
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.db import DatabaseError
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from platform_core.context import Context, request_project
from platform_core.job_views import payload as job_payload
from pipecloud.services.business_tables import TableError
from . import excel_forms as service


def endpoint(methods):
    def decorate(fn):
        @wraps(fn)
        @require_http_methods(methods)
        def wrapped(request, project_id, **kwargs):
            try:
                project = request_project(request, route_id=project_id)
                ctx = Context(request.user, project)
                service.authorize(ctx)
                return JsonResponse(fn(request, ctx, **kwargs), json_dumps_params={'ensure_ascii': False})
            except PermissionDenied as exc: return JsonResponse({'error': str(exc)}, status=403)
            except ObjectDoesNotExist: return JsonResponse({'error': '预览或应用不存在'}, status=404)
            except (BadZipFile, ParseError, OSError, KeyError, IndexError):
                return JsonResponse({'error': 'Excel 文件损坏或内容格式无效，请重新保存为 .xlsx 后导入'}, status=400)
            except (ValidationError, TableError, ValueError, TypeError) as exc:
                return JsonResponse({'error': '；'.join(exc.messages) if isinstance(exc, ValidationError) else str(exc)}, status=400)
            except DatabaseError: return JsonResponse({'error': '数据或表单名称冲突，请刷新后重试'}, status=409)
        return wrapped
    return decorate


@endpoint(['POST'])
def preview(request, ctx):
    if len(request.FILES.getlist('file')) != 1: raise ValidationError('请选择一个 Excel 工作簿')
    return service.preview(ctx, request.FILES['file'], request.POST.get('sheet') or None, int(request.POST.get('header_row', 1)))


@endpoint(['GET'])
def detail(request, ctx, plan_id):
    return service.payload(service.owned(ctx, plan_id))


@endpoint(['POST'])
def confirm(request, ctx, plan_id):
    body = json.loads(request.body or '{}')
    if not isinstance(body, dict): raise ValidationError('创建参数无效')
    result = service.submit(ctx, plan_id, body)
    if 'job' in result: result['job'] = job_payload(result['job'])
    return result
