"""Offline fast-forward-only workflow tests; no external network or GitHub writes."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def git(folder, *args):
    r = subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    return r


class SafeGitPushTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.root = Path(self.work.name)
        self.remote = self.root / "remote.git"
        self.seed = self.root / "seed"
        self.assertEqual(git(self.root, "init", "-q", "--bare", "--initial-branch=main", str(self.remote)).returncode, 0)
        self.assertEqual(git(self.root, "init", "-q", "-b", "main", str(self.seed)).returncode, 0)
        (self.seed / "README.md").write_text("BASE\n")
        self.assertEqual(git(self.seed, "add", "README.md").returncode, 0)
        self.assertEqual(git(self.seed, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                             "commit", "-q", "-m", "initial").returncode, 0)
        self.assertEqual(git(self.seed, "remote", "add", "origin", str(self.remote)).returncode, 0)
        self.assertEqual(git(self.seed, "push", "-q", "origin", "main").returncode, 0)

    def tearDown(self):
        self.work.cleanup()

    def clone(self, name):
        dest = self.root / name
        p = git(self.root, "clone", "-q", "-b", "main", str(self.remote), str(dest))
        self.assertEqual(p.returncode, 0, p.stderr)
        return dest

    def change(self, cwd, content):
        (cwd / "README.md").write_text(content)
        self.assertEqual(git(cwd, "add", "README.md").returncode, 0)
        self.assertEqual(git(cwd, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                             "commit", "-q", "-m", "update").returncode, 0)

    def test_fast_forward_from_detached_head(self):
        a = self.clone("a")
        self.assertEqual(git(a, "checkout", "--detach", "-q").returncode, 0)
        self.change(a, "NEW\n")
        pushed = git(a, "push", "origin", "HEAD:refs/heads/main")
        self.assertEqual(pushed.returncode, 0, pushed.stderr)
        self.assertEqual((self.clone("verify") / "README.md").read_text(), "NEW\n")

    def test_stale_detached_head_rejected(self):
        a, stale = self.clone("a"), self.clone("stale")
        for cwd in (a, stale):
            self.assertEqual(git(cwd, "checkout", "--detach", "-q").returncode, 0)
        self.change(a, "FRESH\n")
        self.change(stale, "STALE\n")
        self.assertEqual(git(a, "push", "origin", "HEAD:refs/heads/main").returncode, 0)
        head = git(self.remote, "rev-parse", "refs/heads/main").stdout.strip()
        rejected = git(stale, "push", "origin", "HEAD:refs/heads/main")
        self.assertNotEqual(rejected.returncode, 0)
        self.assertEqual(git(self.remote, "rev-parse", "refs/heads/main").stdout.strip(), head)
        self.assertEqual((self.clone("verify") / "README.md").read_text(), "FRESH\n")

    def test_all_workflows_reject_feature_branch_and_unsafe_push(self):
        for job, file in (("collect", "collector.yml"), ("opening", "daily-opening.yml"),
                          ("results", "daily-results.yml")):
            with self.subTest(job=job):
                src = (ROOT / ".github/workflows" / file).read_text()
                self.assertIn(f"  {job}:\n    if: github.ref == 'refs/heads/main'", src)
                self.assertIn("git push origin HEAD:refs/heads/main", src)
                self.assertNotIn("git rebase", src)
                self.assertNotIn("--force", src)
                self.assertNotIn("git push\n", src)

    def test_results_use_single_push_no_stale_retry(self):
        src = (ROOT / ".github/workflows/daily-results.yml").read_text()
        self.assertEqual(src.count("git push origin HEAD:refs/heads/main"), 1)
        self.assertNotIn("sleep 10", src)
        self.assertNotIn("git fetch origin main", src)
        self.assertIn("PUSH_REJECTED_OR_REMOTE_CHANGED", src)


if __name__ == "__main__":
    unittest.main()
