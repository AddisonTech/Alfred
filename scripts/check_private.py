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

No list, or an empty one, is a stop. A contributor with nothing of their own to
protect can run with patterns alone by adding --patterns-only, or for the hooks
with: git config alfred.patternsOnly true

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
            raise SystemExit("STOP. ALFRED_PRIVATE_TERMS names a file that is not there.")
    else:
        places = sorted({p.resolve() for name in ("Continuum", "continuum")
                         for p in (root.parent / name).glob("private_terms*.txt")})
    lines = [line.strip() for p in places for line in decode(p.read_bytes()).splitlines()]
    return [line for line in lines if line and not line.startswith("#")]


def decode(data):
    # PowerShell can save text as UTF-16, which would hide every word from a UTF-8 search.
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    return data.decode("utf-8-sig", errors="replace")


def term_pattern(term):
    # Matches across spaces, underscores, dashes and line breaks, but not inside a longer word.
    words = r"[\W_]*".join(re.escape(word) for word in term.split())
    return re.compile(rf"(?<![^\W_]){words}(?![^\W_])", re.IGNORECASE)


def problems_in(path, text, terms=(), is_name=False):
    shown = path
    for pattern in [*PATTERNS.values(), *map(term_pattern, terms)]:
        shown = pattern.sub("[hidden]", shown)
    found = []
    if path.split("/")[0].lower() in PRIVATE_FOLDERS:
        found.append(f"{shown}: this folder belongs in the private memory repo")
    checks = [(f"looks like a {label}", pattern) for label, pattern in PATTERNS.items()]
    checks += [("matches a term on the private list", term_pattern(term)) for term in terms]
    for label, pattern in checks:
        for hit in pattern.finditer(text):
            where = "in the name itself" if is_name else text.count("\n", 0, hit.start()) + 1
            found.append(f"{shown}:{where}: {label}")
    return list(dict.fromkeys(found))


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True).stdout


def blob_problems(root, ref, path, terms):
    text = decode(git(root, "show", f"{ref}:{path}"))
    return list(dict.fromkeys(problems_in(path, text, terms) + problems_in(path, path, terms, is_name=True)))


def has_object(root, name):
    return subprocess.run(["git", "-C", str(root), "cat-file", "-e", name], capture_output=True).returncode == 0


def push_problems(root, updates, terms):
    found = []
    for local, remote_ref, remote in updates:
        if not local.strip("0"):
            continue  # a deleted branch sends nothing
        found += problems_in("branch or tag name", remote_ref, terms, is_name=True)
        if git(root, "cat-file", "-t", local).strip() == b"tag":
            found += problems_in("tag message", decode(git(root, "cat-file", "tag", local)).partition("\n\n")[2], terms)
        # Only what this destination already has on this branch can be skipped. What some other
        # remote has says nothing about what this one is about to receive.
        known = [f"^{remote}"] if remote.strip("0") and has_object(root, remote) else []
        for commit in git(root, "rev-list", local, *known).decode().split():
            hits = problems_in("commit message", decode(git(root, "log", "-1", "--format=%B", commit)), terms)
            changed = git(root, "diff-tree", "--root", "-r", "-m", "--no-commit-id", "--name-only",
                          "--diff-filter=d", "-z", commit).decode()
            for path in sorted(set(filter(None, changed.split("\0")))):
                hits += blob_problems(root, commit, path, terms)
            found += [f"{commit[:7]} {hit}" for hit in hits]
    return list(dict.fromkeys(found))


def patterns_only(root, args):
    setting = subprocess.run(["git", "-C", str(root), "config", "--type=bool", "alfred.patternsOnly"],
                             capture_output=True, text=True).stdout.strip()
    return "--patterns-only" in args or setting == "true"


def main(args):
    root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").decode().strip())
    terms = private_terms(root)
    if not terms and not patterns_only(root, args):
        print("STOP. No private list was found, or it is empty, so names cannot be checked.\n"
              "Put the Continuum folder beside this one and fill in private_terms.txt.")
        return 1
    if args[:1] == ["--message"]:
        found = problems_in("commit message", decode(Path(args[1]).read_bytes()), terms)
    elif args[:1] == ["--push"]:
        updates = [(line.split()[1], line.split()[2], line.split()[3]) for line in sys.stdin if line.strip()]
        found = push_problems(root, updates, terms)
    else:
        # ls-files reads the index, so this is what the commit will hold.
        found = []
        for path in filter(None, git(root, "ls-files", "-z").decode().split("\0")):
            found += blob_problems(root, "", path, terms)
    if found:
        print("STOP. Private information check failed:")
        print("\n".join(f"  {p}" for p in found))
        return 1
    note = f"{len(terms)} private terms checked" if terms else "patterns only, no private list"
    print(f"Private information check passed ({note}).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
