"""Offline checks for motion presets, custom settings and interrupted playback."""

import json
import tempfile
from pathlib import Path

import brush_motion as bm
import main as m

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
w = m.Overlay()
w.setAttribute(m.Qt.WidgetAttribute.WA_DontShowOnScreen)
w.settings_panel.setAttribute(m.Qt.WidgetAttribute.WA_DontShowOnScreen)
w.show()
w.auto_hide_timer.stop()
w.move(320, 210)
w.resize(680, 210)
settings.setValue("online_lyrics", False)
w.set_visual_option("online_lyrics", False)


def wait(ms):
    m.QTimer.singleShot(ms, app.quit)
    app.exec()


def settle():
    wait(45)
    assert w._art_pool.waitForDone(6000)
    wait(40)


def choose(key, value):
    selector = w.settings_panel.controls[key]
    selector.setCurrentIndex(selector.findData(value))
    assert getattr(w, key) == value


def song(name):
    w.on_media_update(
        {
            "available": True,
            "app_id": "sample",
            "title": name,
            "artist": "Offline",
            "duration": 180.0,
            "position": 75.0,
            "playing": False,
        }
    )


def end_pass():
    assert w._drawing.state() == m.QAbstractAnimation.State.Running
    w._drawing.setCurrentTime(w._drawing.duration())


def check_ribbon_clipping():
    # Keep both ends of a crossing stroke, but not segments entirely
    # outside the 4 px margin, including exact boundary contacts.
    xs = (-18, -4, 10, 104, 120)
    banks = tuple(tuple(complex(x, y) for x in xs) for y in (16, 24))
    trimmed, length = bm._visible_ribbon(banks, 100, 40)
    assert trimmed == tuple(bank[1:-1] for bank in banks)
    assert length == 108

    # A fully tapered tip should not extend the neighbouring segment's
    # visibility. The same path may enter through either generator.
    tapered = ((10 + 20j, -8 + 16j, 30 + 16j), (10 + 20j, -8 + 24j, 30 + 24j))
    plan = bm.Painting()
    base = m.QImage(100, 40, m.QImage.Format.Format_RGB32)
    base.fill(0)
    with bm.RecordingPainter(base, plan) as recorder:
        recorder.ribbon(*tapered)
        expected = tuple(bank[1:] for bank in tapered)
        assert bm._visible_ribbon(recorder.edges, 100, 40) == (expected, 38)
        points = [[m.QPointF(z.real, z.imag) for z in bank] for bank in tapered]
        recorder.ribbon(*points)
        assert recorder.edges == tapered
        points[0][0].setX(500)
        assert recorder.edges == tapered


def check_marks(art, level):
    def generate(motion):
        return w._render_layers(
            art, m.QRectF(0.04, 0.21, 0.23, 0.48), 843, "brush", 0, True, level, motion
        )

    low, mid, high = [generate(x) for x in ("low", "medium", "high")]
    assert len(low) == 1 and len(mid) == 4 and isinstance(high, bm.RecordedFrames)
    assert low[-1] == mid[-1] == high[-1]
    playback = bm.Playback(high.plan, high[-1])
    assert len(playback.timeline) == len(high.plan.marks) > 200
    assert high.plan.base == mid[0] == m.brush_art.primer(art)
    assert high.plan.base != mid[-1]
    solo = bm.Playback(high.plan, high[-1], parallel=1)
    assert playback.duration < solo.duration * 0.45
    assert all(b[0] >= a[1] for a, b in zip(solo.timeline, solo.timeline[1:]))
    for count in (2, bm.DEFAULT_PARALLEL, bm.MAX_PARALLEL):
        run = bm.Playback(high.plan, high[-1], parallel=count)
        events = [(start, 1) for start, _ in run.timeline] + [(end, -1) for _, end in run.timeline]
        active = peak = 0
        for _, change in sorted(events):
            active += change
            peak = max(peak, active)
        assert peak == count and active == 0
        run.advance(0.999)
        assert run.committed == high[-1]
    # Compare overlapping translucent marks to replay from a clean canvas.
    # This catches a finished short stroke slipping behind a longer one.
    for fraction in (0.12, 0.46, 0.71):
        playback.advance(fraction)
        expected = high.plan.base.copy()
        translucent = 0
        with m.QPainter(expected) as painter:
            painter.setRenderHint(m.QPainter.RenderHint.Antialiasing)
            for mark, (start, end) in zip(high.plan.marks, playback.timeline):
                if playback.time >= end:
                    mark.draw(painter)
                elif playback.time > start:
                    t = (playback.time - start) / (end - start)
                    mark.draw(painter, t * (0.6 + 0.4 * t * (3 - 2 * t)), playback.sheen)
                    translucent += 1
        assert translucent <= bm.DEFAULT_PARALLEL
        assert playback.frame == expected
    # Visit a partial frame of each distinct primitive and test skipped frames.
    seen = set()
    for i, mark in enumerate(high.plan.marks):
        kind = (mark.kind, bool(mark.edges))
        if kind in seen:
            continue
        seen.add(kind)
        start, end = playback.timeline[i]
        playback.advance((start + end) * 0.5 / playback.duration)
        assert playback.index <= i and start < playback.time < end
    assert any(edge for _, edge in seen)
    for t in (0.23, 0.61, 0.09, 0.93):
        playback.advance(t)
        other = bm.Playback(high.plan, high[-1])
        other.advance(t)
        assert other.frame == playback.frame
    playback.advance(0.999)
    # No blur in this sample. Compare the commands themselves before the glaze.
    assert playback.committed == high[-1]
    playback.advance(1.0)
    assert playback.frame == high[-1]
    assert bm.Playback(high.plan, high[-1], speed=200).duration < playback.duration
    assert bm.Playback(high.plan, high[-1], pause=250, detail_speed=50).duration > playback.duration
    print(level, len(high.plan.marks), "marks", solo.duration, "->", playback.duration, "ms")


try:
    check_ribbon_clipping()
    w.idle_timer.stop()
    w.position_timer.stop()
    assert w.brush_power == "medium" and w.brush_method == "medium"
    assert m._legacy_power({"brush_width": 151}) == "custom"
    for language, title in (("ru", "Персонально"), ("en", "Custom")):
        w.set_language(language)
        p = w.settings_panel
        p.setAttribute(m.Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.open_settings()
        p.tabs[1].click()
        app.processEvents()
        choose("brush_power", "custom")
        assert p.controls["brush_power"].currentText() == title and p.personal.isVisible()
        choose("brush_method", "medium")
        assert not p.controls["brush_sheen"].isVisible()
        assert not p.controls["brush_parallel"].isVisible()
        choose("brush_method", "high")
        assert p.controls["brush_fine_speed"].isVisible()
        assert p.controls["brush_parallel"].isVisible()
        p.controls["brush_parallel"].setValue(4)
        p.controls["brush_sheen"].setValue(74)
        p.controls["brush_speed"].setValue(148)
        p.controls["brush_pause"].setValue(124)
        p._store_profile()
        choose("brush_power", "medium")
        assert not p.personal.isVisible() and w._brush_value("brush_speed") == 100
        p.reset_visual_options()
        assert w.options["brush_pause"] == 0 and w._motion_mode() == "medium"
        assert w.options["brush_parallel"] == bm.DEFAULT_PARALLEL
        p._restore_profile()
        assert w.brush_power == "custom" and w._motion_mode() == "high"
        assert w._brush_value("brush_parallel") == 4
        assert w._brush_value("brush_speed") == 148 and w._brush_value("brush_sheen") == 74
        assert p.personal.isVisible()
        p.draw_brush.setChecked(False)
        assert not p.personal.isVisible()
        p.draw_brush.setChecked(True)
        p.eco.setChecked(True)
        assert not p.personal.isVisible() and not p.controls["brush_power"].isEnabled()
        p.eco.setChecked(False)
        choose("background_style", "solid")
        assert not p.personal.isVisible()
        choose("background_style", "brush")
        assert p.personal.isVisible()
        settings.setValue(p._profile_key(), json.dumps({"brush_width": 155}))
        p._restore_profile()
        assert w.brush_power == "custom" and w.brush_method == "medium"
        p.reset_visual_options()
    print("Both languages, legacy profiles, switches, custom settings and reset OK")
    image = m.QImage(144, 144, m.QImage.Format.Format_RGB32)
    with m.QPainter(image) as painter:
        gradient = m.QLinearGradient(0, 0, 144, 144)
        gradient.setColorAt(0, m.QColor("#db625e"))
        gradient.setColorAt(1, m.QColor("#112276"))
        painter.fillRect(image.rect(), gradient)
    # Same palette in two opposite spatial arrangements yields the same canvas.
    from PySide6.QtGui import QTransform

    square = image.scaled(16, 16)
    reversed_square = square.transformed(QTransform().rotate(180))
    assert square != reversed_square
    assert m.brush_art.primer(square) == m.brush_art.primer(reversed_square)
    for detail in m.BRUSH_LEVELS:
        check_marks(image, detail)
    song("First")
    w._receive_cover(w._track_signature[:4], image)
    settle()
    w._finish_drawing()
    final = w._backdrop.toImage()
    choose("brush_power", "low")
    settle()
    assert not w._paint_layers and len(w._strokes) <= 3
    end_pass()
    assert w._painted.isNull() and final == w._backdrop.toImage()
    choose("brush_power", "high")
    settle()
    end_pass()
    assert w._replay and w._replay.final == final
    assert w._replay.parallel == bm.DEFAULT_PARALLEL
    w._drawing.setCurrentTime(w._drawing.duration() // 3)
    assert w._replay.index > 0 and not w.grab().isNull()
    held = w._brush_surface(m.QPixmap.fromImage(w._replay.frame)).toImage()
    song("Second")
    assert w._replay is None and w._painted.toImage() == held
    w._receive_cover(w._track_signature[:4], image)
    settle()
    end_pass()
    assert w._replay
    w._enter_mini()
    w._fold.setCurrentTime(w._fold.duration())
    wait(510)
    assert w._replay and not w.grab().isNull()
    p.finish_brush.click()
    assert w._replay is None and w._painted.isNull()
    p.preview.click()
    settle()
    end_pass()
    assert w._replay
    end_pass()
    assert w._replay is None and w._painted.isNull()
    for mode in ("medium", "high", "low") * 10:
        choose("brush_power", mode)
    choose("brush_power", "high")
    settle()
    end_pass()
    assert w._replay
    p.eco.setChecked(True)
    assert w._replay is None and w._pending_painting is None
    assert not w._paint_layers and w._painted.isNull()
    print("Interrupted painting, holding a frame, mini, replay, finish and eco OK")
finally:
    w._shutdown()
    w.hide()
    settings.sync()
