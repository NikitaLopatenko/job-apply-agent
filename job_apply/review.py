"""Show filled fields in the terminal and wait for yes, edit, or no."""

from __future__ import annotations

from job_apply.fill import FilledField


def format_fields(fields: list[FilledField]) -> str:
    if not fields:
        return "(no fields reported)"
    lines = []
    for index, field in enumerate(fields, start=1):
        shown = field.value.strip() if field.value.strip() else "(empty)"
        lines.append(f"{index}. {field.label}: {shown}  [{field.state}]")
    return "\n".join(lines)


def parse_choice(text: str) -> str | None:
    word = text.strip().lower()
    if word in {"y", "yes", "да"}:
        return "accept"
    if word in {"e", "edit"}:
        return "edit"
    if word in {"n", "no", "q", "нет"}:
        return "abort"
    return None


def parse_edit_line(line: str, fields: list[FilledField]) -> tuple[str, str] | None:
    if ":" not in line:
        return None
    left, right = line.split(":", 1)
    label = left.strip()
    value = right.strip()
    if not label:
        return None
    if label.isdigit():
        index = int(label)
        if index < 1 or index > len(fields):
            return None
        label = fields[index - 1].label
    return label, value


def review(fields: list[FilledField], *, already_submitted: bool) -> tuple[str, list[tuple[str, str]]]:
    print("\nFilled fields\n")
    print(format_fields(fields))
    if already_submitted:
        print(
            "\nThe form was already sent from the browser. "
            "This run will not click anything."
        )
        input("Press Enter to close. ")
        return "abort", []
    while True:
        choice = parse_choice(input("\nAccept these fields? [y]es / [e]dit / [n]o: "))
        if choice == "accept":
            return "accept", []
        if choice == "abort":
            return "abort", []
        if choice == "edit":
            print("One change per line, as Label: value or 2: value. Empty line when done.")
            edits: list[tuple[str, str]] = []
            while True:
                line = input("> ")
                if not line.strip():
                    break
                parsed = parse_edit_line(line, fields)
                if parsed is None:
                    print("Use Label: value, or the field number from the list.")
                    continue
                edits.append(parsed)
            if edits:
                return "edit", edits
            print("No changes entered.")
            continue
        print("Type y, e, or n.")
