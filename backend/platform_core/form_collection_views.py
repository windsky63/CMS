import json
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from .context import Context
from . import form_collections as service


def respond(action):
    try:return JsonResponse(action())
    except PermissionDenied as error:return JsonResponse({'error':str(error)},status=403)
    except ObjectDoesNotExist:return JsonResponse({'error':'外链或表单不存在'},status=404)
    except (ValidationError,ValueError,TypeError) as error:
        message='；'.join(error.messages) if isinstance(error,ValidationError) else str(error)
        return JsonResponse({'error':message},status=400)


@require_http_methods(['GET','POST','PATCH'])
def manage(request,link_id=None):
    def action():
        ctx=Context.from_request(request,'form.design')
        if request.method=='GET' and link_id is None:return service.listing(ctx)
        if request.method not in (['PATCH'] if link_id else ['POST']):raise ValidationError('请求方式无效')
        return {'link':service.save(ctx,json.loads(request.body or '{}'),link_id)}
    return respond(action)


@require_http_methods(['GET','POST'])
def public(request,token):
    def action():
        if request.method=='GET':return service.describe(token)
        if len(request.body)>262144:raise ValidationError('提交内容过大')
        return service.submit(token,json.loads(request.body or '{}'))
    response=respond(action)
    response['Cache-Control']='no-store'
    response['Referrer-Policy']='no-referrer'
    return response


public.public_form=True
