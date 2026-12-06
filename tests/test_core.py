import os
import sys
import tempfile
import threading
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from doubledown import offload as core  # noqa: E402


def make_card(root: Path) -> Path:
    card = root / "A001_CARD"
    clips = card / "PRIVATE" / "M4ROOT" / "CLIP"
    clips.mkdir(parents=True)
    (clips / "C0001.MP4").write_bytes(os.urandom(core.CHUNK + 123))
    (clips / "C0002.MP4").write_bytes(os.urandom(4096))
    (card / "PRIVATE" / "notes.xml").write_text("<x/>")
    (card / "empty.bin").write_bytes(b"")
    (card / ".DS_Store").write_bytes(b"junk")
    (card / "._C0001.MP4").write_bytes(b"junk")
    (card / ".Spotlight-V100").mkdir()
    (card / ".Spotlight-V100" / "store").write_bytes(b"junk")
    return card


class OffloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name)
        self.card = make_card(self.t)
        self.d1, self.d2 = self.t / "RAID", self.t / "Shuttle"
        self.d1.mkdir(); self.d2.mkdir()
        self.logs = []

    def tearDown(self):
        self.tmp.cleanup()

    def run_it(self, **kw):
        return core.run_offload(self.card, [self.d1, self.d2], "Day1", kw.pop("algo", "md5"),
                                log=self.logs.append, **kw)

    def test_copies_to_both_and_verifies(self):
        r = self.run_it()
        self.assertTrue(r.passed, core.summary_line(r))
        self.assertEqual(r.status_word, "PASS")
        self.assertEqual(len(r.files), 4)   # junk skipped
        for d in (self.d1, self.d2):
            for f in r.files:
                self.assertEqual((d / "Day1" / f.rel).read_bytes(), (self.card / f.rel).read_bytes())
            self.assertFalse((d / "Day1" / ".DS_Store").exists())
            self.assertFalse(list((d / "Day1").rglob("*" + core.PART_SUFFIX)))

    def test_preserves_modified_time(self):
        src = self.card / "PRIVATE" / "notes.xml"
        os.utime(src, (1_600_000_000, 1_600_000_000))
        self.run_it()
        self.assertEqual(int((self.d1 / "Day1/PRIVATE/notes.xml").stat().st_mtime), 1_600_000_000)

    def test_source_untouched(self):
        before = {p: p.read_bytes() for p in self.card.rglob("*") if p.is_file()}
        self.run_it()
        after = {p: p.read_bytes() for p in self.card.rglob("*") if p.is_file()}
        self.assertEqual(before, after)

    def test_detects_corruption_after_write(self):
        def corrupt(path):
            if "Shuttle" in str(path) and path.name == "C0002.MP4":
                data = bytearray(path.read_bytes()); data[10] ^= 0xFF; path.write_bytes(bytes(data))
        r = self.run_it(_after_write=corrupt)
        self.assertFalse(r.passed)
        bad = [f for f in r.failures]
        self.assertEqual([f.rel for f in bad], ["PRIVATE/M4ROOT/CLIP/C0002.MP4"])
        self.assertEqual(bad[0].status, "mismatch")
        self.assertIn("FAIL", (self.d1 / "Day1" / core.REPORT_DIR).glob("*_report.txt").__next__().read_text())

    def test_rerun_is_safe_and_passes(self):
        self.run_it()
        r = self.run_it()
        self.assertTrue(r.passed)
        self.assertTrue(all(f.status == "already_verified" for f in r.files))

    def test_resume_when_one_destination_has_file(self):
        rel = "PRIVATE/M4ROOT/CLIP/C0002.MP4"
        (self.d1 / "Day1" / rel).parent.mkdir(parents=True)
        (self.d1 / "Day1" / rel).write_bytes((self.card / rel).read_bytes())
        r = self.run_it()
        self.assertTrue(r.passed, core.summary_line(r))
        self.assertTrue((self.d2 / "Day1" / rel).exists())

    def test_never_overwrites_a_different_file(self):
        rel = "PRIVATE/notes.xml"
        (self.d2 / "Day1" / rel).parent.mkdir(parents=True)
        (self.d2 / "Day1" / rel).write_text("someone else's file")
        r = self.run_it()
        self.assertFalse(r.passed)
        self.assertEqual((self.d2 / "Day1" / rel).read_text(), "someone else's file")
        self.assertEqual([f.status for f in r.failures], ["conflict"])

    def test_cancel_removes_partial_files(self):
        cancel = threading.Event()
        def stop(done, total, name):
            if done > 0:
                cancel.set()
        r = self.run_it(cancel=cancel, progress=stop)
        self.assertTrue(r.cancelled)
        self.assertEqual(r.status_word, "CANCELLED")
        for d in (self.d1, self.d2):
            self.assertFalse(list(d.rglob("*" + core.PART_SUFFIX)))

    def test_refuses_destination_inside_source(self):
        r = core.run_offload(self.card, [self.card], "Day1", log=self.logs.append)
        self.assertEqual(r.status_word, "FAILED")
        self.assertIn("overlaps", r.fatal)

    def test_refuses_same_destination_twice(self):
        r = core.run_offload(self.card, [self.d1, self.d1], "Day1", log=self.logs.append)
        self.assertIn("twice", r.fatal)

    def test_mhl_lists_every_verified_file(self):
        r = self.run_it(algo="sha256")
        mhl = next((self.d2 / "Day1").glob("*.mhl"))
        hashes = ET.parse(mhl).getroot().findall("hash")
        self.assertEqual(len(hashes), len(r.files))
        by_file = {h.find("file").text: h.find("sha256").text for h in hashes}
        for f in r.files:
            self.assertEqual(by_file[f.rel], f.source_hash)
            self.assertTrue((mhl.parent / f.rel).is_file())

    def test_progress_reaches_total(self):
        seen = []
        self.run_it(progress=lambda d, t, n: seen.append((d, t)))
        self.assertEqual(seen[-1][0], seen[-1][1])

    def test_cli_version_and_self_check(self):
        with self.assertRaises(SystemExit) as cm:
            core.main(["--version"])
        self.assertEqual(cm.exception.code, 0)
        self.assertEqual(core.main(["--self-check"]), 0)


if __name__ == "__main__":
    unittest.main()
