"""Turn a PDF or DOCX resume into profile fields. Unparsed text is kept in notes."""

from __future__ import annotations

import re
from pathlib import Path

from job_apply.profile import Education, Experience, Profile

_EMAIL = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)
_PHONE = re.compile(r"(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}")
_URL = re.compile(r"https?://[^\s)>]+", re.IGNORECASE)
_HEADER = {
    "education": "education",
    "academic background": "education",
    "experience": "experience",
    "work experience": "experience",
    "professional experience": "experience",
    "employment": "experience",
    "skills": "skills",
    "technical skills": "skills",
    "summary": "notes",
    "profile": "notes",
    "objective": "notes",
}


def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _pdf_text(path)
    if suffix == ".docx":
        return _docx_text(path)
    raise ValueError(f"Resume must be a .pdf or .docx file, got {path.name}")


def _pdf_text(path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    parts = [(page.extract_text() or "") for page in reader.pages]
    text = "\n".join(parts).strip()
    if not text:
        raise ValueError(
            f"{path.name} has no text layer. This parser does not read a scanned page. "
            "Paste the resume into profile notes, or export a text PDF."
        )
    return text


def _docx_text(path: Path) -> str:
    from docx import Document

    document = Document(str(path))
    lines = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                lines.append(" | ".join(cells))
    text = "\n".join(lines).strip()
    if not text:
        raise ValueError(f"{path.name} has no text.")
    return text


def profile_from_resume_text(text: str) -> Profile:
    lines = [line.strip() for line in text.splitlines()]
    email = _EMAIL.search(text)
    phone = _PHONE.search(text)
    links = []
    for match in _URL.finditer(text):
        url = match.group(0).rstrip(".,;")
        if url not in links:
            links.append(url)

    sections: dict[str, list[str]] = {"preamble": []}
    current = "preamble"
    for line in lines:
        key = _HEADER.get(re.sub(r"[^a-z ]", "", line.lower()).strip())
        if key and len(line) < 40:
            current = key
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)

    preamble = [line for line in sections.get("preamble", []) if line]
    name = ""
    for line in preamble:
        if email and email.group(0) in line:
            continue
        if phone and phone.group(0) in line:
            continue
        if line.startswith("http"):
            continue
        if 1 <= len(line.split()) <= 6:
            name = line
            break

    skills = _skills(sections.get("skills", []))
    education = _education(sections.get("education", []))
    experience = _experience(sections.get("experience", []))
    notes = text.strip()
    return Profile(
        name=name,
        email=email.group(0) if email else "",
        phone=phone.group(0) if phone else "",
        links=links,
        education=education,
        experience=experience,
        skills=skills,
        notes=notes,
    )


def profile_from_resume(path: Path) -> Profile:
    return profile_from_resume_text(extract_text(path))


def _skills(lines: list[str]) -> list[str]:
    found: list[str] = []
    for line in lines:
        chunks = re.split(r"[,;•|·]", line)
        if len(chunks) == 1:
            chunks = [line]
        for chunk in chunks:
            skill = chunk.strip(" -*\t")
            if not skill or len(skill) > 40:
                continue
            if skill.lower() not in {item.lower() for item in found}:
                found.append(skill)
    return found


def _education(lines: list[str]) -> list[Education]:
    rows: list[Education] = []
    bucket: list[str] = []
    for line in lines + [""]:
        if line:
            bucket.append(line)
            continue
        if not bucket:
            continue
        degree = bucket[0]
        school = bucket[1] if len(bucket) > 1 else ""
        dates = ""
        for part in bucket:
            if re.search(r"\d{4}", part):
                dates = part
                break
        details = "\n".join(bucket[2:]).strip()
        rows.append(Education(school=school, degree=degree, dates=dates, details=details))
        bucket = []
    if not rows and lines:
        rows.append(Education(degree="\n".join(lines)))
    return rows


def _experience(lines: list[str]) -> list[Experience]:
    blocks: list[list[str]] = []
    bucket: list[str] = []
    for line in lines + [""]:
        if line:
            bucket.append(line)
            continue
        if bucket:
            blocks.append(bucket)
            bucket = []
    rows: list[Experience] = []
    for block in blocks:
        title, company = _title_company(block[0])
        dates = ""
        rest = block[1:]
        if rest and re.search(r"\d{4}", rest[0]) and len(rest[0]) < 40:
            dates = rest[0]
            rest = rest[1:]
        rows.append(Experience(company=company, title=title, dates=dates, details="\n".join(rest).strip()))
    if not rows and lines:
        rows.append(Experience(details="\n".join(lines)))
    return rows


def _title_company(line: str) -> tuple[str, str]:
    for separator in (" at ", " @ ", " — ", " – ", " | ", " - "):
        if separator in line:
            left, right = line.split(separator, 1)
            return left.strip(), right.strip()
    return line.strip(), ""
