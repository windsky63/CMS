"""Private resumable uploads: offsets, idempotent retries and permissions checked on every step."""
from platform_core.role_access import permission_read
import os
import json
from datetime import timedelta
from pathlib import Path
from django.core.files import File
from django.core.serializers.json import DjangoJSONEncoder
from django.core.exceptions import PermissionDenied,ValidationError
from django.db import transaction
from django.utils import timezone
from pipecloud.services.rbac import require_permission
from . import files
from .data_access import authorize
from .form_access import resolve
from .models import FileUploadSession

CHUNK=8*1024*1024


def path(session):
    return Path(files.storage().path(f'_upload_sessions/{session.pk}.part'))


@permission_read()
def permission(ctx,table_id=None,target_id=None,revision=None):
    if target_id:
        item=files.get(ctx,target_id,write=True)
        if item.revision!=revision:raise ValidationError('文件版本已变化，请刷新')
        return item.table_id
    if table_id:
        table=resolve(ctx.project,table_id,write=True)
        try:authorize(ctx.project,ctx.user,table,'create')
        except PermissionDenied:authorize(ctx.project,ctx.user,table,'update')
        return table.pk
    require_permission(ctx.user,ctx.project,'project.edit')
    return None


def payload(session):
    return {'id':str(session.pk),'offset':session.received,'size':session.expected_size,'chunk_size':CHUNK,'status':session.status,'result':session.result}


def get(ctx,session_id,lock=False):
    query=FileUploadSession.objects.select_for_update() if lock else FileUploadSession.objects
    session=query.get(pk=session_id,actor=ctx.user,project=ctx.project)
    if session.expires_at<=timezone.now():raise ValidationError('上传会话已过期，请重新上传')
    if session.status!='completed':permission(ctx,session.table_id,session.target_id,session.expected_revision)
    else:files.get(ctx,session.result['id'])
    return session


@transaction.atomic
def begin(ctx,body):
    name=files.filename(body.get('name',''));size=body.get('size');fingerprint=body.get('fingerprint')
    if type(size)is not int or not 0<size<2**63 or not isinstance(fingerprint,str) or not 1<=len(fingerprint)<=160:raise ValidationError('文件大小或续传标识无效')
    for key in ('target_id','table_id','revision'):
        if body.get(key) is not None and (type(body[key]) is not int or body[key]<=0):raise ValidationError('上传目标或版本无效')
    target_id=body.get('target_id');table_id=permission(ctx,body.get('table_id'),target_id,body.get('revision'))
    from pipecloud.models import Project, BusinessTable
    from .file_folders import get_in_scope
    owner = BusinessTable.objects.get(pk=table_id).project_id if table_id else ctx.project.pk
    Project.objects.select_for_update().get(pk=owner)
    folder = get_in_scope(owner, table_id, body.get('folder_id')) if not target_id else None
    existing=FileUploadSession.objects.filter(actor=ctx.user,project=ctx.project,fingerprint=fingerprint,name=name,expected_size=size,table_id=table_id,folder=folder,target_id=target_id,expected_revision=body.get('revision'),status='uploading',expires_at__gt=timezone.now()).first()
    if existing:return payload(existing)
    session=FileUploadSession.objects.create(actor=ctx.user,project=ctx.project,table_id=table_id,folder=folder,target_id=target_id,expected_revision=body.get('revision'),name=name,expected_size=size,fingerprint=fingerprint,expires_at=timezone.now()+timedelta(days=1))
    destination=path(session);destination.parent.mkdir(parents=True,exist_ok=True);destination.touch(exist_ok=False)
    return payload(session)


@transaction.atomic
def append(ctx,session_id,offset,stream):
    session=get(ctx,session_id,True)
    if session.status!='uploading':raise ValidationError('该上传会话不可写入')
    if type(offset)is not int or offset<0:raise ValidationError('分片位置无效')
    chunk=stream.read(CHUNK+1)
    if not chunk or len(chunk)>CHUNK or offset+len(chunk)>session.expected_size:raise ValidationError('分片大小无效')
    destination=path(session)
    with destination.open('r+b') as output:
        if offset<session.received:
            if offset+len(chunk)>session.received:raise ValidationError('分片与已接收内容重叠')
            output.seek(offset)
            if output.read(len(chunk))!=chunk:raise ValidationError('重试分片与已接收内容不一致')
            return payload(session)
        if offset!=session.received:raise ValidationError('分片位置与服务端进度不一致，请刷新进度')
        output.seek(0,2)
        if output.tell()<session.received:raise ValidationError('上传内容缺失，请重新上传')
        output.truncate(session.received);output.seek(session.received);output.write(chunk);output.flush();os.fsync(output.fileno())
    session.received+=len(chunk);session.expires_at=timezone.now()+timedelta(days=1);session.save(update_fields=['received','expires_at'])
    return payload(session)


@transaction.atomic
def complete(ctx,session_id):
    session=get(ctx,session_id,True)
    if session.status=='completed':return {'file':session.result}
    if session.received!=session.expected_size:raise ValidationError('文件尚未上传完整')
    destination=path(session)
    if destination.stat().st_size!=session.expected_size:raise ValidationError('上传文件长度不一致')
    with destination.open('rb') as stream:
        result=files.upload(ctx,File(stream,name=session.name),session.target_id,session.expected_revision,session.table_id,enforce_size_limit=False,folder_id=session.folder_id)
    result=json.loads(json.dumps(result,cls=DjangoJSONEncoder))
    session.status='completed';session.result=result;session.save(update_fields=['status','result'])
    transaction.on_commit(lambda:destination.unlink(missing_ok=True))
    return {'file':result}


def cleanup():
    ids=list(FileUploadSession.objects.filter(expires_at__lte=timezone.now()).values_list('pk',flat=True)[:500])
    for pk in ids:
        with transaction.atomic():
            session=FileUploadSession.objects.select_for_update().filter(pk=pk,expires_at__lte=timezone.now()).first()
            if session is None:continue
            path(session).unlink(missing_ok=True);session.delete()
    return len(ids)
