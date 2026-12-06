import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from doubledown import pipeline  # noqa: E402


class PipelineTests(unittest.TestCase):
    def test_stage_order_and_status(self):
        stages = pipeline.all_stages()
        self.assertEqual([s.key for s in stages], ["offload", "folders", "transcode", "mam", "premiere"])
        self.assertEqual([s.key for s in stages if s.ready], ["offload"])
        self.assertIn("Verified offload", pipeline.describe())

    def test_planned_stage_refuses_to_run(self):
        with self.assertRaises(NotImplementedError):
            pipeline.all_stages()[1].run(None, print)

    def test_run_does_offload_and_skips_planned(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            (t / "card").mkdir(); (t / "card" / "a.mov").write_bytes(os.urandom(1000)); (t / "d").mkdir()
            logs = []
            job = pipeline.run(pipeline.Job(t / "card", [t / "d"], "x"), log=logs.append)
            self.assertTrue(job.offload.passed)
            self.assertEqual(job.copies, [t / "d" / "x"])
            self.assertTrue(any("planned for 0.2" in m for m in logs))


if __name__ == "__main__":
    unittest.main()
