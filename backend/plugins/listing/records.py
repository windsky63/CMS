import json
from uuid import UUID

from django.core.exceptions import PermissionDenied, ValidationError, ObjectDoesNotExist
from django.db import transaction
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from platform_core.context import request_project
from platform_core.data_access import scoped_rows
from platform_core.form_access import resolve
from platform_core.role_access import require
from .models import RecordComment, DesignDraft


@require_http_methods(['GET','POST'])
@transaction.atomic
def records(request,project_id,table_id,row_id=None):
    try:
        project=request_project(request,route_id=project_id)
        user=request.user
        if not user.is_authenticated or not user.is_active:
            raise PermissionDenied('请先登录')
        writing=request.method=='POST'
        table=resolve(project,table_id,write=writing)
        body=json.loads(request.body) if writing else {}
        if not isinstance(body,dict):
            raise ValidationError('请求无效')
        if row_id is None:
            require(user,project,'form.design',table)
            if table.project_id!=project.pk:
                raise PermissionDenied('请在所属应用编辑草稿')
            table=type(table).objects.select_for_update().get(pk=table.pk)
            draft=DesignDraft.objects.filter(table=table,actor=user).first()
            if writing:
                definition=body.get('definition')
                if (table.schema_busy or body.get('schema_revision')!=table.revision
                        or body.get('revision')!=(draft.revision if draft else 0)):
                    raise ValidationError('结构或草稿已经变化，请重新加载')
                if (not isinstance(definition,dict) or set(definition)!={'name','fields','layout'}
                        or not isinstance(definition['fields'],list) or not isinstance(definition['layout'],list)
                        or len(json.dumps(definition,allow_nan=False))>500000):
                    raise ValidationError('草稿结构无效或超过容量')
                draft,_=DesignDraft.objects.update_or_create(table=table,actor=user,
                    defaults=dict(schema_revision=table.revision,definition=definition,revision=body['revision']+1))
            return JsonResponse({'draft':{'definition':draft.definition,'revision':draft.revision,
                'schema_revision':draft.schema_revision,'updated_at':draft.updated_at} if draft else None})
        from platform_core.role_access import permission_read
        with permission_read():
            rows=scoped_rows(project,user,table)
            if writing: require(user,project,'form.record.edit',table)
        row=(rows.select_for_update() if writing else rows).get(pk=row_id)
        if writing:
            text=body.get('body')
            if not isinstance(text,str) or not 1<=len(text.strip())<=2000:
                raise ValidationError('评论应为 1 至 2000 字')
            if row.revision!=body.get('revision'):
                raise ValidationError('记录已更新，请刷新后评论')
            item,_=RecordComment.objects.get_or_create(request_id=UUID(str(body.get('request_id'))),
                defaults=dict(project=project,row=row,actor=user,body=text.strip()))
            if (item.project_id,item.row_id,item.actor_id,item.body)!=(project.pk,row.pk,user.pk,text.strip()):
                raise ValidationError('评论请求已使用')
        items=RecordComment.objects.filter(project=project,row=row).order_by('-id')
        if request.GET.get('before'):
            items=items.filter(pk__lt=int(request.GET['before']))
        return JsonResponse({'items':list(items.values('id','actor__username','body','created_at')[:50])})
    except PermissionDenied as exc:
        return JsonResponse({'error':str(exc)},status=403)
    except ObjectDoesNotExist:
        return JsonResponse({'error':'记录不可用'},status=404)
    except (ValidationError,ValueError,TypeError,OverflowError) as exc:
        return JsonResponse({'error':str(exc)},status=400)
