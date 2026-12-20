"""Build the browser-use chat model from settings. No key is hardcoded.

browser-use 0.13.14 Agent(task, llm) requires an object that matches
BaseChatModel: model, provider, name, and async ainvoke(messages, output_format).
ChatOpenAI accepts a local OpenAI-compatible base_url. ChatOllama talks to a
local Ollama server. A custom class can implement that protocol, and Agent
would call ainvoke on every browser step. Passing llm=None does not skip the
model: Agent builds ChatBrowserUse, which needs BROWSER_USE_API_KEY.

provider "cursor" does not use that path. The script writes a task file and
the Cursor agent does the browser steps with Cursor's own model.
"""

from __future__ import annotations

from job_apply.config import ConfigError, Settings, require_model


def build_llm(settings: Settings):
    if settings.provider == "cursor":
        raise ConfigError(
            "provider cursor does not call a model API. "
            "Follow data/cursor_handoff/task.md, write data/cursor_handoff/result.json, "
            "and run python main.py <job_url> again."
        )
    require_model(settings)
    if settings.provider == "ollama":
        from browser_use import ChatOllama

        host = settings.base_url or None
        return ChatOllama(model=settings.model, host=host)
    if settings.provider == "anthropic":
        from browser_use import ChatAnthropic

        kwargs = {"model": settings.model, "api_key": settings.api_key}
        if settings.base_url:
            kwargs["base_url"] = settings.base_url
        return ChatAnthropic(**kwargs)
    if settings.provider == "openai":
        from browser_use import ChatOpenAI

        kwargs = {"model": settings.model}
        if settings.base_url:
            kwargs["base_url"] = settings.base_url
            kwargs["api_key"] = settings.api_key or "not-needed"
            kwargs["dont_force_structured_output"] = True
            kwargs["add_schema_to_system_prompt"] = True
        elif settings.api_key:
            kwargs["api_key"] = settings.api_key
        return ChatOpenAI(**kwargs)
    raise ConfigError(f"Unknown provider {settings.provider}")
