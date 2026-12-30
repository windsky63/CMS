import json
from functools import wraps
from django.core.exceptions import ObjectDoesNotExist,PermissionDenied,ValidationError
from django.db import IntegrityError
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.db.models import Q
from .context import Context
from .models import Dictionary
from . import directory as service


def endpoint(methods):
    def decorate(fn):
        @wraps(fn)
        @require_http_methods(methods)
        def wrapped(request,**kwargs):
            try:
                if not request.user.is_authenticated or not request.user.is_active: raise PermissionDenied('请先登录')
                ctx=Context.from_request(request,None) if fn.__name__ == 'picker' else Context(request.user, None)
                body=json.loads(request.body or '{}') if request.method!='GET' else {}
                if not isinstance(body,dict):raise ValidationError('请求必须是对象')
                return JsonResponse(fn(request,ctx,body,**kwargs))
            except PermissionDenied as exc:return JsonResponse({'error':str(exc)},status=403)
            except ObjectDoesNotExist:return JsonResponse({'error':'目录对象不存在或不可访问'},status=404)
            except IntegrityError:return JsonResponse({'error':'编码重复或目录引用冲突'},status=409)
            except (ValidationError,ValueError,TypeError) as exc:return JsonResponse({'error':'；'.join(exc.messages) if isinstance(exc,ValidationError) else str(exc)},status=400)
        return wrapped
    return decorate


@endpoint(['GET'])
def catalog(request,ctx,body):
    from .preset_roles import global_codes
    codes=global_codes(ctx.user, ['directory.manage','directory.delete'])
    return {**service.catalog(ctx,request.GET.get('page',1),request.GET.get('q','')),
            'can_manage': 'directory.manage' in codes, 'can_delete': 'directory.delete' in codes}


@endpoint(['GET'])
def picker(request,ctx,body):
    return service.picker(ctx,request.GET.get('table_id'),request.GET.get('field'),request.GET.get('q',''),request.GET.get('page',1),request.GET.get('selected'))


@endpoint(['POST'])
def departments(request,ctx,body):
    return {'department':service.department_payload(service.save_department(ctx,body))}


@endpoint(['PATCH','DELETE'])
def department(request,ctx,body,department_id):
    if request.method=='DELETE':service.delete_department(ctx,department_id,body.get('revision'));return {'deleted':True}
    return {'department':service.department_payload(service.save_department(ctx,body,department_id))}


@endpoint(['PATCH'])
def person(request,ctx,body,user_id):
    result=service.place(ctx,user_id,body.get('department_id'),body.get('revision'))
    return {'department_id':result.department_id,'revision':result.revision}


@endpoint(['GET','POST'])
def dictionaries(request,ctx,body):
    if request.method=='POST':return {'dictionary':service.dictionary_payload(service.save_dictionary(ctx,body))}
    service.require_read(ctx)
    return {'dictionaries':[service.dictionary_payload(item) for item in Dictionary.objects.order_by('code')]}


@endpoint(['PATCH','DELETE'])
def dictionary(request,ctx,body,dictionary_id):
    result=service.save_dictionary(ctx,body,dictionary_id,delete=request.method=='DELETE')
    return {'dictionary':service.dictionary_payload(result)} if result else {'deleted':True}
