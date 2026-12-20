"""One job URL: read the page, tailor from the profile, fill, then review. The user clicks submit."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from job_apply.browser import JobBrowser, read_job_page  # noqa: E402
from job_apply.config import ConfigError, load_settings  # noqa: E402
from job_apply.cursor_mode import run_cursor  # noqa: E402
from job_apply.fill import fill_form  # noqa: E402
from job_apply.llm import build_llm  # noqa: E402
from job_apply.profile import load_profile, merge_profile, save_profile  # noqa: E402
from job_apply.resume import profile_from_resume  # noqa: E402
from job_apply.review import review  # noqa: E402
from job_apply.tailor import tailor_profile  # noqa: E402


def _load_env(root: Path) -> None:
    env_path = root / ".env"
    if not env_path.exists():
        return
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(env_path)


def _empty_profile():
    from job_apply.profile import Profile

    return Profile()


def prepare_profile(settings, resume: Path | None):
    if settings.profile_path.exists():
        profile = load_profile(settings.profile_path)
    else:
        profile = _empty_profile()
    if resume is not None:
        parsed = profile_from_resume(resume)
        profile = merge_profile(profile, parsed)
        save_profile(profile, settings.profile_path)
        print(f"Merged resume into {settings.profile_path}")
    if not profile.has_facts():
        example = settings.root / "data" / "candidate_profile.example.json"
        raise SystemExit(
            f"No candidate facts in {settings.profile_path}. "
            f"Copy {example} and fill it in, or pass --resume."
        )
    return profile


async def run_job(url: str, settings, profile) -> None:
    llm = build_llm(settings)
    session = JobBrowser(settings.browser_profile_dir, headless=settings.headless)
    accepted = False
    try:
        print(f"Opening {url}")
        page = await read_job_page(session, llm, url)
        print("\nPage text\n")
        print(page.text[:4000])
        if page.needs_login:
            print("\nThe page looks like a login wall. Log in in the browser window.")
            answer = input("Press Enter to read the page again, or q to stop: ").strip().lower()
            if answer in {"q", "n", "no"}:
                print("Stopped before filling.")
                return
            page = await read_job_page(session, llm, url, already_open=True)
            print("\nPage text\n")
            print(page.text[:4000])

        facts = tailor_profile(profile, page.text)
        print("\nProfile facts for this job\n")
        print(facts[:4000])

        report = await fill_form(session, llm, facts, page.text)
        for _ in range(5):
            decision, edits = review(report.fields, already_submitted=report.submitted)
            if decision == "abort":
                print("Stopped. The browser will close. Nothing was submitted by this script.")
                return
            if decision == "edit":
                report = await fill_form(session, llm, facts, page.text, edits=edits)
                continue
            print("All done — submit manually in the browser window")
            accepted = True
            return
        print("Stopped after several edits. Nothing was submitted by this script.")
    finally:
        if not accepted:
            await session.close()


def main() -> None:
    _load_env(ROOT)
    parser = argparse.ArgumentParser(description="Read one job page, fill from the profile, and review. You click submit.")
    parser.add_argument("job_url", nargs="?", help="https URL of the job application")
    parser.add_argument("--resume", type=Path, help="PDF or DOCX to merge into the profile")
    parser.add_argument("--config", type=Path, help="Path to config.json")
    args = parser.parse_args()

    if args.job_url and not args.job_url.startswith(("http://", "https://")):
        raise SystemExit("job_url must start with http:// or https://")
    if not args.job_url and args.resume is None:
        parser.error("pass a job_url, or --resume to import a resume")

    try:
        settings = load_settings(ROOT, args.config)
        profile = prepare_profile(settings, args.resume)
    except (ConfigError, FileNotFoundError, ValueError, OSError) as exc:
        raise SystemExit(str(exc)) from exc

    if not args.job_url:
        print(f"Profile saved. Name: {profile.name or '(blank)'}. Skills: {len(profile.skills)}.")
        return

    try:
        if settings.provider == "cursor":
            run_cursor(args.job_url, settings, profile)
        else:
            asyncio.run(run_job(args.job_url, settings, profile))
    except (ConfigError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
