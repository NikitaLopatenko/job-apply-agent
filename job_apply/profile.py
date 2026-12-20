"""Candidate profile stored as JSON. Facts come from this file or a parsed resume."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Education:
    school: str = ""
    degree: str = ""
    dates: str = ""
    details: str = ""


@dataclass
class Experience:
    company: str = ""
    title: str = ""
    dates: str = ""
    details: str = ""


@dataclass
class Profile:
    name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    links: list[str] = field(default_factory=list)
    education: list[Education] = field(default_factory=list)
    experience: list[Experience] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    notes: str = ""

    def has_facts(self) -> bool:
        return bool(
            self.name.strip()
            or self.email.strip()
            or self.phone.strip()
            or self.skills
            or self.experience
            or self.education
            or self.notes.strip()
            or self.links
        )


def _as_dict_list(value, cls):
    if not isinstance(value, list):
        return []
    rows = []
    for item in value:
        if isinstance(item, cls):
            rows.append(item)
        elif isinstance(item, dict):
            fields = {key: str(item.get(key) or "") for key in cls.__dataclass_fields__}
            if any(fields.values()):
                rows.append(cls(**fields))
    return rows


def profile_from_dict(data: dict) -> Profile:
    links = [str(item).strip() for item in data.get("links") or [] if str(item).strip()]
    skills = [str(item).strip() for item in data.get("skills") or [] if str(item).strip()]
    return Profile(
        name=str(data.get("name") or "").strip(),
        email=str(data.get("email") or "").strip(),
        phone=str(data.get("phone") or "").strip(),
        location=str(data.get("location") or "").strip(),
        links=links,
        education=_as_dict_list(data.get("education") or [], Education),
        experience=_as_dict_list(data.get("experience") or [], Experience),
        skills=skills,
        notes=str(data.get("notes") or "").strip(),
    )


def load_profile(path: Path) -> Profile:
    if not path.exists():
        raise FileNotFoundError(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return profile_from_dict(data)


def save_profile(profile: Profile, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = asdict(profile)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _same_edu(a: Education, b: Education) -> bool:
    return (a.school.lower(), a.degree.lower(), a.dates.lower()) == (
        b.school.lower(),
        b.degree.lower(),
        b.dates.lower(),
    )


def _same_job(a: Experience, b: Experience) -> bool:
    return (a.company.lower(), a.title.lower(), a.dates.lower()) == (
        b.company.lower(),
        b.title.lower(),
        b.dates.lower(),
    )


def merge_profile(base: Profile, incoming: Profile) -> Profile:
    """Fill empty contact fields. Append education, jobs, skills, and links that are new."""
    if not base.name and incoming.name:
        base.name = incoming.name
    if not base.email and incoming.email:
        base.email = incoming.email
    if not base.phone and incoming.phone:
        base.phone = incoming.phone
    if not base.location and incoming.location:
        base.location = incoming.location
    for link in incoming.links:
        if link not in base.links:
            base.links.append(link)
    for skill in incoming.skills:
        if skill.lower() not in {item.lower() for item in base.skills}:
            base.skills.append(skill)
    for edu in incoming.education:
        if not any(_same_edu(edu, existing) for existing in base.education):
            base.education.append(edu)
    for job in incoming.experience:
        if not any(_same_job(job, existing) for existing in base.experience):
            base.experience.append(job)
    if incoming.notes and incoming.notes not in base.notes:
        base.notes = (base.notes + "\n\n" + incoming.notes).strip()
    return base
