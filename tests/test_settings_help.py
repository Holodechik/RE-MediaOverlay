"""Exercise animated Qt settings tips without changing player preferences or opening real windows."""

import os
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QEvent
from PySide6.QtGui import QHelpEvent
from PySide6.QtTest import QTest

import main as m
from settings_help import HELP, SHORTCUT_NOTE

app = m.QApplication([])
tmp = tempfile.TemporaryDirectory()
settings = m.QSettings(str(Path(tmp.name).resolve() / "test.ini"), m.QSettings.Format.IniFormat)
m.os.environ["LOCALAPPDATA"] = tmp.name
m.QSettings = lambda *a: settings
m.MediaWorker.start = m.AudioWorker.start = lambda self: None
m.QSystemTrayIcon.show = lambda self: None
m.Overlay._apply_click_through = m.Overlay._register_hotkeys = m.Overlay._read_autostart_state = (
    lambda self: False
)
settings.setValue("online_lyrics", False)


def verify_thread_limits():
    for available, counts in (
        (1, (1,)),
        (2, (1, 2)),
        (3, (1, 2, 3)),
        (4, (1, 2, 4)),
        (8, (1, 2, 4, 6, 8)),
        (28, (1, 2, 4, 6, 8, 12, 16)),
    ):
        with patch.object(m.QThread, "idealThreadCount", return_value=available):
            settings.setValue("render_threads", "16" if available < 16 else "17")
            window = m.Overlay()
            try:
                field = window.settings_panel.controls["render_threads"]
                assert window.render_threads == field.currentData() == "auto"
                assert window._render_pool.maxThreadCount() <= available
                assert tuple(int(field.itemData(i)) for i in range(1, field.count())) == counts
                field.setCurrentIndex(field.count() - 1)
                assert window._render_pool.maxThreadCount() == counts[-1]
                window.set_visual_option("render_threads", str(counts[-1] + 1))
                assert window.render_threads == settings.value("render_threads") == str(counts[-1])
            finally:
                window._shutdown()
                window.settings_panel.deleteLater()
                window.deleteLater()
    print("Thread limits OK for 1, 2, 3, 4, 8, 28 logical processors")


verify_thread_limits()
settings.setValue("edge_fps", "45")
settings.setValue("render_threads", "invalid")
settings.setValue("render_device", "invalid")
w = m.Overlay()
w.setAttribute(m.Qt.WidgetAttribute.WA_DontShowOnScreen)
w.settings_panel.setAttribute(m.Qt.WidgetAttribute.WA_DontShowOnScreen)
w.show()
w.auto_hide_timer.stop()
w.move(320, 210)
w.resize(680, 210)
settings.setValue("online_lyrics", False)
w.set_visual_option("online_lyrics", False)


def hover(field):
    pos = field.rect().center()
    app.sendEvent(field, QHelpEvent(QEvent.Type.ToolTip, pos, field.mapToGlobal(pos)))
    tip = w.settings_panel.tips
    assert tip.isVisible() and tip.text == field.toolTip(), field.accessibleName()
    assert not m.QToolTip.isVisible()
    tip.fade.setCurrentTime(tip.fade.duration() // 2)
    assert 0.4 < tip.alpha < 0.6
    frame = tip.grab().toImage()
    assert not frame.isNull()
    tip.fade.setCurrentTime(tip.fade.duration())
    assert tip.alpha == 1.0
    fixed = tip.geometry()
    tip.show_tip(field.toolTip(), field.mapToGlobal(pos + m.QPoint(30, 0)))
    assert tip.geometry() == fixed and tip.alpha == 1.0
    tip.close_tip()
    tip.fade.setCurrentTime(tip.fade.duration() // 2)
    assert tip.isVisible() and 0.4 < tip.alpha < 0.6
    tip.fade.setCurrentTime(0)
    assert not tip.isVisible()


def select(panel, key, value):
    field = panel.controls[key]
    field.setCurrentIndex(field.findData(value))
    app.processEvents()


try:
    assert w.edge_fps == "45" and w.render_threads == w.render_device == "auto"
    assert w.settings_panel.controls["edge_fps"].currentData() == "45"
    w.open_settings()
    for lang in ("en", "ru"):
        w.set_language(lang)
        p = w.settings_panel
        app.processEvents()
        idx = 0 if lang == "ru" else 1
        widgets = []
        for typ in (
            m.ManualSlider,
            m.PreferenceSwitch,
            m.ChoiceBox,
            m.QKeySequenceEdit,
            m.QPushButton,
        ):
            widgets.extend(p.findChildren(typ))
        fields = [widget for widget in widgets if widget.objectName() != "windowControl"]
        assert all(widget.toolTip() and widget.accessibleDescription() for widget in fields)
        actual = {widget.accessibleDescription() for widget in fields}
        expected = {
            pair[idx] + (" " + SHORTCUT_NOTE[idx] if key in m.HOTKEY_LABELS else "")
            for key, pair in HELP.items()
        }
        assert actual == expected, (expected - actual, actual - expected)
        assert not w.lyrics_label.toolTip() and not w.mini_lyrics.toolTip()
        captions = [label for label in p.findChildren(m.QLabel) if label.buddy()]
        assert all(label.toolTip() == label.buddy().toolTip() for label in captions)
        readouts = p.findChildren(m.QLabel, "readout")
        sliders = p.findChildren(m.ManualSlider)
        assert {field.toolTip() for field in sliders} == {value.toolTip() for value in readouts}
        assert len(sliders) == len(readouts) == len(m.SLIDER_OPTIONS) + 4

        role = m.Qt.ItemDataRole.ToolTipRole
        p.update_sources([("Test <One> & Two", "app")])
        p.update_sources([("Test <One> & Two", "app"), ("New", "app2")])
        assert "&lt;One&gt; &amp; Two" in p.priority.itemData(1, role)
        for combo in p.findChildren(m.ChoiceBox):
            for i in range(combo.count()):
                assert combo.itemData(i, role), (combo.accessibleName(), i)
        p.profile.setCurrentIndex(idx)
        prior = p.profile.itemData(idx, role)
        p._store_profile()
        assert prior != p.profile.itemData(idx, role)

        p.tabs[0].click()
        app.processEvents()
        auto = ("Авто", "Auto")[idx]
        threads = p.controls["render_threads"]
        edges = p.controls["edge_fps"]
        device = p.controls["render_device"]
        assert device.accessibleName() == ("Расчёт чернил", "Ink rendering")[idx]
        assert [device.itemData(i) for i in range(device.count())] == ["auto", "gpu", "cpu"]
        for state in ("idle", "checking", "gpu", "cpu", "fallback", "eco"):
            p.set_device_status(state, "Test <GPU> & 1")
            expected_status = m.ui_text(m.DEVICE_STATUS[state]).format(name="Test <GPU> & 1")
            assert p.device_status.text() == expected_status
            assert (expected_status == m.DEVICE_STATUS[state].format(name="Test <GPU> & 1")) == (
                lang == "ru"
            )
        p.set_device_status("idle")
        for code in ("gpu", "auto", "cpu"):
            select(p, "render_device", code)
            assert w.render_device == settings.value("render_device") == code
        assert threads.currentText() == f"{auto} ({w._auto_render_threads()})"
        assert edges.accessibleName() == ("Частота чернил", "Ink frame rate")[idx]
        assert [edges.itemData(i) for i in range(edges.count())] == [
            "auto",
            "60",
            "45",
            "30",
            "20",
            "15",
        ]
        select(p, "edge_fps", "auto")
        counts = [int(threads.itemData(i)) for i in range(1, threads.count())]
        small = min(2, max(counts))
        for count in [*reversed(counts), small]:
            select(p, "render_threads", str(count))
            assert w._render_pool.maxThreadCount() == count
            assert edges.currentText() == f"{auto} ({w._auto_edge_fps()} FPS)"
            assert edges.currentText() in edges.itemData(edges.currentIndex(), role)
            assert settings.value("edge_fps") == "auto"
        select(p, "edge_fps", "20")
        w.set_visual_option("edge_fps", "999")
        assert w.edge_fps == "20" == settings.value("edge_fps")
        select(p, "render_fps", "30")
        assert w._render_pool.maxThreadCount() == small and w.render_fps == "30"
        assert (
            settings.value("render_threads") == str(small) and settings.value("render_fps") == "30"
        )
        p.eco.click()
        assert w._render_pool.maxThreadCount() == 1
        assert all(not p.controls[key].isEnabled() for key in w.performance_options)
        p.eco.click()
        assert w._render_pool.maxThreadCount() == small and w.edge_fps == "20"
        assert all(p.controls[key].isEnabled() for key in w.performance_options)
        hover(p.click_through)
        p.tabs[1].click()
        assert not p.ink_edges.isChecked() and not p.ink_card.isVisible()
        p.ink_edges.click()
        app.processEvents()
        assert p.ink_card.isVisible()
        assert w._edge_timer.isActive()
        for fps in (15, 30, 45, 60, 20):
            select(p, "edge_fps", str(fps))
            assert w._edge_timer.interval() == round(1000 / fps)
            assert w.render_fps == "30" and w.render_threads == str(small)
        flow = {"ink_quality", "ink_out", "ink_in", "ink_speed", "ink_density", "ink_size"}
        assert {k for k in p.controls if k.startswith("ink_")} == flow
        assert all(p.controls[key].isVisible() for key in flow)
        assert p.controls["ink_quality"].currentData() == "medium"
        select(p, "ink_quality", "low")
        assert w.ink_quality == "low" and settings.value("ink_quality") == "low"
        p._store_profile()
        select(p, "ink_quality", "high")
        assert w.ink_quality == "high" and settings.value("ink_quality") == "high"
        select(p, "ink_quality", "ultra")
        assert w.ink_quality == "ultra" and settings.value("ink_quality") == "ultra"
        p._restore_profile()
        assert w.ink_quality == "low"
        p.controls["ink_out"].setValue(58)
        assert settings.value("ink_out", type=int) == 58
        p.eco.click()
        assert not p.ink_card.isVisible() and not p.ink_edges.isEnabled()
        assert not w._edge_timer.isActive()
        p.eco.click()
        assert p.ink_edges.isChecked() and p.ink_card.isVisible()
        assert w._edge_timer.isActive() and w._edge_timer.interval() == 50
        assert w.ink_quality == "low"
        assert p.reset_ink.isVisible()
        p.opacity.setValue(64)
        for key in m.INK_SLIDERS:
            p.controls[key].setValue(m.SLIDER_OPTIONS[key][1])
        p.reset_ink.click()
        app.processEvents()
        assert w.ink_quality == "medium" == settings.value("ink_quality")
        assert p.ink_edges.isChecked() and w.ink_edges_active and p.ink_card.isVisible()
        assert w.render_threads == str(small) and w.render_fps == "30" and p.opacity.value() == 64
        assert w.render_device == device.currentData() == "cpu"
        assert w.edge_fps == edges.currentData() == "20"
        for key in m.INK_SLIDERS:
            assert p.controls[key].value() == w.options[key] == m.SLIDER_OPTIONS[key][3]
            assert settings.value(key, type=int) == w.options[key]
        p._restore_profile()
        assert w.ink_quality == "low"
        p.reset_visual_options()
        assert w.render_threads == str(small) and w.render_fps == "30"
        assert w.render_device == device.currentData() == "cpu"
        assert w.edge_fps == edges.currentData() == "20"
        select(p, "render_threads", "auto")
        select(p, "render_fps", "auto")
        select(p, "edge_fps", "auto")
        assert w.ink_quality == "medium"
        p.ink_edges.click()
        assert not p.ink_card.isVisible()
        select(p, "render_device", "auto")
        detail = p.controls["brush_detail"]
        assert detail.parentWidget() is p.controls["background_style"].parentWidget()
        caption = next(label for label in captions if label.buddy() == detail)
        for style in ("solid", "aurora", "gradient", "blur", "brush"):
            select(p, "background_style", style)
            assert detail.isVisible() == caption.isVisible() == (style == "brush")
        select(p, "brush_power", "custom")
        select(p, "brush_method", "high")
        slider = p.controls["brush_parallel"]
        p.pages.currentWidget().ensureWidgetVisible(slider)
        app.processEvents()
        hover(slider)
        slider_label = next(label for label in captions if label.buddy() == slider)
        hover(slider_label)
        popup = p.tips
        popup.show_tip(slider.toolTip(), slider.mapToGlobal(slider.rect().center()))
        popup.fade.setCurrentTime(popup.fade.duration())
        app.sendEvent(slider, QEvent(QEvent.Type.Leave))
        app.sendEvent(slider_label, QEvent(QEvent.Type.Enter))
        QTest.qWait(120)
        assert popup.isVisible() and popup.alpha == 1.0
        popup.show_tip(p.preview.toolTip(), p.preview.mapToGlobal(m.QPoint()))
        assert popup.text == slider.toolTip()
        popup.fade.setCurrentTime(0)
        assert popup.text == p.preview.toolTip()
        popup.close_tip()
        assert not popup.isVisible()
        p.tabs[2].click()
        app.processEvents()
        assert not p.song_shift.isEnabled()
        hover(p.song_shift)
        p.tabs[3].click()
        app.processEvents()
        hover(p.hotkey_edits["toggle_play"].findChild(m.QLineEdit))
        print(
            lang, len(actual), "descriptions", len(sliders), "sliders", len(captions), "labels OK"
        )
finally:
    w._shutdown()
    w.hide()
    settings.sync()
