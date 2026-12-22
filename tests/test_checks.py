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

    def test_hook_blocks_a_real_commit(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder) / "Alfred"
            (repo / "scripts").mkdir(parents=True)
            (repo / ".githooks").mkdir()
            for name in ("scripts/check_private.py", *(f".githooks/{h}" for h in HOOKS)):
                (repo / name).write_bytes((ROOT / name).read_bytes())
                (repo / name).chmod(0o755)
            memory = Path(folder) / "Continuum"
            memory.mkdir()
            (memory / "private_terms.txt").write_text("# names\nzebrafish\n")

            def git(*args):
                return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)

            git("init")
            for key, value in (("user.name", "t"), ("user.email", "t@example.com"), ("core.hooksPath", ".githooks")):
                git("config", key, value)
            git("add", ".")
            self.assertEqual(git("commit", "-m", "clean").returncode, 0)
            (repo / "note.md").write_text("zebrafish")
            git("add", ".")
            blocked = git("commit", "-m", "leak")
            self.assertNotEqual(blocked.returncode, 0)
            self.assertNotIn("zebrafish", blocked.stdout + blocked.stderr)
            # Cleaning the working copy is not enough. The staged copy is what counts.
            (repo / "note.md").write_text("clean")
            self.assertNotEqual(git("commit", "-m", "leak").returncode, 0)
            git("add", ".")
            self.assertNotEqual(git("commit", "-m", "about zebrafish").returncode, 0)
            self.assertEqual(git("commit", "-m", "fine").returncode, 0)

            subprocess.run(["git", "init", "-q", "--bare", f"{folder}/remote"], check=True)
            git("remote", "add", "origin", f"{folder}/remote")
            self.assertEqual(git("push", "origin", "HEAD:main").returncode, 0)
            # Skip the commit check, then delete the file. History still holds it, so the push must stop.
            (repo / "oops.md").write_text("zebrafish")
            git("add", ".")
            git("commit", "--no-verify", "-m", "oops")
            git("rm", "-q", "oops.md")
            git("commit", "-m", "tidy")
            for target in ("HEAD:main", "HEAD:other"):
                pushed = git("push", "origin", target)
                self.assertNotEqual(pushed.returncode, 0, target)
                self.assertNotIn("zebrafish", pushed.stdout + pushed.stderr)


class MemoryCheck(unittest.TestCase):
    def run_on(self, folder, text):
        with tempfile.TemporaryDirectory() as root:
            for name in ("memory", "pending"):
                (Path(root) / name).mkdir()
            (Path(root) / folder / "a.md").write_text(text, encoding="utf-8")
            return check_memory.check(Path(root))

    def test_good_record(self):
        self.assertEqual(self.run_on("memory", GOOD), (1, []))

    def test_problems(self):
        cases = {
            "already used": GOOD + GOOD,
            "missing source": GOOD.replace("- source: Sam, in chat\n", ""),
            "no verified date": GOOD.replace("- verified: 2026-03-02\n", ""),
            "unknown type": GOOD.replace("fact", "vibe"),
            "without approval": GOOD.replace("confirmed", "proposed"),
            "no review date": GOOD.replace("type: fact", "type: inference"),
            "bad created date": GOOD.replace("created: 2026-03-02", "created: 2026-13-02"),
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
