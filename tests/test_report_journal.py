"""Offline coverage of the 30-second report buffer and crash marker."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication
import report_journal as journal


class ReportJournalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.log = journal.ReportJournal(self.folder, "1.2.0")
        self.addCleanup(self.log.finish)

    def test_expiry_and_idle(self):
        with patch.object(journal, "_now", return_value=1000) as clock:
            self.assertIsNone(self.log.begin())
            self.log.record("source")
            clock.return_value = 2000
            self.log.record("backdrop_error")
            clock.return_value = 32000
            snap = self.log.snapshot()
            self.assertEqual(snap["events"], ["-30.000s  Background rendering failed"])
            self.assertEqual(snap["errors"], snap["events"])
            clock.return_value += 1
            self.log._timer.timeout.emit()
            self.assertEqual(self.log.snapshot()["events"], [])
            self.assertNotIn(b"backdrop_error", self.log.path.read_bytes())
            self.log.record("lyrics_missing")
            self.assertEqual(self.log.snapshot()["errors"], [])

    def test_ring_is_bounded_and_rejects_free_text(self):
        self.log.begin()
        for n in range(512):
            self.log.record("track" if n % 2 else "cover")
        for kind in ["Unknown track SECRET", "audio_error SECRET", None, {}]:
            self.log.record(kind)
        self.log.flush()
        snap = self.log.snapshot()
        self.assertEqual(len(snap["events"]), 128)
        self.assertIn("Artwork loaded", snap["events"][0])
        self.assertIn("Track changed", snap["events"][-1])
        self.assertEqual(snap["errors"], [])
        self.assertNotIn(b"SECRET", self.log.path.read_bytes())
        self.assertLessEqual(self.log.path.stat().st_size, 4096)

    def test_drag_does_not_evict_earlier_events(self):
        with patch.object(journal, "_now", return_value=5000) as clock:
            self.log.begin()
            self.log.record("mini")
            for _ in range(600):
                clock.return_value += 10
                self.log.record("volume")
            self.assertEqual(self.log.snapshot()["events"], [
                "-6.000s  Player started",
                "-6.000s  Switching to mini player",
                "-0.000s  Volume changed",
            ])

    def test_process_exit_recovers_once_and_only_includes_safe_details(self):
        # Exit without cleanup or explicit flushing, as happens on a hard crash.
        code = r"""
import os, sys
from pathlib import Path
from report_journal import ReportJournal
folder = Path(sys.argv[1])
log = ReportJournal(folder, "1.1.1")
log.begin()
log.record("mini")
log.record("gpu_fallback")
(folder / 'crash.log').write_text(
    '2025-01-01 12:00:00 PID 0 started\n'
    '  File "main.py", line 12 in earlier_session\n'
    f'2025-01-01 12:30:00 PID {os.getpid()} started\n'
    'Windows fatal exception: access violation SECRET\n'
    '  File "C:\\Users\\SECRET\\main.py", line 123 in SECRET\n'
    '  File "/logs/SECRET.py", line 456 in SECRET\n'
    'Exception: SECRET\n', encoding="utf-8")
log.record("resize")
os._exit(0)
"""
        env = dict(os.environ, PYTHONPATH=str(Path(journal.__file__).resolve().parent))
        subprocess.run([sys.executable, "-c", code, str(self.folder)], check=True, env=env, timeout=15)
        previous = self.log.begin()
        self.assertEqual(previous["version"], "1.1.1")
        self.assertIn("mini player", str(previous["events"]))
        self.assertIn("resized", previous["events"][-1])
        self.assertIn("Windows access violation", previous["errors"])
        self.assertIn("main.py:123", previous["errors"])
        self.assertNotIn("main.py:12", previous["errors"])
        self.assertNotIn("SECRET", str(previous))
        self.assertEqual(self.log.snapshot()["version"], "1.2.0")
        self.assertEqual(self.log.snapshot()["errors"], [])
        self.assertIsNone(self.log.begin())
        self.log.finish()
        self.log.finish()
        self.assertIsNone(self.log.begin())

    def test_failures_are_local(self):
        self.log.path.write_bytes(b"corrupt SECRET")
        self.assertIsNone(self.log.begin())
        with patch.object(Path, "unlink", side_effect=PermissionError()):
            self.log.finish()
        self.assertIsNone(self.log.begin())
        self.log.finish()
        with patch.object(Path, "open", side_effect=PermissionError()):
            self.assertIsNone(self.log.begin())
            self.log.record("seek")
            self.assertIn("Playback position", self.log.snapshot()["events"][-1])
            self.log.finish()
        self.assertFalse(self.log.path.exists())


if __name__ == "__main__":
    unittest.main()
