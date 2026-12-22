"""Standard library tests. No Blender or production files needed."""
from contextlib import redirect_stderr
import io
import json
import os
import shutil
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from sequence import GIB, budget, inputs, scan, digest, record
from workflow import exclusive, initialize, parse, preflight


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_init_preserves_existing_work(self):
        initialize(self.root)
        original = self.root / "sources" / "original"
        original.write_bytes(b"untouched")
        handoff = self.root / "reports/handoff.md"
        handoff.write_text("approved v12")
        initialize(self.root)
        self.assertEqual(handoff.read_text(), "approved v12")
        self.assertEqual(original.read_bytes(), b"untouched")
        self.assertTrue((self.root / "assets/models").is_dir())

    def test_exclusive_and_release(self):
        lock_dir = patch("tempfile.gettempdir", return_value=str(self.root))
        lock_dir.start()
        self.addCleanup(lock_dir.stop)
        with exclusive():
            with self.assertRaises(SystemExit):
                with exclusive():
                    self.fail("Concurrent task entered")
        with exclusive():
            pass

    def test_gpu_estimate(self):
        args = parse(["--out", str(self.root), "--smoke", "--vram-gib", "2"])
        with patch("workflow.platform.machine", return_value="x86_64"):
            for cards in ([], [[7000, 8192]], [[0, 8192], [7000, 8192]]):
                with patch("workflow.gpu_memory", return_value=cards):
                    with self.assertRaisesRegex(RuntimeError, "VRAM"):
                        preflight(args, self.root, 8 * GIB)
        with patch("workflow.sys.platform", "darwin"), patch("workflow.platform.machine", return_value="arm64"):
            with self.assertRaisesRegex(RuntimeError, "unified"):
                preflight(args, self.root, 8 * GIB)

    def test_gpu_backend_args(self):
        self.assertEqual(
            parse(["--out", str(self.root), "--smoke", "--gpu", "--gpu-backend", "metal"]).gpu_backend,
            "METAL")
        self.assertEqual(
            parse(["--out", str(self.root), "--blend", "a.blend", "--sequence", "j.json",
                   "--gpu-backend", "cuda"]).gpu_backend,
            "CUDA")
        for bad in (
            ["--out", str(self.root), "--smoke", "--gpu-backend", "METAL"],
            ["--out", str(self.root), "--blend", "a.blend", "--gpu-backend", "CUDA"],
            ["--out", str(self.root), "--smoke", "--gpu", "--gpu-backend", "NONE"],
        ):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                parse(bad)

    def test_budget(self):
        sample = dict(bytes=GIB, peak_rss_bytes=GIB, seconds=5)
        def plan(space, ram=8):
            return budget([sample], 5, space * GIB, ram * GIB)
        self.assertEqual(plan(20)["estimated_seconds"], 25)
        self.assertEqual(plan(20, 1)["status"], "check_ram")
        self.assertEqual(plan(3)["status"], "check_disk")
        self.assertEqual(plan(6)["capacity"], 2)
        self.assertEqual(plan(6)["status"], "batch")
        self.assertEqual(budget([], 1, 5 * GIB, None)["status"], "sample_required")
        self.assertEqual(budget([sample], 1, 5 * GIB, None)["capacity"], 0)

    def test_low_memory_before_build_and_before_next_frame(self):
        args = parse(["--out", str(self.root), "--blend", "new.blend", "--build", "make.py"])
        with self.assertRaises(RuntimeError):
            preflight(args, self.root, GIB // 16)
        row = dict(bytes=512, peak_rss_bytes=4 * GIB, seconds=1)
        self.assertEqual(budget([row], 3, 10*GIB, 8*GIB)["capacity"], 3)
        self.assertEqual(budget([row], 3, 10*GIB, 400*1024**2, resident=GIB)["capacity"], 0)
        self.assertEqual(budget([row], 3, 10*GIB, 2*GIB, resident=4*GIB)["capacity"], 3)

    def test_renamed_blend_and_scoped_external(self):
        a = self.root / "first.blend"
        b = self.root / "other.blend"
        a.write_bytes(b"same-content")
        shutil.copyfile(a,b)
        image = self.root / "prop.png"
        image.write_bytes(b"red")
        job = self.root / "shot.json"
        job.write_text(json.dumps(dict(first=1,last=5,segments=[
            dict(first=4,last=5,files=["prop.png"])])))
        def keys(file):
            return inputs(job, file, [str(image)], "5")
        before = keys(a)
        self.assertEqual(before, keys(b))
        image.write_bytes(b"blue")
        after = keys(b)
        self.assertEqual([f for f in before if before[f] != after[f]], [4,5])

    def test_fast_scan_and_full_verification(self):
        image = self.root / "000001.png"
        image.write_bytes(b"frame")
        row = dict(frame=1, key="k", bytes=5, sha256=digest(image), peak_rss_bytes=10, seconds=2)
        record(self.root, row)
        with patch("sequence.digest", wraps=digest) as read:
            self.assertFalse(scan(self.root, {1:"k"})[1])
            read.assert_not_called()
            self.assertFalse(scan(self.root, {1:"k"}, verify=True)[1])
            read.assert_called_once()
        image.write_bytes(b"wrong")
        os.utime(image, ns=(row["mtime_ns"],row["mtime_ns"]))
        self.assertEqual(scan(self.root, {1:"k"}, verify=True)[1], {1:"damaged"})

    def test_append_after_interrupted_manifest(self):
        manifest = self.root / "manifest.jsonl"

        def add_frame(n):
            image = self.root / f"{n:06d}.png"
            image.write_bytes(b"frame")
            record(self.root, dict(frame=n, key="k", bytes=5, sha256=digest(image),
                                   peak_rss_bytes=10, seconds=2))

        add_frame(1)
        manifest.write_bytes(manifest.read_bytes().rstrip(b"\n"))
        add_frame(2)
        with manifest.open("ab") as stream:
            stream.write(b'{"frame":3,"key":"partial')
        add_frame(4)
        valid, pending = scan(self.root, {n: "k" for n in range(1, 5)}, verify=True)
        self.assertEqual(set(valid), {1, 2, 4})
        self.assertEqual(pending, {3: "missing_or_changed"})

    def test_dependencies_and_corrupt_index(self):
        job = self.root / "job.json"
        shot = self.root / "shot.blend"
        shot.write_bytes(b"v1")
        dep = self.root / "shadow"
        dep.write_bytes(b"v1")
        spec = dict(first=1, last=4, segments=[dict(first=2, last=3, files=["shadow"])])
        job.write_text(json.dumps(spec))
        with self.assertRaisesRegex(ValueError, "outside"):
            inputs(job, shot, [], "1", limits=(1, 2))
        keys = inputs(job, shot, [], "1")
        dep.write_bytes(b"v2")
        changed = inputs(job, shot, [], "1")
        self.assertEqual([n for n in keys if keys[n] != changed[n]], [2, 3])
        shot.write_bytes(b"v2")
        rebuilt = inputs(job, shot, [], "1")
        self.assertFalse(set(changed.values()) & set(rebuilt.values()))
        (self.root / "manifest.jsonl").write_text("{")
        self.assertIn(1, scan(self.root, keys)[1])
        spec["segments"][0]["files"] = ["missing"]
        job.write_text(json.dumps(spec))
        with self.assertRaises(FileNotFoundError):
            inputs(job, shot, [], "1")


if __name__ == "__main__":
    unittest.main()
