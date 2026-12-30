import json

from django.db import transaction
from django.http import JsonResponse, StreamingHttpResponse
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from plugins.assistant.services.assistant import assistant_status, stream_answer, validate_payload, KNOWLEDGE, account_balance
from plugins.assistant.services.document_knowledge import KnowledgeError
from plugins.assistant.services.assistant_history import owner_key, clean_histories
from pipecloud.models import AssistantConversationHistory, Project


@require_GET
def status(request):
    return JsonResponse(assistant_status(), json_dumps_params={'ensure_ascii': False})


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
    expected=request.headers.get('X-Assistant-Owner')
    if expected and expected!=owner:
        return JsonResponse({'error':'账号会话已变化，请重新加载聊天记录。'},status=403)
    if request.method == 'GET':
        history = AssistantConversationHistory.objects.filter(owner=owner).first()
        return JsonResponse({'conversations': history.conversations if history else [], 'storageScope': owner,
                             'revision':history.revision if history else 0})
    if len(request.body) > 3000000:
        return JsonResponse({'error':'会话记录过大，请删除部分历史。'},status=413)
    try:
        body = json.loads(request.body)
        # Legacy clients can initialise an empty history but cannot overwrite a versioned one.
        delta = isinstance(body, dict)
        revision = body.get('revision') if delta else 0
        if type(revision) is not int or (delta and expected != owner): raise ValueError()
        changes = clean_histories(body.get('changes') if delta else body)
        with transaction.atomic():
            history, _ = AssistantConversationHistory.objects.select_for_update().get_or_create(owner=owner)
            if history.revision != revision:
                return JsonResponse({'error':'其他窗口已更新会话，请刷新后再操作。'},status=409)
            if delta:
                order = body.get('order')
                if (not isinstance(order,list) or len(order)>20 or not all(isinstance(i,str) for i in order)
                        or len(set(order))!=len(order)): raise ValueError()
                items = {item['id']:item for item in history.conversations}
                items.update((item['id'],item) for item in changes)
                changes = [items[key] for key in order]
            if len(json.dumps(changes,ensure_ascii=False).encode()) > 3000000:
                return JsonResponse({'error':'会话记录过大，请删除部分历史。'},status=413)
            history.conversations = changes
            history.revision += 1
            history.save(update_fields=['conversations','revision','updated_at'])
        return JsonResponse({'saved':True,'revision':history.revision})
    except (KeyError,ValueError,TypeError,UnicodeDecodeError):
        return JsonResponse({'error':'会话内容无效，请检查会话数量与消息格式。'},status=400)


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
