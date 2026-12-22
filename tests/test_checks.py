import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_memory  # noqa: E402
import check_private  # noqa: E402

HOOKS = ("pre-commit", "commit-msg", "pre-push")
GOOD = """### 2026-03-02-claude-01 Runs on Tuesdays
- type: fact
- status: confirmed
- created: 2026-03-02
- verified: 2026-03-02
- source: Sam, in chat
"""


class PrivateCheck(unittest.TestCase):
    def test_clean_text_passes(self):
        self.assertEqual(check_private.problems_in("README.md", "Released 2026-12-22, version 0.1.0"), [])

    def test_memory_folders_are_blocked_but_example_is_not(self):
        self.assertTrue(check_private.problems_in("memory/me.md", "hi"))
        self.assertFalse(check_private.problems_in("example/memory/me.md", "hi"))

    def test_patterns(self):
        # Built in pieces so this file passes its own check.
        for text in ("a.person" + "@" + "mail.net", "555-" + "234-" + "5678", "12 " + "Oak Hill " + "Rd",
                     "sk-" + "a" * 24):
            self.assertTrue(check_private.problems_in("x.md", text), text)
        self.assertFalse(check_private.problems_in("x.md", "sam@example.com"))

    def test_private_term_is_caught_and_never_printed(self):
        found = check_private.problems_in("x.md", "Ask zebrafish about it", ["Zebrafish"])
        self.assertEqual(len(found), 1)
        self.assertNotIn("ebrafish", found[0])
        self.assertFalse(check_private.problems_in("x.md", "zebrafishes", ["zebrafish"]))

    def test_term_spellings(self):
        for text in ("zebra_fish.md", "Zebra-Fish", "zebrafish_notes", "zebra\nfish"):
            self.assertTrue(check_private.problems_in("x.md", text, ["zebra fish"]), text)

    def test_utf16_text_is_read(self):
        self.assertIn("zebrafish", check_private.decode("zebrafish".encode("utf-16")))


class Hooks(unittest.TestCase):
    """Real commits and pushes between throwaway repos. Zebrafish is the private word."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.repo = self.folder / "Alfred"
        for name in ("scripts/check_private.py", *(f".githooks/{h}" for h in HOOKS)):
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_bytes((ROOT / name).read_bytes())
            (self.repo / name).chmod(0o755)
        self.terms = self.folder / "Continuum" / "private_terms.txt"
        self.terms.parent.mkdir()
        self.terms.write_text("# names\nzebrafish\n")
        self.git("init", "-b", "main")
        for key, value in (("user.name", "t"), ("user.email", "t@example.com"), ("core.hooksPath", ".githooks")):
            self.git("config", key, value)
        for remote in ("public", "private"):
            subprocess.run(["git", "init", "-q", "--bare", str(self.folder / remote)], check=True)
            self.git("remote", "add", remote, str(self.folder / remote))
        self.passes("commit", "-m", "clean")

    def git(self, *args):
        env = {k: v for k, v in os.environ.items() if k != "ALFRED_PRIVATE_TERMS"}
        return subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True, env=env)

    def passes(self, *args):
        self.git("add", "-A")
        done = self.git(*args)
        self.assertEqual(done.returncode, 0, done.stderr)

    def stops(self, *args):
        self.git("add", "-A")
        done = self.git(*args)
        self.assertNotEqual(done.returncode, 0, args)
        self.assertIn("STOP", done.stdout + done.stderr)
        self.assertNotIn("zebrafish", (done.stdout + done.stderr).lower())

    def write(self, name, text):
        (self.repo / name).write_text(text)

    def test_commit_reads_the_staged_copy(self):
        self.write("note.md", "zebrafish")
        self.git("add", "-A")
        self.write("note.md", "clean")
        self.assertNotEqual(self.git("commit", "-m", "leak").returncode, 0)
        self.passes("commit", "-m", "fine")

    def test_commit_message(self):
        self.write("note.md", "clean")
        self.stops("commit", "-m", "about zebrafish")

    def test_private_filename_is_blocked_and_hidden(self):
        self.write("Zebrafish_notes.md", "clean")
        self.stops("commit", "-m", "note")

    def test_missing_or_empty_list_stops(self):
        self.write("note.md", "zebrafish")
        self.terms.write_text("# nothing yet\n")
        self.stops("commit", "-m", "note")
        self.terms.unlink()
        self.stops("commit", "-m", "note")
        self.git("config", "alfred.patternsOnly", "true")
        self.passes("commit", "-m", "note")

    def test_push_reads_history_and_not_just_the_last_commit(self):
        self.passes("push", "public", "HEAD:main")
        self.write("oops.md", "zebrafish")
        self.passes("commit", "--no-verify", "-m", "oops")
        self.git("rm", "-q", "oops.md")
        self.passes("commit", "-m", "tidy")
        self.stops("push", "public", "HEAD:main")
        self.stops("push", "public", "HEAD:other")

    def test_push_does_not_trust_another_remote(self):
        self.write("oops.md", "zebrafish")
        self.passes("commit", "--no-verify", "-m", "oops")
        self.passes("push", "--no-verify", "private", "HEAD:main")
        self.git("fetch", "private")
        self.stops("push", "public", "HEAD:main")

    def test_push_checks_branch_names_and_tag_messages(self):
        self.stops("push", "public", "HEAD:refs/heads/zebrafish")
        self.git("tag", "-a", "v1", "-m", "for zebrafish")
        self.stops("push", "public", "v1")


class MemoryCheck(unittest.TestCase):
    def run_on(self, folder, text):
        with tempfile.TemporaryDirectory() as root:
            for name in ("memory", "pending"):
                (Path(root) / name).mkdir()
            (Path(root) / folder / "a.md").write_text(text, encoding="utf-8")
            return check_memory.check(Path(root))

    def test_good_record(self):
        self.assertEqual(self.run_on("memory", GOOD), (1, []))

    def test_inference_inside_90_days_passes(self):
        text = GOOD.replace("type: fact", "type: inference") + "- review: 2026-05-31\n"
        self.assertEqual(self.run_on("memory", text), (1, []))

    def test_problems(self):
        cases = {
            "already used": GOOD + GOOD,
            "missing source": GOOD.replace("- source: Sam, in chat\n", ""),
            "no verified date": GOOD.replace("- verified: 2026-03-02\n", ""),
            "unknown type": GOOD.replace("fact", "vibe"),
            "without approval": GOOD.replace("confirmed", "proposed"),
            "no review date": GOOD.replace("type: fact", "type: inference"),
            "bad created date": GOOD.replace("created: 2026-03-02", "created: 2026-13-02"),
            "past 90 days": GOOD.replace("type: fact", "type: inference") + "- review: 2027-03-02\n",
            "does not exist": GOOD + "- supersedes: 2020-01-01-claude-01\n",
            "no id": "### Something with no id\n",
        }
        for expected, text in cases.items():
            self.assertTrue(any(expected in p for p in self.run_on("memory", text)[1]), expected)

    def test_example_passes(self):
        count, problems = check_memory.check(ROOT / "example")
        self.assertEqual(problems, [])
        self.assertGreater(count, 0)


if __name__ == "__main__":
    unittest.main()
