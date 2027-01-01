"""Exercise the flyout with an isolated Qt profile and fake audio device."""

import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtTest import QTest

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

f = w.flyout
f.setAttribute(m.Qt.WidgetAttribute.WA_DontShowOnScreen)
w.hide()
w.auto_hide_fullscreen = False
w.audio_worker.submit = Mock()
w.worker.submit = Mock()
f.native.start = Mock()
f.native.dismiss = Mock()
f.native.media_key = Mock(return_value=True)
m.win_osd.supported = lambda: True
m.system_flyout.supported = lambda: True
left = m.Qt.MouseButton.LeftButton
area = app.primaryScreen().availableGeometry()
margin = m.system_flyout.HALO_MARGIN


def verify_halo():
    for frac in (0.07, 0.12, 0.16, 0.19, 0.23, 0.27, 0.34, 0.39):
        f.intro.setCurrentTime(round(f.intro.duration() * frac))
        image = f.grab().toImage()
        for x in (0, image.width() - 1):
            assert all(image.pixelColor(x, y).alpha() == 0 for y in range(image.height()))
        if frac == 0.19:
            # There is visible falloff outside the card, in the margin.
            x = margin - 5 if w.osd_position.endswith("l") else image.width() - margin + 4
            assert image.pixelColor(x, 63).alpha() > 0


def click(key):
    QTest.mouseClick(f, left, pos=f.actions[key].center() + m.QPoint(margin, 0))


def finish():
    f.fade.setCurrentTime(f.fade.duration())
    f.intro.setCurrentTime(f.intro.duration())
    assert f.alpha == 1 and f.progress == 1


def close():
    f._animate(False)
    if f.drop.kind:
        f.drop.motion.setCurrentTime(f.drop.motion.duration())
    else:
        f.fade.setCurrentTime(0)
    assert not f.isVisible()
    assert f.alpha == f.windowOpacity() == 0


def verify_first_frame():
    assert f.alpha == f.progress == f.windowOpacity() == 0
    assert f.fade.currentTime() == f.intro.currentTime() == 0
    image = f.grab().toImage().convertToFormat(m.QImage.Format.Format_RGBA8888)
    assert not any(image.constBits()[3::4]), "Old card visible before the pearl"
    assert f._bg is None


def verify_ink_reveal():
    pad = m.system_flyout.PAD
    w.options.update(ink_edges=True, ink_out=72)
    old_track = w._has_track
    for card in (False, True):
        w._has_track = card
        for corner in ("tl", "tr", "bl", "br"):
            w.osd_position = corner
            f.trigger()
            assert f.card == card
            width = f.panel_width
            bleed = f.geometry().adjusted(margin - pad, -pad, pad - margin, pad)
            if area.width() >= bleed.width() and area.height() >= bleed.height():
                assert area.contains(bleed)
            f.fade.setCurrentTime(f.fade.duration())
            f._step(0.65)
            f.grab()
            x = width - 32 if corner.endswith("r") else 32
            assert f.reveal.mask.contains(m.QPointF(x, -32))
            assert f.reveal.mask.contains(m.QPointF(x, f.height() + 32))
            f._step(0.999)
            f.grab()
            for px in (-pad + 1, width + pad - 1):
                for py in (-pad + 1, f.height() + pad - 1):
                    assert f.reveal.mask.contains(m.QPointF(px, py))
            finish()
            close()
    w._has_track = old_track
    w.set_visual_option("ink_edges", False)


def verify_reopen():
    # Model a late native expose while another volume event enters the queue.
    # The hidden snapshot must not be made opaque by either animation clock.
    f.setUpdatesEnabled(False)
    try:
        f.preview()
        f.audio(46, False, True)
        QTest.qWait(45)
        assert f.isVisible() and f.alpha == f.progress == f.windowOpacity() == 0
        assert f.fade.state() == f.intro.state() == m.QAbstractAnimation.State.Stopped
    finally:
        f.setUpdatesEnabled(True)
    f.repaint()
    verify_first_frame()
    assert f.fade.state() == f.intro.state() == m.QAbstractAnimation.State.Running
    f.fade.setCurrentTime(78)
    f.intro.setCurrentTime(78)
    pearl, opacity = f.reveal, f.windowOpacity()
    assert 0 < opacity < 1 and f._bg is None
    f._animate(False)
    f.drop.motion.setCurrentTime(298)
    assert f.drop.kind == "close" and not f.windowOpacity()
    f.audio(47, False, True)
    f.drop.motion.setCurrentTime(0)
    assert f.isVisible() and not f.drop.kind and f.reveal is pearl
    assert f.intro.currentTime() == f.fade.currentTime() == 78
    assert f.fade.state() == f.intro.state() == m.QAbstractAnimation.State.Running
    assert f.windowOpacity() == opacity
    finish()
    close()


try:
    f.enable(True)
    w.audio_worker.submit.assert_called_with("master_watch", True)
    f.audio(40, False, False)
    w.on_media_update({"available": False})
    assert not f.isVisible()
    f.audio(42, False, True)
    assert f.isVisible() and not f.card and f.panel_width == 64
    assert not w.isVisible()
    verify_first_frame()
    verify_halo()
    f.intro.setCurrentTime(190)
    f.audio(44, False, True)
    assert f.intro.currentTime() == 190
    finish()
    click("mute")
    w.audio_worker.submit.assert_called_with("master_mute")
    QTest.mousePress(f, left, pos=m.QPoint(margin + 32, 38))
    QTest.mouseRelease(f, left, pos=m.QPoint(margin + 32, 38))
    w.audio_worker.submit.assert_called_with("master_set", 100)
    assert f.level == 100
    close()
    f._native_shown()
    assert f.isVisible()
    verify_first_frame()
    f.native.dismiss.assert_called_once()
    finish()
    close()
    song = {
        "available": True,
        "artist": "Test",
        "title": "Demo",
        "app_id": "test",
        "duration": 60.0,
        "position": 1.0,
        "playing": False,
        "can_next": True,
        "can_previous": True,
    }
    assert not w.osd_on_change
    w.on_media_update(song)
    assert not f.isVisible()
    w.on_media_update({**song, "title": "Silent change", "app_id": "new"})
    assert not f.isVisible()
    w.settings_panel.osd_on_change.setChecked(True)
    assert w.osd_on_change and settings.value("osd_on_change", False, type=bool)
    w.on_media_update(song)
    assert f.isVisible() and f.card and not w.isVisible()
    verify_first_frame()
    finish()
    frame = f.grab().toImage()
    assert (
        min(frame.pixelColor(x, 62).alpha() for x in range(margin + 2, frame.width() - margin - 2))
        > 240
    )
    w.settings_panel.osd_on_change.setChecked(False)
    assert not w.osd_on_change
    geometry = f.geometry()
    w.on_media_update({"available": False})
    w.on_media_update({"available": False})
    assert f._gap.isActive() and f.isVisible() and f.geometry() == geometry and f.card
    w.on_media_update({**song, "title": "Keep the card"})
    assert not f._gap.isActive() and f.isVisible() and f.alpha == 1 and f.progress == 1
    assert f.geometry() == geometry and f.card
    w.on_media_update(song)
    click("next")
    w.worker.submit.assert_called_with("next")
    click("previous")
    w.worker.submit.assert_called_with("previous")
    click("toggle")
    w.worker.submit.assert_called_with("toggle")
    close()
    f.media(song)
    assert not f.isVisible()
    verify_reopen()
    for corner in ("tl", "tr", "bl", "br"):
        w.set_visual_option("osd_position", corner)
        f.preview()
        verify_first_frame()
        assert (f.x() + margin == area.x() + 18) == corner.endswith("l")
        assert (f.y() == area.y() + 18) == corner.startswith("t")
        f.fade.setCurrentTime(f.fade.duration())
        verify_halo()
        for stamp in (165, 415, 630, 860, f.intro.duration()):
            f.intro.setCurrentTime(stamp)
            image = f.grab().toImage()
            x = margin + 32 if corner.endswith("l") else f.width() - margin - 32
            assert image.pixelColor(x, 63).alpha() > 150
            if stamp == 165:
                assert image.pixelColor(f.width() // 2, 63).alpha() == 0
            if stamp == 415:
                assert image.pixelColor(f.width() - x, 63).alpha() == 0
        close()
    verify_ink_reveal()
    w.options["eco"] = True
    f.trigger()
    assert f.progress == 1
    finish()
    close()
    w.auto_hide_fullscreen = True
    w._is_fullscreen_foreground = lambda: True
    f.trigger()
    assert not f.isVisible()
    f.enable(False)
    f.audio(33, True, True)
    assert not f.isVisible()
    f.preview()
    finish()
    close()
    w.audio_worker.submit.assert_called_with("master_watch", False)
    # Switching from the compact volume bar to a media session during
    # warm-up must leave the right mask ready before the first visible frame.
    w.options.update(ink_edges=True, eco=False)
    w.position_timer.start(30000)
    f.ink_margin.clear_frame()
    w._has_track = False
    f.media({"available": False})
    w._prepare_flyout()
    compact = f.ink_margin._batch[0]
    for available in (True, False):
        w._has_track = available
        f.media(song if available else {"available": False})
        assert compact.is_set()
        assert w._render_pool.waitForDone(6000)
        app.processEvents()
        assert not f.isVisible()
        assert f.ink_margin.shape[0] == (418 if available else 64)
        assert f.ink_margin.layout_key == f.ink_margin._spec()
    w.position_timer.stop()
    endpoint = Mock()
    endpoint.GetMute.return_value = False
    endpoint.GetMasterVolumeLevelScalar.return_value = 0.72
    sessions = Mock()
    sessions.GetSpeakers.return_value = SimpleNamespace(id="fake", EndpointVolume=endpoint)
    changed = Mock()
    master = m.win_osd.MasterVolume(sessions, changed)
    master.command("master_watch", True)
    changed.assert_called_once_with(72, False, False)
    master.command("master_poll")
    assert changed.call_count == 1
    endpoint.GetMute.return_value = True
    master.command("master_poll")
    changed.assert_called_with(72, True, True)
    master.command("master_set", 110)
    endpoint.SetMasterVolumeLevelScalar.assert_called_once_with(1.0, None)
    endpoint.SetMute.assert_called_once_with(0, None)
    sessions.GetSpeakers.return_value = None
    master.command("master_read")
    master.command("master_set", 2)
    changed.assert_called_with(-1, False, False)
    master.close()
    print(
        "OK: shell signals, controls, intro, single continuous card, corners, eco mode, audio, exit"
    )
finally:
    w._shutdown()
