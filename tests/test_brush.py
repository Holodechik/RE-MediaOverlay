import json
import tempfile
from pathlib import Path

import brush_art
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
    wait(50)
    assert w._art_pool.waitForDone(6000)
    wait(40)


def level(value):
    choice = w.settings_panel.controls["brush_detail"]
    choice.setCurrentIndex(choice.findData(value))
    assert w.brush_detail == settings.value("brush_detail") == value


def animate():
    assert w._drawing.state() == m.QAbstractAnimation.State.Running
    for _ in range(4):
        w._drawing.setCurrentTime(w._drawing.duration() // 2)
        assert not w.grab().isNull()
        w._drawing.setCurrentTime(w._drawing.duration())
    assert w._painted.isNull()


def song(name):
    w.on_media_update(
        {
            "available": True,
            "title": name,
            "artist": "Test",
            "album": "Demo",
            "duration": 90.0,
            "position": 12.0,
            "playing": False,
            "app_id": "test",
        }
    )


try:
    w.idle_timer.stop()
    w.position_timer.stop()
    assert w.brush_detail == "medium"
    p = w.settings_panel
    level("high")
    p._store_profile()
    level("low")
    p._restore_profile()
    assert w.brush_detail == "high"
    saved = json.loads(settings.value(p._profile_key()))
    del saved["brush_detail"]
    settings.setValue(p._profile_key(), json.dumps(saved))
    p._restore_profile()
    assert w.brush_detail == "medium"
    level("low")
    p.reset_visual_options()
    assert w.brush_detail == "medium"
    for language in ["ru", "en"]:
        w.set_language(language)
        p = w.settings_panel
        p.setAttribute(m.Qt.WidgetAttribute.WA_DontShowOnScreen)
        assert p.controls["brush_detail"].currentText() == (
            "Средняя" if language == "ru" else "Medium"
        )
        for mode in ("solid", "aurora", "gradient", "blur", "brush"):
            choice = p.controls["background_style"]
            choice.setCurrentIndex(choice.findData(mode))
            assert p.controls["brush_detail"].isEnabled() == (mode == "brush")
    print("Profiles, reset, languages and styles OK")
    image = m.QImage(144, 144, m.QImage.Format.Format_RGB32)
    with m.QPainter(image) as painter:
        gradient = m.QLinearGradient(0, 0, 144, 144)
        for t, c in [(0, "#223b91"), (0.5, "#f0789a"), (1, "#ffca87")]:
            gradient.setColorAt(t, m.QColor(c))
        painter.fillRect(image.rect(), gradient)
    song("A")
    wait(240)
    w._receive_cover(w._track_signature[:4], image)
    settle()
    images = []
    for detail in ("medium", "low", "high"):
        if detail != w.brush_detail:
            level(detail)
            settle()
        assert w._paint_key[-1] == detail
        animate()
        output = w._backdrop.toImage()
        assert output.size() == m.QSize(720, 400) and output not in images
        images.append(output)
    print("Three distinct renders with complete animated layers OK")
    identity = m.ArtworkHistory.identity(("B", "Test", "Demo", "test"))
    w._prepare_upcoming(w._track_signature[:4], image, identity)
    assert w._warm_pool.waitForDone(4000)
    wait(45)
    spec = w._background_spec(w._art_id(image), identity)[0]
    assert spec in w._background_cache
    song("B")
    w._receive_cover(w._track_signature[:4], image)
    assert not w._backdrop_rebuild_timer.isActive()
    assert w._backdrop.toImage() == w._background_cache[spec][-1]
    assert w._backdrop.toImage() != images[-1]
    animate()
    b = w._backdrop.toImage()
    w._enter_mini()
    w._fold.setCurrentTime(w._fold.duration())
    wait(500)
    w.preview_brush()
    settle()
    animate()
    assert w._backdrop.toImage() == b
    level("low")
    settle()
    animate()
    w._restore_idle()
    w._fold.setCurrentTime(0)
    wait(500)
    print("Same-album preload, mini playback, switching levels in mini OK")
    for mode in ("medium", "high", "low") * 10:
        level(mode)
        app.processEvents()
    level("high")
    settle()
    assert w._paint_key[-1] == "high" and w._backdrop.toImage() == b
    w.set_visual_option("eco", True)
    song("C")
    w._receive_cover(w._track_signature[:4], image)
    settle()
    assert w._painted.isNull() and w._drawing.state() == m.QAbstractAnimation.State.Stopped
    assert w._backdrop.toImage() != b
    for i in range(3):
        blank = m.QImage(1, 1, m.QImage.Format.Format_RGB32)
        blank.fill(m.QColor("white" if i % 2 else "black"))
        rect = m.QRectF(0.02, 0.25, 0.15, 0.4)
        one = brush_art.render(blank, rect, i, 66)
        assert one == brush_art.render(blank, rect, i, 66)
    # Two distinct covers that the old 48x48 key could not tell apart.
    original = m.QImage(480, 480, m.QImage.Format.Format_RGB32)
    original.fill(m.QColor("#415077"))
    variant = original.copy()
    variant.setPixelColor(26, 37, m.QColor("#425077"))
    x, y = [w._art_id(im) for im in (original, variant)]
    assert x != y and (x & ((1 << 64) - 1)) == (y & ((1 << 64) - 1))
    first, second = [w._background_spec(k)[0] for k in (x, y)]
    assert first != second
    img1 = brush_art.render(original, rect, first[0], 66)
    img2 = brush_art.render(variant, rect, second[0], 66)
    assert img1 != img2

    # Keep the random source constant: the geometry of the image alone
    # should also change the direction field for an identical colour set.
    import random

    from PySide6.QtGui import QTransform

    def grid(art):
        rng = random.Random(137)
        _, directions, anchors, *_, density = brush_art.analyse(art, rng)
        return brush_art.Flow(directions, anchors, density, rng).grid

    assert grid(image) != grid(image.transformed(QTransform().rotate(90)))
    assert grid(image) == grid(image.copy())
    print("Rapid changes, low power, deterministic mono art and pixel-level differentiation OK")
finally:
    w._shutdown()
    w.hide()
    settings.sync()
