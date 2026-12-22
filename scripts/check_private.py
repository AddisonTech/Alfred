"""Stop personal information from landing in this public repo.

Runs three ways, one for each hook in .githooks:
  no arguments      every file as it would be committed
  --message FILE    the commit message
  --push            every commit about to leave this machine, read from stdin,
                    including files that were added and later deleted

It looks for:
  1. folders that belong in the private memory repo
  2. emails, phone numbers, street addresses and keys
  3. any term in a private list that lives outside this repo

The private list is one term per line. It is read from ALFRED_PRIVATE_TERMS,
or from every private_terms*.txt file in a Continuum folder beside this one.
The list itself is never copied here, and a match is reported without printing it.

Exit code 0 means clean. Exit code 1 means stop.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

PRIVATE_FOLDERS = ("memory", "daily", "pending", "agents")
PATTERNS = {
    "email address": re.compile(r"[\w.+-]+@(?!example\.(?:com|org)\b)[\w-]+\.[\w.-]+"),
    "phone number": re.compile(r"(?<!\d)(?:\+1[ .-]?)?\(?[2-9]\d{2}\)?[ .-]\d{3}[ .-]\d{4}(?!\d)"),
    "street address": re.compile(
        r"\b\d{1,6} (?:[A-Z][\w']+ ){1,4}(?:Rd|Road|St|Street|Ave|Avenue|Dr|Drive|Ln|Lane|Blvd|Ct|Court|Hwy)\b"
    ),
    "key or token": re.compile(r"\b(?:sk-[\w-]{16,}|gh[pousr]_\w{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16})"),
}


def private_terms(root):
    named = os.environ.get("ALFRED_PRIVATE_TERMS")
    if named:
        places = [Path(named)]
        if not places[0].is_file():
            raise SystemExit("ALFRED_PRIVATE_TERMS names a file that is not there. Stopping.")
    else:
        places = sorted({p.resolve() for name in ("Continuum", "continuum")
                         for p in (root.parent / name).glob("private_terms*.txt")})
    if not places:
        return None
    lines = [line.strip() for p in places for line in p.read_text(encoding="utf-8").splitlines()]
    return [line for line in lines if line and not line.startswith("#")]


def problems_in(path, text, terms=()):
    found = []
    if path.split("/")[0].lower() in PRIVATE_FOLDERS:
        found.append(f"{path}: this folder belongs in the private memory repo")
    for number, line in enumerate(text.splitlines(), 1):
        for label, pattern in PATTERNS.items():
            if pattern.search(line):
                found.append(f"{path}:{number}: looks like a {label}")
        for term in terms:
            if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", line, re.IGNORECASE):
                found.append(f"{path}:{number}: matches a term on the private list")
    return found


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True).stdout


def blob_problems(root, ref, path, terms):
    text = git(root, "show", f"{ref}:{path}").decode("utf-8", errors="replace")
    found = problems_in(path, text, terms)
    return found + [p for p in problems_in(path, path, terms) if p not in found]


def push_problems(root, refs, terms):
    found = []
    for local, remote in refs:
        if not local.strip("0"):
            continue  # a deleted branch sends nothing
        known = [f"^{remote}"] if remote.strip("0") else ["--not", "--remotes"]
        for commit in git(root, "rev-list", local, *known).decode().split():
            message = git(root, "log", "-1", "--format=%B", commit).decode("utf-8", errors="replace")
            hits = problems_in("commit message", message, terms)
            changed = git(root, "diff-tree", "--root", "-r", "-m", "--no-commit-id", "--name-only",
                          "--diff-filter=d", "-z", commit).decode()
            for path in sorted(set(filter(None, changed.split("\0")))):
                hits += blob_problems(root, commit, path, terms)
            found += [f"{commit[:7]} {hit}" for hit in hits]
    return found


def main(args):
    root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").decode().strip())
    terms = private_terms(root)
    if args[:1] == ["--message"]:
        message = Path(args[1]).read_text(encoding="utf-8", errors="replace")
        found = problems_in("commit message", message, terms or ())
    elif args[:1] == ["--push"]:
        refs = [(line.split()[1], line.split()[3]) for line in sys.stdin if line.strip()]
        found = push_problems(root, refs, terms or ())
    else:
        # ls-files reads the index, so this is what the commit will hold.
        found = []
        for path in filter(None, git(root, "ls-files", "-z").decode().split("\0")):
            found += blob_problems(root, "", path, terms or ())
    if found:
        print("STOP. Private information check failed:")
        print("\n".join(f"  {p}" for p in found))
        return 1
    note = f"{len(terms)} private terms checked" if terms is not None else "no private list found, patterns only"
    print(f"Private information check passed ({note}).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
