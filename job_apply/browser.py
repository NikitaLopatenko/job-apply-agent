"""Open a job URL with browser-use vision and return the text on screen."""

from __future__ import annotations

import json
import re
from pathlib import Path

from pydantic import BaseModel, Field

_VISION_EXCLUDES = ["extract", "evaluate", "find_elements", "search"]


class PageRead(BaseModel):
    text: str = Field(description="Job posting and form labels visible on screen")
    needs_login: bool = Field(default=False, description="True when the screen is a login wall")


class JobBrowser:
    def __init__(self, profile_dir: Path, headless: bool = False):
        from browser_use import Browser

        profile_dir.mkdir(parents=True, exist_ok=True)
        # Default Chromium keeps this directory as the real profile.
        # channel="chrome" makes browser-use copy the profile to a temp folder, so logins would not stick.
        self.browser = Browser(
            user_data_dir=str(profile_dir),
            headless=headless,
            keep_alive=True,
            enable_default_extensions=False,
        )
        self._used = False

    def _revive_bus_if_needed(self) -> None:
        """browser-use stops the session bus after each Agent.run when keep_alive is set."""
        if not self._used:
            self._used = True
            return
        from browser_use.browser.session import ResilientEventBus

        self.browser.event_bus = ResilientEventBus()
        self.browser._register_session_event_handlers()

    async def close(self) -> None:
        await self.browser.kill()


async def read_job_page(session: JobBrowser, llm, url: str, *, already_open: bool = False) -> PageRead:
    if already_open:
        task = (
            "The job page is already open. Look at the screen and scroll through it. "
            "Do not navigate away unless the screen is blank. "
            "Do not click Apply, Submit, Send, or Next. Do not type. "
            "Return the job text and every form label you can see. "
            "Set needs_login true only if the screen is asking for a password."
        )
    else:
        task = (
            f"Open this exact URL and read it by looking at the screen: {url}\n"
            "Scroll until you have seen the job description and any application form. "
            "Do not click Apply, Submit, Send, or Next. Do not type into fields. "
            "Do not enter a password. "
            "Return the title, employer, description, and every form label visible on screen. "
            "Set needs_login true if the page is a login wall."
        )
    history = await _run(session, llm, task, PageRead, max_steps=20)
    parsed = coerce(history, PageRead)
    if parsed is None:
        raw = _final_text(history) or ""
        parsed = PageRead(text=raw, needs_login=_looks_like_login(raw))
    if not parsed.text.strip():
        raise RuntimeError("The browser agent returned no page text.")
    return parsed


def _looks_like_login(text: str) -> bool:
    sample = text[:800].lower()
    return "password" in sample and any(word in sample for word in ("sign in", "log in", "login"))


async def _run(session: JobBrowser, llm, task: str, schema, max_steps: int, extend_system_message: str | None = None):
    from browser_use import Agent, Tools

    session._revive_bus_if_needed()
    agent = Agent(
        task=task,
        llm=llm,
        browser=session.browser,
        tools=Tools(exclude_actions=list(_VISION_EXCLUDES)),
        use_vision=True,
        use_judge=False,
        enable_signal_handler=False,
        output_model_schema=schema,
        extend_system_message=extend_system_message,
        max_failures=4,
    )
    return await agent.run(max_steps=max_steps)


def coerce(history, schema):
    try:
        parsed = history.structured_output
    except Exception:
        parsed = None
    if parsed is not None:
        return parsed
    raw = _final_text(history)
    if not raw:
        return None
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        return None
    try:
        return schema.model_validate(json.loads(match.group(0)))
    except Exception:
        return None


def _final_text(history) -> str:
    try:
        return history.final_result() or ""
    except Exception:
        return ""
