"""Fill the fields that are on screen. This step never submits."""

from __future__ import annotations

from pydantic import BaseModel, Field

from job_apply.browser import JobBrowser, _run, coerce, _final_text

_NO_SUBMIT = (
    "Do not click Submit, Apply, Send, Send application, Continue, Next, or any control "
    "that would send the application. Stop when the visible fields are filled. "
    "If you are unsure whether a button submits, do not click it."
)


class FilledField(BaseModel):
    label: str
    value: str = ""
    state: str = Field(description="filled or empty")


class FillReport(BaseModel):
    fields: list[FilledField] = Field(default_factory=list)
    submitted: bool = False


async def fill_form(
    session: JobBrowser,
    llm,
    facts: str,
    page_text: str,
    edits: list[tuple[str, str]] | None = None,
) -> FillReport:
    if edits:
        changes = "\n".join(f"- {label}: {value}" for label, value in edits)
        task = (
            "The form is already on screen. Change only these fields to the values below. "
            "Leave every other field as it is.\n"
            f"{changes}\n\n"
            f"{_NO_SUBMIT}\n"
            "When the edits are done, return every visible field with its current value. "
            "state is filled when the box shows a value, empty when it does not. "
            "submitted is true only if the application was actually sent."
        )
    else:
        task = (
            "A job application form is on screen. Fill the visible fields from the candidate facts. "
            "Look at the screen. There is no list of field names to map. "
            "If the facts do not answer a question, leave that field blank. "
            "Do not invent employers, dates, titles, or numbers.\n\n"
            f"{_NO_SUBMIT}\n"
            "Scroll so you can see fields that start below the fold. "
            "When you stop, return every visible field. "
            "state is filled or empty. submitted is true only if the application was actually sent.\n\n"
            f"JOB PAGE TEXT (what was read earlier):\n{page_text[:8000]}"
        )
    history = await _run(
        session,
        llm,
        task,
        FillReport,
        max_steps=25 if edits else 40,
        extend_system_message=facts,
    )
    parsed = coerce(history, FillReport)
    if parsed is None:
        raw = _final_text(history)
        parsed = FillReport(
            fields=[FilledField(label="(agent report)", value=raw[:2000], state="filled" if raw else "empty")],
            submitted=False,
        )
    return parsed
