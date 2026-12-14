import json
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from pipecloud.models import Project, ProjectDashboardMember, AccessRole, UserProjectRole


@require_http_methods(['GET', 'POST'])
def account(request):
    user = request.user
    if not user.is_authenticated or not user.is_active:
        return JsonResponse({'error': '请先登录'}, status=401)
    if request.method == 'POST':
        try:
            body = json.loads(request.body)
            if not user.check_password(body.get('oldPassword', '')):
                return JsonResponse({'error': '原密码错误'}, status=400)
            validate_password(body.get('newPassword', ''), user)
            user.set_password(body['newPassword']); user.save(update_fields=['password'])
            update_session_auth_hash(request, user)
        except (ValueError, TypeError, ValidationError) as exc:
            return JsonResponse({'error': '；'.join(exc.messages) if isinstance(exc, ValidationError) else '请求无效'}, status=400)
    from pipecloud.services.rbac import permissions_for
    project_id=request.GET.get('project_id')
    project=Project.objects.filter(pk=project_id).first() if project_id and str(project_id).isdigit() else None
    return JsonResponse({'username': user.get_username(), 'displayName': user.get_full_name().strip() or user.get_username(), 'email': user.email, 'admin': user.is_superuser, 'staff': user.is_staff, 'permissions':sorted(permissions_for(user,project)) if project else []})


@require_http_methods(['GET', 'POST'])
def users(request):
    if not request.user.is_authenticated or not request.user.is_superuser:
        return JsonResponse({'error': '需要系统管理员权限'}, status=403)
    User = get_user_model()
    if request.method == 'POST':
        try:
            body = json.loads(request.body)
            with transaction.atomic():
                user = User.objects.select_for_update().filter(pk=body.get('id')).first() if body.get('id') else None
                if body.get('id') and user is None: raise ValueError('用户不存在')
                if user and user.is_superuser: raise ValueError('管理员账号请通过 Django 管理后台维护')
                if user is None:
                    username = body.get('username', '').strip()
                    if not username or len(username) > 150 or User.objects.filter(username=username).exists(): raise ValueError('用户名无效或已存在')
                    user = User(username=username)
                password = body.get('password')
                if password:
                    validate_password(password, user); user.set_password(password)
                elif not user.pk: raise ValueError('新用户必须设置密码')
                user.is_active = body.get('active', True) is True
                user.save()
                if 'assignments' in body:
                    assignments=body['assignments']
                    if not isinstance(assignments,list): raise ValueError('角色分配无效')
                    bindings=[]; seen=set()
                    for item in assignments:
                        pid,rid=int(item['projectId']),int(item['roleId'])
                        if (pid,rid) in seen or not Project.objects.filter(pk=pid).exists() or not AccessRole.objects.filter(pk=rid).exists(): raise ValueError('项目或角色无效')
                        seen.add((pid,rid));bindings.append(UserProjectRole(user=user,project_id=pid,role_id=rid))
                    UserProjectRole.objects.filter(user=user).delete()
                    UserProjectRole.objects.bulk_create(bindings)
                    ProjectDashboardMember.objects.filter(user=user).delete()
                else:
                    raise ValueError('请通过用户、角色、权限分配项目访问权限')
        except (ValueError, TypeError, KeyError, ValidationError) as exc:
            return JsonResponse({'error': '；'.join(exc.messages) if isinstance(exc, ValidationError) else str(exc)}, status=400)
    memberships = {}
    for item in ProjectDashboardMember.objects.all(): memberships.setdefault(item.user_id, []).append({'projectId': item.project_id, 'role': item.role})
    bindings={}
    for item in UserProjectRole.objects.select_related('role'):
        bindings.setdefault(item.user_id,[]).append({'projectId':item.project_id,'roleId':item.role_id,'roleName':item.role.name})
    return JsonResponse({'users': [{'id': u.pk, 'username': u.username, 'active': u.is_active, 'admin': u.is_superuser, 'memberships': memberships.get(u.pk, []),'assignments':bindings.get(u.pk,[])} for u in User.objects.order_by('id')], 'projects': list(Project.objects.values('id', 'project_name')), 'roles':list(AccessRole.objects.values('id','name','permissions','builtin'))})


@require_http_methods(['GET','POST','DELETE'])
def roles(request):
    if not request.user.is_authenticated or not request.user.is_superuser: return JsonResponse({'error':'需要系统管理员权限'},status=403)
    from pipecloud.services.rbac import PERMISSIONS
    try:
        if request.method!='GET':
            body=json.loads(request.body)
            with transaction.atomic():
                role=AccessRole.objects.select_for_update().filter(pk=body.get('id')).first() if body.get('id') else None
                if body.get('id') and not role: raise ValueError('角色不存在')
                if request.method=='DELETE':
                    if not role or role.builtin or role.assignments.exists(): raise ValueError('内置角色或仍在使用的角色不能删除')
                    role.delete()
                else:
                    name=str(body.get('name') or '').strip();codes=body.get('permissions')
                    if not name or len(name)>100 or not isinstance(codes,list) or any(not isinstance(c,str) or c not in PERMISSIONS for c in codes): raise ValueError('角色名称或权限无效')
                    if AccessRole.objects.filter(name=name).exclude(pk=role.pk if role else None).exists(): raise ValueError('角色名称重复')
                    # All behavior permissions require project visibility; design requires reading the table.
                    selected=set(codes)
                    if selected:selected.add('project.view')
                    if any(c.startswith('form.') for c in selected):selected.add('form.view')
                    if 'form.ai' in selected:selected.update({'form.design','assistant.use'})
                    if any(c.startswith('dashboard.') for c in selected):selected.add('dashboard.view')
                    if role:role.name=name;role.permissions=sorted(selected);role.save()
                    else:AccessRole.objects.create(name=name,permissions=sorted(selected))
    except (ValueError,TypeError,KeyError) as exc:return JsonResponse({'error':str(exc)},status=400)
    return JsonResponse({'roles':list(AccessRole.objects.values('id','name','permissions','builtin')), 'permissions':[{'code':code,'group':group,'name':name} for code,(group,name) in PERMISSIONS.items()]})

