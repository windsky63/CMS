import json
import hashlib

from django.http import JsonResponse, StreamingHttpResponse
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from pipecloud.services.assistant import assistant_status, stream_answer, validate_payload, KNOWLEDGE, account_balance
from pipecloud.services.document_knowledge import KnowledgeError
from pipecloud.services.assistant_history import owner_key, clean_histories
from pipecloud.models import AssistantConversationHistory, Project


@require_http_methods(['GET', 'POST', 'DELETE'])
def dashboard_session(request):
    from django.conf import settings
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
        key = 'dashboard-login:' + hashlib.sha256(request.META.get('REMOTE_ADDR', '').encode()).hexdigest()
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
    return JsonResponse({'authenticated': request.user.is_authenticated, 'username': request.user.get_username() if request.user.is_authenticated else '', 'mode': settings.PIPECLOUD_DASHBOARD_ACCESS_MODE})


@require_GET
def status(request):
    return JsonResponse(assistant_status(), json_dumps_params={'ensure_ascii': False})


@require_GET
def csrf_token(request):
    from django.middleware.csrf import get_token
    return JsonResponse({'token': get_token(request)})


@require_GET
def document(request):
    try:
        chunk = KNOWLEDGE.read_section(request.GET.get('document_id', ''), request.GET.get('section_id', ''))
    except KnowledgeError:
        return JsonResponse({'error': '文档章节不存在或不可用。'}, status=404)
    return JsonResponse(chunk.as_tool_payload(), json_dumps_params={'ensure_ascii': False})


@require_GET
def balance(request):
    return JsonResponse(account_balance())


@require_http_methods(['GET', 'PUT'])
def conversations(request):
    owner = owner_key(request)
    if request.method == 'GET':
        history = AssistantConversationHistory.objects.filter(owner=owner).first()
        return JsonResponse({'conversations': history.conversations if history else [], 'storageScope': owner})
    if len(request.body) > 3000000:
        return JsonResponse({'error': '会话记录过大，请删除部分历史。'}, status=413)
    try:
        cleaned = clean_histories(json.loads(request.body))
    except (ValueError, TypeError, UnicodeDecodeError):
        return JsonResponse({'error': '会话内容无效，请检查会话数量与消息格式。'}, status=400)
    AssistantConversationHistory.objects.update_or_create(owner=owner, defaults={'conversations': cleaned})
    return JsonResponse({'saved': True})


@require_POST
def chat(request):
    if len(request.body) > 200000:
        return JsonResponse({'error': '请求过大，请新建对话。'}, status=413)
    try:
        messages, context = validate_payload(json.loads(request.body))
    except (ValueError, UnicodeDecodeError) as error:
        return JsonResponse({'error': str(error) if not isinstance(error, json.JSONDecodeError) else 'JSON 格式无效。'}, status=400)

    project = None
    if context.get('projectId'):
        project = Project.objects.filter(pk=context['projectId']).first()
        if project is None:
            return JsonResponse({'error': '项目不存在，请重新选择项目。'}, status=404)
        from pipecloud.services.rbac import permissions_for
        if 'assistant.use' not in permissions_for(request.user,project):
            return JsonResponse({'error': '没有该项目看板的访问权限，请登录或联系管理员。'}, status=403)

    def events():
        for kind, data in stream_answer(messages, context, project=project, user=request.user):
            yield f'event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n'

    response = StreamingHttpResponse(events(), content_type='text/event-stream; charset=utf-8')
    response['Cache-Control'] = 'no-cache'
    response['X-Accel-Buffering'] = 'no'
    return response
