import hashlib
import json
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods
from pipecloud.models import Project, ProjectDashboardMember, AccessRole, UserProjectRole
from platform_core.applications import visible_applications


@require_http_methods(['POST'])
@never_cache
def register(request):
    from django.contrib.auth import login
    from django.core.cache import cache
    from django.db import IntegrityError
    from platform_core.models import AccountRole
    from platform_core.role_access import default_role
    key = 'erp-register:' + hashlib.sha256(request.META.get('REMOTE_ADDR', '').encode()).hexdigest()
    cache.add(key, 0, timeout=300)
    try: attempts = cache.incr(key)
    except ValueError: cache.set(key, 1, timeout=300); attempts = 1
    if attempts > 10: return JsonResponse({'error': '注册尝试过多，请五分钟后重试'}, status=429)
    try:
        if len(request.body) > 4096: raise ValueError('注册请求过大')
        body = json.loads(request.body)
        username, password = body.get('username'), body.get('password')
        if not isinstance(username, str) or not username.strip() or len(username) > 150: raise ValueError('请输入有效用户名')
        if not isinstance(password, str) or len(password) > 1024 or password != body.get('passwordConfirm'): raise ValueError('两次密码输入不一致')
        User = get_user_model()
        user = User(username=username.strip())
        user.full_clean(exclude=['password'])
        validate_password(password, user)
        with transaction.atomic():
            user.set_password(password)
            user.save()
            AccountRole.objects.create(user=user, role=default_role())
        login(request, user)
        return JsonResponse({'authenticated': True, 'username': user.username})
    except (ValueError, TypeError, AttributeError, UnicodeDecodeError, ValidationError, IntegrityError) as exc:
        message = '；'.join(exc.messages) if isinstance(exc, ValidationError) else '用户名已存在' if isinstance(exc, IntegrityError) else str(exc)
        return JsonResponse({'error': message}, status=400)


@require_http_methods(['GET', 'POST', 'DELETE'])
@never_cache
def session(request):
    from django.contrib.auth import authenticate, login, logout
    from django.core.cache import cache
    if request.method == 'POST':
        if len(request.body) > 4096:
            return JsonResponse({'error': '登录请求过大'}, status=400)
        try:
            payload = json.loads(request.body)
            username, password = payload.get('username'), payload.get('password')
            if not isinstance(username, str) or not isinstance(password, str) or len(username) > 150 or len(password) > 1024:
                raise ValueError()
        except (ValueError, AttributeError, UnicodeDecodeError):
            return JsonResponse({'error': '请填写用户名和密码'}, status=400)
        key = 'erp-login:' + hashlib.sha256(request.META.get('REMOTE_ADDR', '').encode()).hexdigest()
        cache.add(key, 0, timeout=300)
        try:
            attempts = cache.incr(key)
        except ValueError:
            cache.set(key, 1, timeout=300)
            attempts = 1
        if attempts > 10:
            return JsonResponse({'error': '登录尝试过多，请五分钟后重试'}, status=429)
        user = authenticate(request, username=username, password=password)
        if user is None:
            return JsonResponse({'error': '用户名或密码错误'}, status=401)
        login(request, user)
        cache.delete(key)
    elif request.method == 'DELETE':
        logout(request)
    return JsonResponse({'authenticated': request.user.is_authenticated, 'username': request.user.get_username() if request.user.is_authenticated else ''})


@require_GET
@never_cache
def csrf_token(request):
    from django.middleware.csrf import get_token
    return JsonResponse({'token': get_token(request)})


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
    from platform_core.context import request_project
    project = request_project(request, required=False)
    from platform_core.preset_roles import global_allows
    return JsonResponse({'username': user.get_username(), 'displayName': user.get_full_name().strip() or user.get_username(), 'email': user.email, 'admin': user.is_superuser, 'administrator': global_allows(user, 'applications.manage'), 'staff': user.is_staff, 'permissions':sorted(permissions_for(user,project)) if project else []})


@require_http_methods(['GET', 'POST'])
def users(request):
    if not request.user.is_authenticated or not request.user.is_superuser:
        return JsonResponse({'error': '需要系统管理员权限'}, status=403)
    User = get_user_model()
    from platform_core.preset_roles import ensure
    ensure()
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
                        if (pid,rid) in seen: raise ValueError('项目或角色无效')
                        seen.add((pid,rid));bindings.append(UserProjectRole(user=user,project_id=pid,role_id=rid))
                    project_ids={pid for pid,_ in seen};role_ids={rid for _,rid in seen}
                    valid_projects=set(Project.objects.filter(pk__in=project_ids).values_list('pk',flat=True))
                    valid_roles=set(AccessRole.objects.filter(pk__in=role_ids).values_list('pk',flat=True))
                    if project_ids!=valid_projects or role_ids!=valid_roles: raise ValueError('项目或角色无效')
                    UserProjectRole.objects.filter(user=user).delete()
                    UserProjectRole.objects.bulk_create(bindings)
                    ProjectDashboardMember.objects.filter(user=user).delete()
                else:
                    if not body.get('id'):
                        from platform_core.models import AccountRole
                        from platform_core.role_access import default_role
                        AccountRole.objects.create(user=user, role=default_role())
                if 'roleIds' in body:
                    from platform_core.models import AccountRole
                    ids = body['roleIds']
                    if not isinstance(ids, list) or any(type(pk) is not int for pk in ids) or AccessRole.objects.filter(pk__in=ids).count() != len(set(ids)):
                        raise ValueError('角色分配无效')
                    AccountRole.objects.filter(user=user).delete()
                    AccountRole.objects.bulk_create([AccountRole(user=user, role_id=pk) for pk in set(ids)])
        except (ValueError, TypeError, KeyError, ValidationError) as exc:
            return JsonResponse({'error': '；'.join(exc.messages) if isinstance(exc, ValidationError) else str(exc)}, status=400)
    memberships = {}
    for item in ProjectDashboardMember.objects.all(): memberships.setdefault(item.user_id, []).append({'projectId': item.project_id, 'role': item.role})
    bindings={}
    for item in UserProjectRole.objects.select_related('role'):
        bindings.setdefault(item.user_id,[]).append({'projectId':item.project_id,'roleId':item.role_id,'roleName':item.role.name})
    from platform_core.models import AccountRole
    global_roles = {}
    for binding in AccountRole.objects.select_related('role'):
        global_roles.setdefault(binding.user_id, []).append({'id': binding.role_id, 'name': binding.role.name})
    return JsonResponse({'users': [{'id': u.pk, 'username': u.username, 'active': u.is_active, 'admin': u.is_superuser, 'memberships': memberships.get(u.pk, []),'assignments':bindings.get(u.pk,[]),'roles':global_roles.get(u.pk,[]),'roleIds':[item['id'] for item in global_roles.get(u.pk,[])]} for u in User.objects.order_by('id')], 'projects': list(visible_applications(Project.objects.all()).values('id', 'project_name')), 'roles':list(AccessRole.objects.values('id','name','permissions','builtin'))})


@require_http_methods(['GET','POST','DELETE'])
def roles(request):
    if not request.user.is_authenticated or not request.user.is_superuser: return JsonResponse({'error':'需要系统管理员权限'},status=403)
    from pipecloud.services.rbac import PERMISSIONS
    from platform_core.role_access import role_payload, save_scopes, default_role
    try:
        if request.method!='GET':
            body=json.loads(request.body)
            with transaction.atomic():
                role=AccessRole.objects.select_for_update().filter(pk=body.get('id')).first() if body.get('id') else None
                if body.get('id') and not role: raise ValueError('角色不存在')
                if request.method=='DELETE':
                    if not role or role.builtin or role.assignments.exists() or role.account_members.exists() or role.registrationpolicy_set.exists(): raise ValueError('内置、默认或仍在使用的角色不能删除')
                    role.delete()
                else:
                    name=str(body.get('name') or '').strip();codes=body.get('permissions')
                    if not name or len(name)>100 or not isinstance(codes,list) or any(not isinstance(c,str) or c not in PERMISSIONS for c in codes): raise ValueError('角色名称或权限无效')
                    if AccessRole.objects.filter(name=name).exclude(pk=role.pk if role else None).exists(): raise ValueError('角色名称重复')
                    # All behavior permissions require project visibility; design requires reading the table.
                    selected=set(codes)
                    if selected:selected.add('project.view')
                    if any(c.startswith(('form.', 'workflow.')) for c in selected):selected.add('form.view')
                    if 'form.ai' in selected:selected.update({'form.design','assistant.use'})
                    if any(c.startswith('dashboard.') for c in selected):selected.add('dashboard.view')
                    if role:role.name=name;role.permissions=sorted(selected);role.save()
                    else:role=AccessRole.objects.create(name=name,permissions=sorted(selected))
                    if 'all_applications' in body and type(body['all_applications']) is not bool: raise ValueError('全部应用设置无效')
                    if 'applications' in body or 'all_applications' in body: save_scopes(role, body.get('applications',[]),all_applications=body.get('all_applications',False))
    except (ValueError,TypeError,KeyError) as exc:return JsonResponse({'error':str(exc)},status=400)
    from platform_core.form_access import catalogs_by_project
    from pipecloud.models import ApplicationMenu
    projects=list(visible_applications(Project.objects.all()))
    menus=dict(ApplicationMenu.objects.filter(project_id__in=[project.pk for project in projects]).values_list('project_id','nodes'))
    tables=catalogs_by_project(projects)
    return JsonResponse({'roles':role_payload(), 'default_role_id': default_role().pk, 'permissions':[{'code':code,'group':group,'name':name} for code,(group,name) in PERMISSIONS.items()],
        'applications': [{'id': project.pk, 'name': project.project_name,
            'nodes': menus.get(project.pk, []), 'tables': tables[project.pk]} for project in projects]})



@require_http_methods(['POST'])
def registration_default(request):
    if not request.user.is_authenticated or not request.user.is_active or not request.user.is_superuser:
        return JsonResponse({'error':'需要系统管理员权限'},status=403)
    try:
        from platform_core.role_access import set_default_role
        body=json.loads(request.body)
        if not isinstance(body,dict):raise ValueError('请求无效')
        role=set_default_role(body.get('role_id'),body.get('previous_role_id'))
        return JsonResponse({'default_role_id':role.pk})
    except (ValueError,TypeError,ValidationError,AccessRole.DoesNotExist) as exc:
        return JsonResponse({'error':'；'.join(exc.messages) if isinstance(exc,ValidationError) else '默认角色无效'},status=400)
