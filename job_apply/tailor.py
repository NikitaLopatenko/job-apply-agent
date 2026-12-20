"""Choose profile facts that match the job text. Every line is copied from the profile."""

from __future__ import annotations

import re

from job_apply.profile import Profile


def _mentioned(skill: str, page_text: str) -> bool:
    if not skill.strip():
        return False
    pattern = r"(?<!\w)" + re.escape(skill.strip()) + r"(?!\w)"
    return re.search(pattern, page_text, flags=re.IGNORECASE) is not None


def tailor_profile(profile: Profile, page_text: str) -> str:
    """Build the fact sheet the filler is allowed to use.

    Skills that appear in the job text are listed first. Nothing is invented.
    """
    matched = [skill for skill in profile.skills if _mentioned(skill, page_text)]
    rest = [skill for skill in profile.skills if skill not in matched]
    lines = [
        "CANDIDATE FACTS. Use only these. If a form question is not answered here, leave that field blank.",
        "Do not invent employers, dates, titles, or numbers.",
        f"Name: {profile.name or '(not in profile)'}",
        f"Email: {profile.email or '(not in profile)'}",
        f"Phone: {profile.phone or '(not in profile)'}",
        f"Location: {profile.location or '(not in profile)'}",
    ]
    if profile.links:
        lines.append("Links:")
        lines.extend(f"- {link}" for link in profile.links)
    lines.append("Skills matched to this job: " + (", ".join(matched) if matched else "(none)"))
    if rest:
        lines.append("Other skills: " + ", ".join(rest))
    if profile.education:
        lines.append("Education:")
        for item in profile.education:
            bits = [item.degree, item.school, item.dates]
            lines.append("- " + " | ".join(bit for bit in bits if bit))
            if item.details:
                lines.append(f"  {item.details}")
    if profile.experience:
        lines.append("Experience:")
        for item in profile.experience:
            header = " | ".join(bit for bit in (item.title, item.company, item.dates) if bit)
            lines.append(f"- {header or '(entry)'}")
            if item.details:
                lines.append(f"  {item.details}")
    if profile.notes:
        lines.append("Resume text (source material, do not add facts that are not in it):")
        lines.append(profile.notes.strip())
    return "\n".join(lines)
