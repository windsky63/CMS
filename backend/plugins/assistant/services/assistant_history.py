"""Bounded assistant history, isolated by authenticated user or server session."""
import hashlib
import re
from plugins.assistant.services.assistant import KNOWLEDGE, catalog
from plugins.assistant.services.document_knowledge import KnowledgeError


def owner_key(request):
    if request.user.is_authenticated:
        identifier = f'user:{request.user.pk}'
    else:
        if not request.session.session_key:
            request.session.create()
        identifier = f'session:{request.session.session_key}'
    return hashlib.sha256(identifier.encode()).hexdigest()


def clean_histories(value):
    if not isinstance(value, list) or len(value) > 20:
        raise ValueError('最多保存 20 个会话。')
    result, seen = [], set()
    topic_ids = {entry['id'] for entry in catalog()}
    for item in value:
        if not isinstance(item, dict) or not isinstance(item.get('id'), str) or not re.fullmatch(r'[a-zA-Z0-9-]{1,100}', item['id']) or item['id'] in seen:
            raise ValueError('会话标识无效或重复。')
        seen.add(item['id'])
        if not isinstance(item.get('messages'), list):
            raise ValueError('会话消息无效。')
        messages = []
        for message in item['messages'][-100:]:
            if not isinstance(message, dict) or message.get('role') not in {'user', 'assistant'} or not isinstance(message.get('content'), str):
                raise ValueError('会话消息无效。')
            if not isinstance(message.get('references', []), list) or not isinstance(message.get('sources', []), list):
                raise ValueError('会话来源无效。')
            references = []
            for ref in (message.get('references') or [])[:12]:
                if not isinstance(ref, dict):
                    continue
                try:
                    chunk = KNOWLEDGE.read_section(str(ref.get('documentId', '')), str(ref.get('sectionId', '')))
                    references.append({k: v for k, v in chunk.as_tool_payload().items() if k != 'content'})
                except KnowledgeError:
                    continue
            messages.append({
                'role': message['role'], 'content': message['content'][:24000 if message['role'] == 'assistant' else 4000],
                'incomplete': message.get('incomplete') is True, 'references': references,
                'sources': [s for s in (message.get('sources') or []) if isinstance(s, str) and s in topic_ids][:3],
            })
        result.append({'id': item['id'], 'title': str(item.get('title') or '新对话')[:50], 'messages': messages})
    return result
