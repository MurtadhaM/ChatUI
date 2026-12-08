"""LLM provider abstraction with streaming + tool calling.

Providers: azure_openai, openai, anthropic, yuxor, ollama — all via plain HTTP (httpx),
no SDK dependencies. The 'offline' provider is handled by the agent service.
"""
from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import httpx

from ..config import Settings, settings
from ..provider_config import FIELDS, config_lock


class LLMError(RuntimeError):
    pass


class ToolCall:
    def __init__(self, call_id: str, name: str, arguments: str):
        self.id = call_id
        self.name = name
        self.arguments = arguments

    def parsed(self) -> dict:
        try:
            return json.loads(self.arguments or "{}")
        except json.JSONDecodeError:
            return {}


def check_provider_config(provider: str, config: Settings = settings) -> None:
    if provider not in FIELDS:
        raise LLMError(f"Unknown LLM_PROVIDER '{provider}'")
    missing = [key.upper() for key in FIELDS[provider] if not getattr(config, key).strip()]
    if missing:
        raise LLMError(f"Set {', '.join(missing)} in Settings.")


def stream_chat(messages: list[dict], tools: list[dict] | None) -> Iterator[dict]:
    """Yield {'text': str} deltas and finally {'tool_calls': [ToolCall]} if any."""
    with config_lock:
        config = settings.model_copy()
    provider = (config.llm_provider or "offline").strip().lower()
    check_provider_config(provider, config)
    if provider == "offline":
        raise LLMError("The 'offline' provider has no LLM behind it.")
    if provider == "azure_openai":
        url = (
            f"{config.azure_openai_endpoint.rstrip('/')}/openai/deployments/"
            f"{config.azure_openai_deployment}/chat/completions"
            f"?api-version={config.azure_openai_api_version}"
        )
        headers = {"api-key": config.azure_openai_api_key}
        payload: dict[str, Any] = {
            "messages": _openai_messages(messages),
            "stream": True,
            "temperature": config.llm_temperature,
        }
        if tools:
            payload["tools"] = tools
        return _stream_openai_sse(url, headers, payload)
    if provider == "openai":
        url = f"{config.openai_base_url.rstrip('/')}/chat/completions"
        headers = {"Authorization": f"Bearer {config.openai_api_key}"}
        payload = {
            "model": config.openai_model,
            "messages": _openai_messages(messages),
            "stream": True,
            "temperature": config.llm_temperature,
        }
        if tools:
            payload["tools"] = tools
        return _stream_openai_sse(url, headers, payload)
    if provider == "ollama":
        url = f"{config.ollama_base_url.rstrip('/')}/api/chat"
        payload = {
            "model": config.ollama_model,
            "messages": _ollama_messages(messages),
            "stream": True,
            "options": {"temperature": config.llm_temperature},
        }
        if tools:
            payload["tools"] = tools
        return _stream_ollama(url, payload)
    if provider == "anthropic":
        return _stream_anthropic(messages, tools, "https://api.anthropic.com/v1/messages",
                                 config.anthropic_model, {"x-api-key": config.anthropic_api_key})
    if provider == "yuxor":
        return _stream_anthropic(messages, tools, "https://api2.yuxor.tech/v1/messages",
                                 config.yuxor_model, {"Authorization": f"Bearer {config.chatui_yuxor_token}"})
    raise LLMError(f"Unknown LLM_PROVIDER '{provider}'")


# ------------------------------------------------------------- error helper
def _error_body(status: int, text: str) -> str:
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            err = data.get("error")
            msg = err.get("message") if isinstance(err, dict) else (err or data.get("message"))
            if msg:
                return f"LLM API error {status}: {msg}"
    except Exception:  # noqa: BLE001
        pass
    return f"LLM API error {status}: {text[:300]}"


# ------------------------------------------------------ OpenAI-compatible ---
def _openai_messages(messages: list[dict]) -> list[dict]:
    out: list[dict] = []
    for m in messages:
        role = m["role"]
        if role == "tool":
            out.append({"role": "tool", "tool_call_id": m["call_id"], "content": m["content"]})
        elif role == "assistant" and m.get("tool_calls"):
            out.append({
                "role": "assistant",
                "content": m.get("content") or "",
                "tool_calls": [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {"name": tc["name"], "arguments": tc["arguments"]},
                    }
                    for tc in m["tool_calls"]
                ],
            })
        else:
            out.append({"role": role, "content": m.get("content", "")})
    return out


def _stream_openai_sse(url: str, headers: dict, payload: dict) -> Iterator[dict]:
    text_acc = ""
    tool_acc: dict[int, dict] = {}
    with httpx.Client(timeout=300) as client:
        with client.stream("POST", url, headers=headers, json=payload) as resp:
            if resp.status_code >= 400:
                raise LLMError(_error_body(resp.status_code, resp.read().decode("utf-8", "replace")))
            for line in resp.iter_lines():
                if not line or not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    data = json.loads(data_str)
                except json.JSONDecodeError:
                    continue
                choices = data.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                piece = delta.get("content")
                if piece:
                    text_acc += piece
                    yield {"text": piece}
                for tc in delta.get("tool_calls") or []:
                    i = int(tc.get("index", 0))
                    acc = tool_acc.setdefault(i, {"id": "", "name": "", "arguments": ""})
                    if tc.get("id"):
                        acc["id"] = tc["id"]
                    fn = tc.get("function") or {}
                    if fn.get("name"):
                        acc["name"] = fn["name"]
                    if fn.get("arguments"):
                        acc["arguments"] += fn["arguments"]
    if tool_acc:
        yield {
            "tool_calls": [
                ToolCall(v["id"] or f"call_{k}", v["name"], v["arguments"])
                for k, v in sorted(tool_acc.items())
            ]
        }


# ----------------------------------------------------------------- Ollama ---
def _ollama_messages(messages: list[dict]) -> list[dict]:
    out: list[dict] = []
    for m in messages:
        role = m["role"]
        if role == "tool":
            out.append({"role": "tool", "content": m["content"]})
        elif role == "assistant" and m.get("tool_calls"):
            calls = []
            for tc in m["tool_calls"]:
                try:
                    args = json.loads(tc["arguments"] or "{}")
                except json.JSONDecodeError:
                    args = {}
                calls.append({"function": {"name": tc["name"], "arguments": args}})
            out.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": calls})
        else:
            out.append({"role": role, "content": m.get("content", "")})
    return out


def _stream_ollama(url: str, payload: dict) -> Iterator[dict]:
    tool_calls: list[ToolCall] = []
    with httpx.Client(timeout=300) as client:
        with client.stream("POST", url, json=payload) as resp:
            if resp.status_code >= 400:
                raise LLMError(_error_body(resp.status_code, resp.read().decode("utf-8", "replace")))
            for line in resp.iter_lines():
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                msg = data.get("message") or {}
                piece = msg.get("content")
                if piece:
                    yield {"text": piece}
                for i, tc in enumerate(msg.get("tool_calls") or []):
                    fn = tc.get("function") or {}
                    args = fn.get("arguments")
                    args_str = json.dumps(args) if isinstance(args, dict) else str(args or "{}")
                    tool_calls.append(ToolCall(f"call_{i}", fn.get("name", ""), args_str))
                if data.get("done"):
                    break
    if tool_calls:
        yield {"tool_calls": tool_calls}


# --------------------------------------------------------------- Anthropic --
def _anthropic_payload(messages: list[dict], tools: list[dict] | None, model: str) -> dict:
    system = ""
    conv: list[dict] = []
    for m in messages:
        role = m["role"]
        if role == "system":
            system = m.get("content", "")
            continue
        if role == "user":
            conv.append({"role": "user", "content": [{"type": "text", "text": m.get("content", "")}]})
        elif role == "assistant":
            blocks: list[dict] = []
            if m.get("content"):
                blocks.append({"type": "text", "text": m["content"]})
            for tc in m.get("tool_calls") or []:
                try:
                    args = json.loads(tc["arguments"] or "{}")
                except json.JSONDecodeError:
                    args = {}
                blocks.append({"type": "tool_use", "id": tc["id"], "name": tc["name"], "input": args})
            conv.append({"role": "assistant", "content": blocks or [{"type": "text", "text": ""}]})
        elif role == "tool":
            block = {
                "type": "tool_result",
                "tool_use_id": m["call_id"],
                "content": m["content"][:8000],
            }
            if (
                conv
                and conv[-1]["role"] == "user"
                and any(b.get("type") == "tool_result" for b in conv[-1]["content"])
            ):
                conv[-1]["content"].append(block)
            else:
                conv.append({"role": "user", "content": [block]})
    if not conv:
        conv = [{"role": "user", "content": [{"type": "text", "text": "Hello"}]}]
    payload: dict[str, Any] = {
        "model": model,
        "max_tokens": 4096,
        "system": system,
        "messages": conv,
        "stream": True,
        "temperature": settings.llm_temperature,
    }
    if tools:
        payload["tools"] = [
            {
                "name": t["function"]["name"],
                "description": t["function"]["description"],
                "input_schema": t["function"]["parameters"],
            }
            for t in tools
        ]
    return payload


def _stream_anthropic(messages: list[dict], tools: list[dict] | None,
                      url: str, model: str, auth_headers: dict[str, str]) -> Iterator[dict]:
    payload = _anthropic_payload(messages, tools, model)
    headers = {
        **auth_headers,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    tool_blocks: dict[int, dict] = {}
    with httpx.Client(timeout=300) as client:
        with client.stream("POST", url, headers=headers, json=payload) as resp:
            if resp.status_code >= 400:
                raise LLMError(_error_body(resp.status_code, resp.read().decode("utf-8", "replace")))
            for line in resp.iter_lines():
                if not line or not line.startswith("data:"):
                    continue
                try:
                    data = json.loads(line[5:].strip())
                except json.JSONDecodeError:
                    continue
                ev = data.get("type")
                if ev == "content_block_start":
                    block = data.get("content_block") or {}
                    if block.get("type") == "tool_use":
                        tool_blocks[data.get("index", 0)] = {
                            "id": block.get("id", ""),
                            "name": block.get("name", ""),
                            "arguments": "",
                        }
                elif ev == "content_block_delta":
                    delta = data.get("delta") or {}
                    idx = data.get("index", 0)
                    if delta.get("type") == "text_delta":
                        yield {"text": delta.get("text", "")}
                    elif delta.get("type") == "input_json_delta" and idx in tool_blocks:
                        tool_blocks[idx]["arguments"] += delta.get("partial_json", "")
                elif ev == "error":
                    raise LLMError(str(data.get("error")))
    calls = [
        ToolCall(v["id"] or f"call_{i}", v["name"], v["arguments"])
        for i, v in tool_blocks.items()
    ]
    if calls:
        yield {"tool_calls": calls}
