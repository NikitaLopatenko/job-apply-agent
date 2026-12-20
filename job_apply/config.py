"""Load paths and LLM settings from config.json, then from the environment."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path


class ConfigError(RuntimeError):
    pass


@dataclass
class Settings:
    provider: str
    model: str
    base_url: str
    api_key: str
    profile_path: Path
    browser_profile_dir: Path
    headless: bool
    root: Path


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must contain a JSON object")
    return data


def load_settings(root: Path, config_path: Path | None = None) -> Settings:
    path = config_path or (root / "config.json")
    file_data: dict = {}
    llm: dict = {}
    if path.exists():
        file_data = _read_json(path)
        raw_llm = file_data.get("llm") or {}
        if not isinstance(raw_llm, dict):
            raise ConfigError(f"{path}: llm must be an object")
        llm = raw_llm

    provider = os.environ.get("JOB_APPLY_LLM_PROVIDER") or str(llm.get("provider") or "openai")
    provider = provider.strip().lower()
    model = os.environ.get("JOB_APPLY_LLM_MODEL") or str(llm.get("model") or "")
    base_url = os.environ.get("JOB_APPLY_LLM_BASE_URL") or str(llm.get("base_url") or "")
    key_env = os.environ.get("JOB_APPLY_LLM_API_KEY_ENV") or str(llm.get("api_key_env") or "")
    api_key = os.environ.get("JOB_APPLY_LLM_API_KEY") or ""
    if not api_key and key_env:
        api_key = os.environ.get(key_env, "")
    if not api_key and provider == "openai":
        api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key and provider == "anthropic":
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")

    profile_raw = os.environ.get("JOB_APPLY_PROFILE") or str(
        file_data.get("profile_path") or "data/candidate_profile.json"
    )
    browser_raw = os.environ.get("JOB_APPLY_BROWSER_PROFILE") or str(
        file_data.get("browser_profile_dir") or "data/browser_profile"
    )
    headless_raw = os.environ.get("JOB_APPLY_HEADLESS")
    if headless_raw is None:
        headless = bool(file_data.get("headless", False))
    else:
        headless = headless_raw.strip().lower() in {"1", "true", "yes"}

    profile_path = Path(profile_raw)
    browser_dir = Path(browser_raw)
    if not profile_path.is_absolute():
        profile_path = root / profile_path
    if not browser_dir.is_absolute():
        browser_dir = root / browser_dir

    return Settings(
        provider=provider,
        model=model.strip(),
        base_url=base_url.strip(),
        api_key=api_key.strip(),
        profile_path=profile_path,
        browser_profile_dir=browser_dir,
        headless=headless,
        root=root,
    )


def require_model(settings: Settings) -> None:
    if settings.provider == "cursor":
        return
    if settings.provider not in {"openai", "ollama", "anthropic"}:
        raise ConfigError(
            "llm.provider must be cursor, openai, ollama, or anthropic. "
            "openai also accepts any OpenAI-compatible base_url."
        )
    if not settings.model:
        raise ConfigError(
            "No model is set. Copy config.example.json to config.json and set llm.model, "
            "or export JOB_APPLY_LLM_MODEL.\n"
            "browser-use needs its own model endpoint. The model in this Cursor chat "
            "is not passed into the process. Ollama needs no API key. "
            "An OpenAI-compatible proxy can be set with JOB_APPLY_LLM_BASE_URL."
        )
    if settings.provider == "anthropic" and not settings.api_key:
        raise ConfigError("Anthropic needs ANTHROPIC_API_KEY or JOB_APPLY_LLM_API_KEY.")
    if settings.provider == "openai" and not settings.base_url and not settings.api_key:
        raise ConfigError(
            "OpenAI needs OPENAI_API_KEY, or set llm.base_url to an OpenAI-compatible "
            "server that does not require a key."
        )
