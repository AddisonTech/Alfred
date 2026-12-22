"""Check that every memory record in a folder follows the format.

Usage: python scripts/check_memory.py PATH_TO_MEMORY_REPO
"""

import re
import sys
from datetime import date, timedelta
from pathlib import Path

TYPES = {"fact", "preference", "decision", "plan", "goal", "lesson", "inference"}
STATUSES = {"proposed", "confirmed", "disputed", "superseded", "expired"}
REQUIRED = ("type", "status", "created", "source")
INFERENCE_DAYS = 90
HEADING = re.compile(r"^### (\d{4}-\d{2}-\d{2}-[a-z]+-\d{2,}) (.+)$")
FIELD = re.compile(r"^- (\w+): (.+)$")


def records(text):
    found, current = [], None
    for line in text.splitlines():
        heading = HEADING.match(line)
        if heading:
            current = {"id": heading[1], "title": heading[2], "fields": {}}
            found.append(current)
        elif line.startswith("#"):
            current = None
            if line.startswith("### "):
                found.append({"id": None, "title": line[4:], "fields": {}})
        elif current and (field := FIELD.match(line)):
            current["fields"][field[1]] = field[2]
    return found


def is_date(value):
    try:
        return bool(date.fromisoformat(value))
    except ValueError:
        return False


def check(root):
    problems, seen, links = [], {}, []
    files = [p for folder in ("memory", "pending") for p in sorted((root / folder).rglob("*.md"))]
    for path in files:
        where = path.relative_to(root).as_posix()
        for record in records(path.read_text(encoding="utf-8")):
            name, fields = record["id"], record["fields"]
            if not name:
                problems.append(f"{where}: record has no id: {record['title']}")
                continue
            if name in seen:
                problems.append(f"{where}: id {name} is already used in {seen[name]}")
            seen[name] = where
            problems += [f"{where}: {name} is missing {f}" for f in REQUIRED if f not in fields]
            kind, status = fields.get("type"), fields.get("status")
            if status == "confirmed" and "verified" not in fields:
                problems.append(f"{where}: {name} is confirmed with no verified date")
            if kind and kind not in TYPES:
                problems.append(f"{where}: {name} has unknown type {kind}")
            if status and status not in STATUSES:
                problems.append(f"{where}: {name} has unknown status {status}")
            if where.startswith("pending/") and status == "confirmed":
                problems.append(f"{where}: {name} is confirmed but still in pending")
            if where.startswith("memory/") and status == "proposed":
                problems.append(f"{where}: {name} is in permanent memory without approval")
            if kind == "inference" and "review" not in fields:
                problems.append(f"{where}: {name} is an inference with no review date")
            for field in ("created", "verified", "review", "date"):
                if field in fields and not is_date(fields[field]):
                    problems.append(f"{where}: {name} has a bad {field} date")
            checked = [fields[f] for f in ("created", "verified") if is_date(fields.get(f, ""))]
            if kind == "inference" and checked and is_date(fields.get("review", "")):
                last = max(map(date.fromisoformat, checked)) + timedelta(days=INFERENCE_DAYS)
                if date.fromisoformat(fields["review"]) > last:
                    problems.append(f"{where}: {name} is an inference with a review date past {INFERENCE_DAYS} days")
            if "supersedes" in fields:
                links.append((where, name, fields["supersedes"]))
    problems += [f"{w}: {n} supersedes {t}, which does not exist" for w, n, t in links if t not in seen]
    return len(seen), problems


def main():
    if len(sys.argv) != 2 or not (Path(sys.argv[1]) / "memory").is_dir():
        print(__doc__)
        return 2
    count, problems = check(Path(sys.argv[1]))
    print("\n".join(problems) or f"{count} records, all good.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
