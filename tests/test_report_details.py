"""Exercise snapshot collection without touching media sessions or accounts."""

import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import report_details as reports


def sample():
    return SimpleNamespace(
        current_app_id="SpotifyAB.SpotifyMusic_abc123!Spotify",
        options={"eco": False, "secret": "PRIVATE"},
        _idle_geometry=object(),
        osd_enabled=True,
        screen=lambda: SimpleNamespace(
            devicePixelRatio=lambda: 1.25,
            size=lambda: SimpleNamespace(width=lambda: 1536, height=lambda: 864),
        ),
        background_style="brush",
        brush_detail="high",
        brush_power="custom",
        ink_quality="ultra",
        render_device="auto",
        _gpu_status=lambda: "gpu",
        _active_gpu=SimpleNamespace(name="NVIDIA GeForce RTX 3060", error="PRIVATE"),
        edge_fps="auto",
        _auto_edge_fps=lambda: 45,
        title_label="PRIVATE",
        _song_key="PRIVATE",
    )


class DetailsTests(unittest.TestCase):
    def test_snapshot(self):
        report = reports.collect_details(sample(), "1.2.0")
        self.assertEqual(report["RE:MediaOverlay"], "1.2.0")
        self.assertEqual(report["Display"], "1920x1080 @ 125%")
        self.assertEqual(report["Player"], "Spotify")
        self.assertEqual(report["Overlay"], "Mini")
        self.assertEqual(report["Ink renderer"], "OpenCL")
        self.assertEqual(report["GPU"], "NVIDIA GeForce RTX 3060")
        self.assertEqual(report["Ink target FPS"], "45 (auto)")
        self.assertNotIn("PRIVATE", repr(report))
        self.assertNotIn("abc123", repr(report))
        self.assertTrue(all(type(value) is str for value in report.values()))

    def test_sensitive_values_are_not_fallback_labels(self):
        owner = sample()
        owner.current_app_id = r"C:\Users\PRIVATE\Unknown.exe"
        owner._active_gpu.name += "\nPRIVATE"
        owner.ink_quality = ["PRIVATE"]
        owner.edge_fps = "PRIVATE"
        owner.background_style = "PRIVATE"
        owner.render_device = "PRIVATE"
        owner.screen = Mock(side_effect=RuntimeError("PRIVATE"))
        with patch.dict(sys.modules, {"psutil": None}):
            report = reports.collect_details(owner, "1.2.0-PRIVATE")
        self.assertEqual(report["Player"], "Other")
        self.assertNotIn("GPU", report)
        self.assertNotIn("Display", report)
        self.assertNotIn("Process memory", report)
        self.assertNotIn("PRIVATE", repr(report))

    def test_windows_versions_and_fallback(self):
        owner = sample()
        owner._gpu_status = lambda: "fallback"
        owner.edge_fps = "30"
        owner._idle_geometry = None
        owner.current_app_id = "ru.yandex.music.PRIVATE"
        for build, version in ((19045, 10), (26100, 11)):
            fake_sys = SimpleNamespace(
                platform="win32", getwindowsversion=lambda: SimpleNamespace(build=build)
            )
            with patch.object(reports, "sys", fake_sys):
                report = reports.collect_details(owner, "1.2.0")
            self.assertEqual(report["Windows"], f"{version} (build {build})")
            self.assertEqual(report["Ink renderer"], "CPU (GPU unavailable)")
            self.assertEqual(report["Ink target FPS"], "30")
            self.assertEqual(report["Overlay"], "Full")
            self.assertEqual(report["Player"], "Yandex Music")
            self.assertNotIn("GPU", report)
            self.assertNotIn("PRIVATE", repr(report))

    def test_missing_optional_fields(self):
        report = reports.collect_details(None, "1.2.0")
        self.assertEqual(report["Player"], "None")
        self.assertEqual(report["Ink quality"], "Unknown")


if __name__ == "__main__":
    unittest.main()
