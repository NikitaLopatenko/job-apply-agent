"""Hand a job to the Cursor agent through files. This module calls no model API."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from pydantic import BaseModel, ValidationError

from job_apply.browser import PageRead
from job_apply.fill import FillReport, FilledField, _NO_SUBMIT
from job_apply.profile import Profile
from job_apply.review import review
from job_apply.tailor import tailor_profile


@dataclass
class CursorState:
    url: str
    step: str = "read"
    page_text: str = ""
    needs_login: bool = False
    facts: str = ""
    fields: list[dict] = field(default_factory=list)
    submitted: bool = False
    pending_edits: list[list[str]] = field(default_factory=list)

    def filled_fields(self) -> list[FilledField]:
        return [FilledField.model_validate(item) for item in self.fields]


def handoff_dir(root: Path) -> Path:
    path = root / "data" / "cursor_handoff"
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_state(directory: Path, url: str) -> CursorState:
    path = directory / "state.json"
    if not path.exists():
        return CursorState(url=url)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("url") != url:
        return CursorState(url=url)
    known = {key: data.get(key, getattr(CursorState(url=url), key)) for key in CursorState.__dataclass_fields__}
    known["url"] = url
    return CursorState(**known)


def save_state(directory: Path, state: CursorState) -> None:
    (directory / "state.json").write_text(
        json.dumps(asdict(state), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def clear_state(directory: Path) -> None:
    for name in ("state.json", "task.md", "result.json"):
        path = directory / name
        if path.exists():
            path.unlink()


def render_task(state: CursorState, result_path: Path) -> str:
    rerun = f"python main.py {state.url}"
    if state.step == "read":
        login = ""
        if state.needs_login:
            login = (
                "The last read was a login wall. Ask the user to log in in the open browser, "
                "then read the job page.\n\n"
            )
        return (
            "# job-apply-agent cursor step: read\n\n"
            "Do this step with Cursor's browser tools. This script does not call a model API.\n\n"
            f"{login}"
            f"Open this URL and read the page from what is visible: {state.url}\n\n"
            "Do not click Apply, Submit, Send, or Next. Do not type a password. "
            "If the screen is a login wall, ask the user to log in, then read the job text.\n\n"
            f"Write this JSON to `{result_path}`:\n\n"
            '{"text": "full visible job text and form labels", "needs_login": false}\n\n'
            f"Then run: {rerun}\n"
        )
    if state.step == "fill":
        edits = ""
        if state.pending_edits:
            lines = "\n".join(f"- {label}: {value}" for label, value in state.pending_edits)
            edits = (
                "The form is already filled. Change only these fields and leave the rest as they are:\n"
                f"{lines}\n\n"
            )
        shown = "\n".join(
            f"- {item.get('label', '')}: {item.get('value', '')} [{item.get('state', '')}]"
            for item in state.fields
        )
        current = f"\nFields already reported:\n{shown}\n" if shown else ""
        return (
            "# job-apply-agent cursor step: fill\n\n"
            "Do this step with Cursor's browser tools. This script does not call a model API.\n\n"
            f"The job page is {state.url}. Fill the visible fields from the facts below. "
            "There is no field-name map. Look at the screen.\n"
            "If the facts do not answer a question, leave that field blank. "
            "Do not invent employers, dates, titles, or numbers.\n\n"
            f"{edits}{_NO_SUBMIT}\n"
            f"{current}\n"
            "CANDIDATE FACTS:\n"
            f"{state.facts}\n\n"
            "JOB PAGE TEXT:\n"
            f"{state.page_text}\n\n"
            f"Write this JSON to `{result_path}`:\n\n"
            '{"fields": [{"label": "Email", "value": "a@b.c", "state": "filled"}], "submitted": false}\n\n'
            "state is filled or empty. submitted is true only if the application was actually sent. "
            "Do not click the submit control.\n\n"
            f"Then run: {rerun}\n"
        )
    raise RuntimeError(f"No task is written for step {state.step}")


def publish_task(directory: Path, state: CursorState) -> Path:
    task_path = directory / "task.md"
    result_path = directory / "result.json"
    task_path.write_text(render_task(state, result_path), encoding="utf-8")
    save_state(directory, state)
    return task_path


def take_result(directory: Path, schema: type[BaseModel]):
    path = directory / "result.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object")
    if schema is PageRead and "text" not in data:
        raise ValueError(f"{path} needs a text field for the read step")
    if schema is FillReport and "fields" not in data:
        raise ValueError(f"{path} needs a fields list for the fill step")
    try:
        parsed = schema.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"{path} does not match this step: {exc}") from exc
    path.unlink()
    return parsed


def run_cursor(url: str, settings, profile: Profile, review_fn=review) -> None:
    directory = handoff_dir(settings.root)
    state = load_state(directory, url)

    if state.step == "read":
        page = take_result(directory, PageRead)
        if page is None:
            _wait(directory, state)
        assert isinstance(page, PageRead)
        state.page_text = page.text
        state.needs_login = page.needs_login
        if page.needs_login or not page.text.strip():
            _wait(directory, state)
        state.needs_login = False
        state.facts = tailor_profile(profile, page.text)
        state.step = "fill"
        state.pending_edits = []
        _wait(directory, state)

    if state.step == "fill":
        report = take_result(directory, FillReport)
        if report is None:
            _wait(directory, state)
        assert isinstance(report, FillReport)
        state.fields = [item.model_dump() for item in report.fields]
        state.submitted = report.submitted
        state.pending_edits = []
        save_state(directory, state)
        _review_loop(directory, state, review_fn)
        return

    print("All done — submit manually in the browser window")
    clear_state(directory)


def _review_loop(directory: Path, state: CursorState, review_fn) -> None:
    for _ in range(5):
        decision, edits = review_fn(state.filled_fields(), already_submitted=state.submitted)
        if decision == "abort":
            print("Stopped. Nothing was submitted by this script.")
            clear_state(directory)
            return
        if decision == "edit":
            state.step = "fill"
            state.pending_edits = [[label, value] for label, value in edits]
            _wait(directory, state)
        print("All done — submit manually in the browser window")
        clear_state(directory)
        return
    print("Stopped after several edits. Nothing was submitted by this script.")
    clear_state(directory)


def _wait(directory: Path, state: CursorState) -> None:
    task_path = publish_task(directory, state)
    print(task_path.read_text(encoding="utf-8"))
    print(
        f"Cursor mode is waiting. The task is in {task_path}. "
        f"Write the JSON result to {directory / 'result.json'} and run the same command again. "
        "No model API was called."
    )
    raise SystemExit(2)
