"""Read-only help retrieval and an optional OpenAI-compatible streaming gateway."""
import json
import re
import unicodedata
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, HTTPRedirectHandler, build_opener
from urllib.parse import urlparse

from django.conf import settings
from django.utils import timezone
from plugins.assistant.services.document_knowledge import DocumentKnowledge, KnowledgeError
from plugins.assistant.services.assistant_tools import AssistantToolExecutor
from plugins.assistant.services.assistant_agent import AssistantAgentError, stream_agent_events


CATALOG = settings.BASE_DIR.parent / 'docs' / 'help' / 'catalog.json'
KNOWLEDGE = DocumentKnowledge(CATALOG.parents[2])


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never forward a server credential to a URL supplied by a redirect.
        return None


def open_model_stream(request, timeout):
    return build_opener(_NoRedirect()).open(request, timeout=timeout)


def catalog():
    return json.loads(CATALOG.read_text(encoding='utf-8'))


def tokens(value):
    normalized = unicodedata.normalize('NFKC', value).lower()
    words = re.findall(r'[a-z0-9]+|[\u4e00-\u9fff]+', normalized)
    return {token for word in words for token in
            ([word] if not re.search(r'[\u4e00-\u9fff]', word) else
             ([word] if len(word) == 1 else [word[i:i + 2] for i in range(len(word) - 1)]))}


def retrieve(query):
    query_tokens = tokens(query)
    results = []
    for entry in catalog():
        heading = entry['title'] + ' ' + entry['keywords']
        body = ' '.join(step['text'] for step in entry['steps'])
        score = len(query_tokens & tokens(heading)) * 3 + len(query_tokens & tokens(body))
        if score:
            results.append((score, entry))
    return [entry for _, entry in sorted(results, key=lambda item: -item[0])[:3]]


def validate_payload(payload):
    if not isinstance(payload, dict):
        raise ValueError('请求必须是 JSON 对象。')
    messages = payload.get('messages')
    if not isinstance(messages, list) or not 1 <= len(messages) <= 30:
        raise ValueError('请提供 1 至 30 条对话消息。')
    cleaned = []
    for message in messages:
        if not isinstance(message, dict) or message.get('role') not in {'user', 'assistant'}:
            raise ValueError('对话角色无效。')
        content = message.get('content')
        if not isinstance(content, str) or not content.strip() or len(content) > 4000:
            raise ValueError('每条消息须为 1 至 4000 个字符。')
        cleaned.append({'role': message['role'], 'content': content.strip()})
    if cleaned[-1]['role'] != 'user' or sum(len(m['content']) for m in cleaned) > 40000:
        raise ValueError('请缩短对话，并以用户问题结束。')
    context = payload.get('context', {})
    if not isinstance(context, dict):
        raise ValueError('界面上下文无效。')
    # Project binding is validated separately and resolved by the chat view.
    route = context.get('route', '')
    if not isinstance(route, str):
        raise ValueError('页面路径无效。')
    safe_route = route if re.fullmatch(r'/(?:home|dashboard|tables|apps/\d+(?:/design)?|pipecloud(?:/[a-zA-Z0-9_/-]+)?|settings|files/(?:parser|export)|spool-check|factory|prefab/[a-zA-Z-]+|plans/[a-z-]+|libraries/[a-z-]+)', route) else ''
    safe_context = {'route': safe_route, 'hasProject': context.get('hasProject') is True}
    if 'projectId' in context and context['projectId'] is not None:
        project_id = context['projectId']
        if isinstance(project_id, bool) or not isinstance(project_id, int) or project_id <= 0:
            raise ValueError('项目标识无效。')
        safe_context['projectId'] = project_id
    return cleaned, safe_context


def assistant_status():
    configured = bool(settings.PIPECLOUD_AI_API_KEY)
    return {'configured': configured, 'mode': 'ai' if configured else 'local',
            'model': settings.PIPECLOUD_AI_MODEL if configured else '',
            'knowledge': KNOWLEDGE.status(),
            'message': 'AI 已配置' if configured else '本地指南模式：配置后端 AI 密钥后可启用智能问答。'}


def source(entry):
    return {'id': entry['id'], 'title': entry['title'], 'route': entry['route']}


SYSTEM_PROMPT = """你是通用CMS框架助手。使用清楚准确的中文。仅通过提供的工具检索获准文档、读取业务表定义或生成建表草稿。不得声称已执行未执行的操作，不得编造业务数据。建表草稿必须由用户预览确认后应用。没有适用工具时明确说明能力边界。"""


def stream_answer(messages, context, project=None, user=None):
    try:
        if not settings.PIPECLOUD_AI_API_KEY:
            yield 'status', {'message': '正在检索系统文档'}
            query = messages[-1]['content']
            chunks = KNOWLEDGE.search(query)
            if not chunks:
                topic = next((e for e in catalog() if e['route'] == context.get('route')), None)
                if topic:
                    chunks = KNOWLEDGE.search(topic['title'])
            for chunk in chunks:
                payload = chunk.as_tool_payload()
                yield 'source', {k: v for k, v in payload.items() if k != 'content'}
            # Keep old tutorial references compatible with existing local histories.
            yield 'sources', {'sources': [source(e) for e in retrieve(query)]}
            content = '当前为本地指南模式。以下为系统文档摘录：\n\n'
            content += '\n\n'.join(f'### {c.section}\n\n{c.content}' for c in chunks) if chunks else '未找到足够依据，请补充页面名称、操作或错误信息。'
            yield 'delta', {'content': content}
        else:
            endpoint = urlparse(settings.PIPECLOUD_AI_API_URL)
            if endpoint.scheme not in {'http', 'https'} or not endpoint.hostname or endpoint.username or endpoint.password:
                raise AssistantAgentError('AI 接口地址无效')
            if not KNOWLEDGE.status()['configured']:
                raise KnowledgeError('知识库不可用')
            draft = None
            public_context = {key: value for key, value in context.items() if key != 'dashboardDraftToken'}
            instruction = SYSTEM_PROMPT + '\n当前日期：' + timezone.localdate().isoformat() + '\n界面上下文：' + json.dumps(public_context, ensure_ascii=False)
            for event in stream_agent_events(
                [{'role': 'system', 'content': instruction}] + messages,
                url=settings.PIPECLOUD_AI_API_URL, key=settings.PIPECLOUD_AI_API_KEY,
                model=settings.PIPECLOUD_AI_MODEL, tools=AssistantToolExecutor(KNOWLEDGE, project=project, user=user, draft=draft),
                max_tool_rounds=5,
                opener=open_model_stream,
            ):
                yield event.type, event.payload
        yield 'done', {}
    except KnowledgeError:
        yield 'error', {'message': '系统文档不可用，请检查知识清单及部署文件。'}
    except AssistantAgentError as error:
        yield 'error', {'message': str(error)}


def account_balance():
    parsed = urlparse(settings.PIPECLOUD_AI_API_URL)
    if not settings.PIPECLOUD_AI_API_KEY:
        return {'status': 'unconfigured', 'balances': []}
    if parsed.scheme != 'https' or parsed.hostname != 'api.deepseek.com' or parsed.port not in (None, 443):
        return {'status': 'unsupported', 'balances': []}
    request = Request('https://api.deepseek.com/user/balance', headers={
        'Authorization': f'Bearer {settings.PIPECLOUD_AI_API_KEY}', 'Accept': 'application/json',
    })
    try:
        with open_model_stream(request, timeout=8) as response:
            payload = json.loads(response.read(64000))
        return {'status': 'available', 'isAvailable': payload.get('is_available') is True,
                'balances': [{key: str(item.get(field, ''))[:50] for key, field in
                              [('currency', 'currency'), ('totalBalance', 'total_balance'),
                               ('grantedBalance', 'granted_balance'), ('toppedUpBalance', 'topped_up_balance')]}
                             for item in payload.get('balance_infos', [])[:5] if isinstance(item, dict)]}
    except (ValueError, TypeError, AttributeError, OSError):
        return {'status': 'unavailable', 'balances': []}


