#!/usr/bin/env python3
"""python3 scripts/fork-diff.test.py — tests scripts/fork-diff.py against synthetic git repos."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().with_name("fork-diff.py")
SPEC = importlib.util.spec_from_file_location("fork_diff", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
FORK_DIFF = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FORK_DIFF)
report = FORK_DIFF.report
render = FORK_DIFF.render


class FootprintTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args]).decode().strip()

    def write(self, name, value):
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(value if isinstance(value, bytes) else value.encode())

    def save(self):
        self.git("add", "-A")
        self.git("-c", "core.hooksPath=/dev/null", "commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def test_counts_patch_renames_binary_deleted_and_odd_names(self):
        self.write("keep.txt", "a\nb\nc\n")
        self.write("gone.txt", "one\ntwo\n")
        self.write("old.txt", "".join(f"original line {n}\n" for n in range(20)))
        self.write("blob.bin", b"\0original")
        self.write("mode.sh", "echo fixture\n")
        odd = 'space\ttab\n<script>.txt'
        self.write(odd, "old\n")
        base = self.save()
        self.write("keep.txt", "a\nB\nc\nd\n")
        (self.root / "gone.txt").unlink()
        self.git("mv", "old.txt", "renamed.txt")
        self.write("renamed.txt", "changed line\n" + "".join(f"original line {n}\n" for n in range(1, 20)))
        self.write("blob.bin", b"\0changed")
        os.chmod(self.root / "mode.sh", 0o755)
        self.write(odd, "new\n")
        self.write("new-voice-test.txt", "ignored\n" * 50)
        target = self.save()
        data = report(self.root, base, target)
        self.assertEqual((data["added"], data["removed"], data["files_changed"]), (4, 5, 6))
        self.assertEqual((data["binary_files"], data["ignored_new_files"]), (1, 1))
        files = {f["path"]: f for f in data["files"]}
        self.assertEqual(files["renamed.txt"]["base_path"], "old.txt")
        self.assertTrue(files["renamed.txt"]["status"].startswith("R"))
        self.assertEqual(files["gone.txt"]["removed"], 2)
        self.assertEqual(files["mode.sh"]["added"], 0)
        self.assertIn("@@ -1,3 +1,4 @@", files["keep.txt"]["patch"])
        self.assertIn("-b\n+B", files["keep.txt"]["patch"])
        self.assertNotIn("new-voice-test", "".join(f["patch"] for f in data["files"]))
        self.assertNotIn('<script>.txt', render(data))
        self.assertIn('&lt;script&gt;.txt', render(data))
        # Uncommitted edits must not change an exact-commit report.
        self.write("keep.txt", "dirty\n" * 100)
        self.assertEqual(report(self.root, base, target), data)

    def test_auto_pin_and_unchanged(self):
        self.write("file", "base\n")
        base = self.save()
        self.write("packages/shared/src/forkIdentity.ts", f'export const FORK_RELEASE = {{ upstream: {{ sha: "{base}" }} }};')
        self.save()
        data = report(self.root)
        self.assertEqual(data["base"], base)
        self.assertEqual(data["files_changed"], 0)
        self.assertEqual(data["ignored_new_files"], 1)
        self.assertIn('<strong>0</strong>existing files changed', render(data))

    def test_reject_missing_pin_and_bad_ref(self):
        self.write("file", "fixture\n")
        self.save()
        with self.assertRaises(subprocess.CalledProcessError):
            report(self.root)
        with self.assertRaises(subprocess.CalledProcessError):
            report(self.root, "--output=anything")


if __name__ == "__main__":
    unittest.main()
