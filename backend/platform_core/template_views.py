import json
from functools import wraps
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.db import IntegrityError
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from .pagination import page_number
from .context import Context
from .record_context import mutation
from .models import FormTemplate
from . import form_templates as service


def endpoint(methods):
    def decorate(fn):
        @wraps(fn)
        @require_http_methods(methods)
        def wrapped(request,**kwargs):
            try:
                ctx=Context.from_request(request,'form.design')
                body=json.loads(request.body or '{}')
                if not isinstance(body,dict): raise ValidationError('请求必须是对象')
                service.access(ctx)
                with mutation(ctx.user,ctx.project,source='form_template'):
                    return JsonResponse(fn(request,ctx,body,**kwargs))
            except PermissionDenied as exc: return JsonResponse({'error':str(exc)},status=403)
            except ObjectDoesNotExist: return JsonResponse({'error':'模板或来源表单不存在'},status=404)
            except IntegrityError: return JsonResponse({'error':'模板名称已存在'},status=409)
            except (ValidationError,ValueError,TypeError) as exc:
                return JsonResponse({'error':'；'.join(exc.messages) if isinstance(exc,ValidationError) else str(exc)},status=400)
        return wrapped
    return decorate


@endpoint(['GET','POST'])
def collection(request,ctx,body):
    if request.method=='POST': return {'template':service.payload(service.save(ctx,body),detail=True,user=ctx.user)}
    query=FormTemplate.objects.order_by('-updated_at','-pk')
    search=request.GET.get('search','').strip()[:120]
    if search: query=query.filter(name__icontains=search)
    page=page_number(request.GET.get('page',1))
    return {'templates':[service.payload(item,user=ctx.user) for item in query[(page-1)*50:page*50]],'total':query.count(),'page':page}


@endpoint(['GET','DELETE'])
def detail(request,ctx,body,template_id):
    if request.method=='DELETE':
        service.remove(ctx,template_id,body.get('revision'))
        return {'deleted':True}
    return {'template':service.payload(FormTemplate.objects.get(pk=template_id),detail=True,user=ctx.user)}


@endpoint(['POST'])
def create(request,ctx,body,template_id):
    from pipecloud.services.business_tables import describe
    return {'table':describe(service.create_form(ctx,template_id,body))}
