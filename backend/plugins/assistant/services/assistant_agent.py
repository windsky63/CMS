"""Streaming DeepSeek agent loop with bounded local function tools."""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Callable, Iterator, Literal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from plugins.assistant.services.assistant_tools import ASSISTANT_TOOL_DEFINITIONS, AssistantToolError, AssistantToolExecutor


class AssistantAgentError(RuntimeError):
    pass


@dataclass(frozen=True)
class AssistantAgentEvent:
    type: Literal["status", "source", "delta", "reset", "dashboard", "dashboard_preview", "table_preview", "action_plan"]
    payload: dict[str, object]


@dataclass
class PendingToolCall:
    call_id: str = ""
    name: str = ""
    arguments: str = ""


def _request_stream(
    *,
    url: str,
    key: str,
    model: str,
    messages: list[dict[str, object]],
    opener: Callable[..., Any],
    definitions=ASSISTANT_TOOL_DEFINITIONS,
):
    payload = {
        "model": model,
        "messages": messages,
        "tools": list(definitions),
        "tool_choice": "auto",
        "temperature": 0.25,
        "stream": True,
    }
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
        },
        method="POST",
    )
    return opener(request, timeout=60)


def _http_error_message(exc: HTTPError) -> str:
    if exc.code in (401, 403):
        return "AI 服务认证失败，请检查后端密钥配置。"
    return f"AI 服务请求失败（HTTP {exc.code}），请检查余额、模型权限或服务状态。"


def stream_agent_events(
    messages: list[dict[str, object]],
    *,
    url: str,
    key: str,
    model: str,
    tools: AssistantToolExecutor,
    opener: Callable[..., Any] = urlopen,
    max_tool_rounds: int = 6,
) -> Iterator[AssistantAgentEvent]:
    conversation = [dict(message) for message in messages]
    tool_rounds = 0
    emitted_sources: set[tuple[object, ...]] = set()
    output_size = 0
    yield AssistantAgentEvent("status", {"message": "正在分析问题"})

    while True:
        pending: dict[int, PendingToolCall] = {}
        reasoning_parts: list[str] = []
        content_seen = False
        upstream_event_seen = False
        completed = False
        try:
            response_context = _request_stream(
                url=url, key=key, model=model, messages=conversation, opener=opener,
                definitions=getattr(tools, 'definitions', ASSISTANT_TOOL_DEFINITIONS),
            )
            with response_context as response:
                for raw_line in response:
                    try:
                        line = raw_line.decode("utf-8").strip()
                    except UnicodeDecodeError as exc:
                        raise AssistantAgentError("AI 服务返回了无效的流式数据") from exc
                    if not line or line.startswith(":") or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        completed = True
                        break
                    try:
                        upstream = json.loads(data)
                    except json.JSONDecodeError as exc:
                        raise AssistantAgentError("AI 服务返回了无效的流式数据") from exc
                    upstream_event_seen = True
                    if not isinstance(upstream, dict):
                        raise AssistantAgentError("AI 服务返回了无效的流式数据")
                    if upstream.get("error"):
                        raise AssistantAgentError("AI 服务流式响应失败，请检查模型服务状态。")
                    try:
                        delta = upstream["choices"][0].get("delta") or {}
                    except (KeyError, IndexError, TypeError, AttributeError) as exc:
                        raise AssistantAgentError("AI 服务返回了无效的流式数据") from exc
                    if not isinstance(delta, dict):
                        raise AssistantAgentError("AI 服务返回了无效的流式数据")
                    reasoning = delta.get("reasoning_content")
                    if isinstance(reasoning, str):
                        reasoning_parts.append(reasoning)
                        if sum(map(len, reasoning_parts)) > 120000:
                            raise AssistantAgentError("AI 推理响应超过限制")
                    tool_deltas = delta.get("tool_calls") or []
                    content = delta.get("content")
                    if tool_deltas:
                        if not isinstance(tool_deltas, list):
                            raise AssistantAgentError("AI 服务返回了无效的工具调用")
                        for part in tool_deltas:
                            if not isinstance(part, dict) or isinstance(part.get("index"), bool) or not isinstance(part.get("index"), int):
                                raise AssistantAgentError("AI 服务返回了无效的工具调用")
                            call = pending.setdefault(part["index"], PendingToolCall())
                            if isinstance(part.get("id"), str):
                                call.call_id += part["id"]
                            function = part.get("function") or {}
                            if not isinstance(function, dict):
                                raise AssistantAgentError("AI 服务返回了无效的工具调用")
                            if isinstance(function.get("name"), str):
                                call.name += function["name"]
                            if isinstance(function.get("arguments"), str):
                                call.arguments += function["arguments"]
                            if len(pending) > 6 or len(call.arguments) > 16000 or len(call.name) > 100 or len(call.call_id) > 200:
                                raise AssistantAgentError("AI 工具调用超过限制")
                    if isinstance(content, str) and content:
                        if pending:
                            continue
                        content_seen = True
                        output_size += len(content)
                        if output_size > 24000:
                            raise AssistantAgentError("回答过长，请缩小问题范围后重试。")
                        yield AssistantAgentEvent("delta", {"content": content})
        except HTTPError as exc:
            raise AssistantAgentError(_http_error_message(exc)) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise AssistantAgentError("无法连接 AI 服务，请检查接口地址和网络") from exc

        if not completed:
            raise AssistantAgentError("AI 响应中断，请重试。")
        if pending:
            if content_seen:
                yield AssistantAgentEvent("reset", {})
            if tool_rounds >= max(0, max_tool_rounds):
                raise AssistantAgentError("AI 工具调用达到次数上限")
            tool_rounds += 1
            canonical_calls: list[dict[str, object]] = []
            ordered_calls = [pending[index] for index in sorted(pending)]
            for call in ordered_calls:
                if not call.call_id or not call.name or not call.arguments:
                    raise AssistantAgentError("AI 服务返回了不完整的工具调用")
                canonical_calls.append({
                    "id": call.call_id,
                    "type": "function",
                    "function": {"name": call.name, "arguments": call.arguments},
                })
            assistant_message: dict[str, object] = {
                "role": "assistant",
                "content": None,
                "tool_calls": canonical_calls,
            }
            if reasoning_parts:
                assistant_message["reasoning_content"] = "".join(reasoning_parts)
            conversation.append(assistant_message)
            for call, canonical in zip(ordered_calls, canonical_calls, strict=True):
                status = {
                    'search_system_documents': '正在检索系统文档',
                    'get_data_dashboard': '正在读取数据看板配置',
                    'query_dashboard_data': '正在查询项目数据',
                    'save_data_dashboard': '正在生成看板预览',
                    'get_business_tables': '正在读取当前应用表结构和关联字段',
                    'design_business_table': '正在校验并准备建表草稿',
                    'dashboard_read_metrics': '正在读取看板与实际统计',
                    'dashboard_plan_metrics': '正在校验看板配置并生成待确认计划',
                    'dashboard_plan_page': '正在准备看板页面与组件方案',
                }.get(call.name, '正在读取相关文档章节')
                yield AssistantAgentEvent("status", {"message": status})
                try:
                    execution = tools.execute(call.name, call.arguments)
                    tool_content = execution.content
                except AssistantToolError as exc:
                    execution = None
                    tool_content = json.dumps({"error": str(exc)}, ensure_ascii=False)
                conversation.append({
                    "role": "tool",
                    "tool_call_id": canonical["id"],
                    "content": tool_content,
                })
                if execution:
                    if execution.dashboard:
                        yield AssistantAgentEvent('dashboard', execution.dashboard)
                    if execution.proposal:
                        yield AssistantAgentEvent('dashboard_preview', execution.proposal)
                    if getattr(execution, 'table_proposal', None):
                        yield AssistantAgentEvent('table_preview', execution.table_proposal)
                    if getattr(execution,'action_plan',None):
                        yield AssistantAgentEvent('action_plan',execution.action_plan)
                    for source in execution.sources:
                        source_key = (
                            source.get("documentId"), source.get("section"), source.get("startLine"),
                        )
                        if source_key in emitted_sources:
                            continue
                        emitted_sources.add(source_key)
                        yield AssistantAgentEvent("source", dict(source))
            continue

        if content_seen:
            return
        if not upstream_event_seen:
            raise AssistantAgentError("AI 服务返回了空回答")
        raise AssistantAgentError("AI 服务响应中缺少回答内容")
