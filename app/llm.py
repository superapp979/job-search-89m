"""Один вход ко всем ИИ-провайдерам: OpenAI, Claude (Anthropic) и Gemini (Google).

Только стандартная библиотека Python (urllib) — программе не нужны дополнительные пакеты, а запросы ко всем
трём провайдерам устроены одинаково. Провайдер и модель выбираются в мастере первого запуска
(.env: AI_PROVIDER, AI_MODEL; ключ — в переменной провайдера)."""
import base64
import json
import os
import re
import urllib.error
import urllib.request

PROVIDERS = {
    "openai": {
        "name": "OpenAI (ChatGPT)", "env": "OPENAI_API_KEY", "key_hint": "sk-...",
        "key_url": "https://platform.openai.com/api-keys",
        "models": ["gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol"],
    },
    "anthropic": {
        "name": "Claude (Anthropic)", "env": "ANTHROPIC_API_KEY", "key_hint": "sk-ant-...",
        "key_url": "https://console.anthropic.com/settings/keys",
        "models": ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"],
    },
    "gemini": {
        "name": "Gemini (Google)", "env": "GEMINI_API_KEY", "key_hint": "AIza...",
        "key_url": "https://aistudio.google.com/apikey",
        "models": ["gemini-3.5-flash-lite", "gemini-3.8-flash"],
    },
}


# Модели, которые провайдер отключил или убрал из продажи → чем заменить. Старое имя может остаться в .env
# у тех, кто настроил программу раньше: без замены оценка просто остановилась бы (gpt-5-mini отключена в 12.2026).
REPLACED = {
    "gpt-5-mini": "gpt-6-luna", "gpt-5-nano": "gpt-6-luna", "gpt-5": "gpt-6.1-terra",
    "gemini-2.5-flash": "gemini-3.5-flash-lite", "gemini-2.5-pro": "gemini-3.8-flash",
}
# Письма пишет модель посильнее (естественный немецкий), массовые оценки — выбранная дешёвая.
# Если человек сам выбрал сильную модель, письма пишет она же. Своя модель для писем: .env → AI_LETTER_MODEL.
LETTER_UPGRADE = {
    "gpt-6-luna": "gpt-6.1-terra", "claude-haiku-5-5": "claude-sonnet-5-5", "gemini-3.5-flash-lite": "gemini-3.8-flash",
}


class LLMError(Exception):
    pass


def provider():
    p = os.environ.get("AI_PROVIDER", "openai")
    return p if p in PROVIDERS else "openai"


def model():
    p = provider()
    m = os.environ.get("AI_MODEL") or (os.environ.get("OPENAI_MODEL") if p == "openai" else "")
    return REPLACED.get(m, m) or PROVIDERS[p]["models"][0]


def letter_model():
    return os.environ.get("AI_LETTER_MODEL") or LETTER_UPGRADE.get(model(), model())


def api_key(p=None):
    k = os.environ.get(PROVIDERS[p or provider()]["env"], "").strip()
    return "" if not k or k.endswith("...") else k


def has_key():
    return bool(api_key())


def _post(url, body, headers, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise LLMError(f"{PROVIDERS[provider()]['name']} {e.code}: {e.read().decode(errors='replace')[:400]}")
    except urllib.error.URLError as e:
        raise LLMError(f"Нет связи с {PROVIDERS[provider()]['name']}: {e.reason}")


def _json_text(text):
    """Claude не имеет режима «только JSON» без схемы: берём объект от первой «{» до последней «}»."""
    m = re.search(r"\{.*\}", text, re.S)
    return m.group(0) if m else text


def chat(messages, json_mode=True, timeout=180, effort=None, files=(), on_usage=None, p=None, m=None, key=None):
    """messages — [{"role": "system"|"user", "content": str}]; files — [(mime, bytes)] к последнему сообщению
    пользователя (резюме в PDF). Возвращает текст ответа. on_usage(model, usage) — в формате OpenAI."""
    p, m, key = p or provider(), m or model(), key or api_key(p)
    if not key:
        raise LLMError(f"Нет ключа {PROVIDERS[p]['name']}: вставьте его в мастере настройки")
    system = "\n\n".join(x["content"] for x in messages if x["role"] == "system")
    users = [x["content"] for x in messages if x["role"] != "system"]
    user_text = "\n\n".join(users)
    b64 = [(mime, base64.b64encode(data).decode()) for mime, data in files]

    if p == "openai":
        content = [{"type": "file", "file": {"filename": "lebenslauf.pdf", "file_data": f"data:{mime};base64,{d}"}}
                   for mime, d in b64] + [{"type": "text", "text": user_text}]
        msgs = ([{"role": "system", "content": system}] if system else []) + \
               [{"role": "user", "content": content if b64 else user_text}]
        body = {"model": m, "messages": msgs}
        effort = effort or os.environ.get("OPENAI_REASONING", "low")  # без долгих «размышлений» — они самые дорогие
        if effort == "minimal":
            effort = "low"  # новые модели (gpt-6) не знают «minimal»
        if effort and m.startswith(("gpt-5", "gpt-6", "o")):
            body["reasoning_effort"] = effort
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        data = _post("https://api.openai.com/v1/chat/completions", body, {"Authorization": f"Bearer {key}"}, timeout)
        if on_usage and data.get("usage"):
            on_usage(m, data["usage"])
        return data["choices"][0]["message"]["content"]

    if p == "anthropic":
        content = [{"type": "document", "source": {"type": "base64", "media_type": mime, "data": d}}
                   for mime, d in b64] + [{"type": "text", "text": user_text}]
        body = {"model": m, "max_tokens": 16000, "messages": [{"role": "user", "content": content}],
                # оценка вакансий — массовая простая работа: низкое «усилие» дешевле и быстрее
                "output_config": {"effort": "low" if effort in (None, "minimal", "low") else "medium"}}
        if system:  # неизменная часть (резюме + правила) кэшируется: повторные запросы заметно дешевле
            body["system"] = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
        data = _post("https://api.anthropic.com/v1/messages", body,
                     {"x-api-key": key, "anthropic-version": "2026-10-21"}, timeout)
        if data.get("stop_reason") == "refusal":
            raise LLMError("Claude отказался отвечать на этот запрос")
        u = data.get("usage") or {}
        if on_usage:
            cached = u.get("cache_read_input_tokens") or 0
            on_usage(m, {"prompt_tokens": (u.get("input_tokens") or 0) + cached
                         + (u.get("cache_creation_input_tokens") or 0),
                         "prompt_tokens_details": {"cached_tokens": cached},
                         "completion_tokens": u.get("output_tokens") or 0})
        text = "".join(b.get("text", "") for b in data.get("content") or [] if b.get("type") == "text")
        return _json_text(text) if json_mode else text

    # Gemini
    parts = [{"inline_data": {"mime_type": mime, "data": d}} for mime, d in b64] + [{"text": user_text}]
    body = {"contents": [{"role": "user", "parts": parts}]}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    if json_mode:
        body["generationConfig"] = {"responseMimeType": "application/json"}
    data = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent", body,
                 {"x-goog-api-key": key}, timeout)
    u = data.get("usageMetadata") or {}
    if on_usage:
        on_usage(m, {"prompt_tokens": u.get("promptTokenCount") or 0,
                     "prompt_tokens_details": {"cached_tokens": u.get("cachedContentTokenCount") or 0},
                     "completion_tokens": (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0)})
    cands = data.get("candidates") or []
    if not cands:
        raise LLMError(f"Gemini не дал ответа: {json.dumps(data.get('promptFeedback') or data)[:200]}")
    return "".join(x.get("text", "") for x in (cands[0].get("content") or {}).get("parts") or [])


def test_key(p, key, m=None):
    """Короткий проверочный запрос. Возвращает "" при успехе или текст ошибки."""
    try:
        chat([{"role": "user", "content": 'Antworte nur mit JSON: {"ok": true}'}], p=p, key=key,
             m=m or PROVIDERS[p]["models"][0], timeout=60)
        return ""
    except LLMError as e:
        return str(e)[:300]
