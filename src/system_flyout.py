"""A non-activating Windows media and master-volume flyout."""

from __future__ import annotations

import math
import random
import time

from PySide6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    Qt,
    QTimer,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QTransform,
)
from PySide6.QtWidgets import QApplication, QWidget

from ink_margin import PAD, InkMargin, paint_edges, silhouette
from ink_reveal import (
    DropLayer,
    FrameAnimation,
    clamp,
    paint_pearl,
    pearl_timing,
    smooth,
)
from win_osd import WindowsOSD, is_windows_11, supported

POSITIONS = {"tl": "Слева сверху", "tr": "Справа сверху", "bl": "Слева снизу", "br": "Справа снизу"}
ALIGN = Qt.AlignmentFlag
WHITE = QColor("#f8f9ff")
# Leave the outermost two pixels inside the work area on either side.
HALO_MARGIN = 16


def rounded(rect, radius):
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect), radius, radius)
    return path


class InkReveal:
    """One moving pearl, then overlapping, curved ribbons of paint."""

    def __init__(self, seed):
        rng = random.Random(str(seed))
        self.bands = []
        for i in (2, 1, 3, 0, 4):
            tips = [rng.uniform(-9, 6) for _ in range(31)]
            self.bands.append((i, rng.uniform(0, math.tau), rng.uniform(-0.19, 0.19), tips))

    def prepare(self, p, widget, t, colors):
        width = widget.panel_width
        flip = widget.owner.osd_position.endswith("r")
        mirror = QTransform()
        if flip:
            mirror.translate(width, 0.0)
            mirror.scale(-1, 1)
        travel = 1 - (1 - clamp(t / 0.31)) ** 3
        self.center = QPointF(-14 + 46 * travel, 63 + 9 * math.sin(math.pi * travel))
        self.scale = smooth(t / 0.16) * (1 - smooth((t - 0.26) / 0.26))
        # Fade all the way to zero before the transparent window boundary,
        # including the mirrored entry and the 64 px volume-only card.
        room = HALO_MARGIN + min(self.center.x(), width - self.center.x()) - 1
        self.radius = min(46.0, room / max(self.scale, 0.001))
        self.width = width
        self.glow = colors
        self.flip = mirror
        self.t = t
        self.angle = 680 * t + widget.intro.currentTime() * 0.18
        self.fronts = []
        mask = QPainterPath()
        mask.setFillRule(Qt.FillRule.WindingFill)
        ink = widget.owner.ink_edges_active
        # The card and its outer paint share this mask in panel coordinates.
        # Run the tips past the full bleed, even with the most negative tilt.
        overshoot = PAD + 20 if ink else 67
        for j, (i, phase, tilt, tips) in enumerate(self.bands):
            u = clamp((t - 0.235 - j * 0.041) / 0.596)
            if u <= 0:
                continue
            advance = u * (0.55 + 0.45 * u * (3.0 - 2.0 * u))
            spread = smooth(u / 0.37)
            start = 32.0 - (32 + overshoot if ink else 60) * spread
            end = 32.0 + (width + overshoot - 32) * advance
            half = 1 + 19 * spread
            # Fan the outer strokes away from the controls. A second ellipse
            # would uncover the fringe late and leave horizontal cuts between.
            fan = overshoot * smooth((u - 0.06) / 0.31) if ink else 0
            above = half + (fan if i == 0 else 0)
            below = half + (fan if i == 4 else 0)

            def wave(x, spread=spread, i=i, phase=phase):
                q = clamp(x / width) if ink else x / width
                return 63 + spread * ((i - 2) * 26 + 4 * math.sin(phase + q * 4.5) + 9 * (q - 0.5))

            band = QPainterPath(QPointF(start, wave(start) - above))
            for k in range(1, 17):
                x = start + (end - start) * k / 16
                band.lineTo(x, wave(x) - above)
            wet = QPainterPath()
            for k, bristle in enumerate(tips):
                v = 2 * k / (len(tips) - 1) - 1
                x = end + spread * (bristle + 14 * (1 - v * v) + v * tilt * 42)
                point = QPointF(x, wave(x) + v * (above if v < 0 else below))
                band.lineTo(point)
                if k:
                    wet.lineTo(point)
                else:
                    wet.moveTo(point)
            for k in range(16, -1, -1):
                x = start + (end - start) * k / 16
                band.lineTo(x, wave(x) + below)
            if ink:
                band.quadTo(start - 48 * spread, wave(start), start, wave(start) - above)
            band.closeSubpath()
            mask.addPath(band)
            if u < 1:
                self.fronts.append((wet, spread * (1 - smooth((u - 0.8) / 0.2))))
        if t >= 0.235:
            r = 20 * smooth((t - 0.235) / 0.07)
            mask.addEllipse(self.center, r, r)
        self.mask = mirror.map(mask)
        p.setClipPath(self.mask)
        return not mask.isEmpty()

    def paint_tips(self, p):
        p.save()
        p.setTransform(self.flip, True)
        a, b, _c = self.glow
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
        for line, strength in self.fronts:
            for size, amount in ((10, 0.11), (4, 0.17), (1, 0.34)):
                p.setOpacity(strength * amount)
                p.setPen(
                    QPen(
                        a.lighter(124),
                        size,
                        Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap,
                        Qt.PenJoinStyle.RoundJoin,
                    )
                )
                p.drawPath(line)
            p.setPen(QPen(b.lighter(123), 1.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for i in range(1, line.elementCount(), 3):
                point = line.elementAt(i)
                p.setOpacity(strength * 0.36)
                p.drawLine(
                    QPointF(point.x - 13, point.y), QPointF(point.x + 3 + i % 9, point.y - 0.9)
                )
        p.restore()

    def finish(self, p):
        p.save()
        p.setClipRect(QRectF(0, 0, self.width, 126), Qt.ClipOperation.IntersectClip)
        self.paint_tips(p)
        p.restore()
        if self.scale > 0.001:
            p.save()
            p.setTransform(self.flip, True)
            p.setOpacity(self.scale)
            p.translate(self.center)
            p.scale(self.scale, self.scale)
            paint_pearl(p, self.glow, self.radius, self.angle)
            p.restore()


class SystemFlyout(QWidget):
    """The OS keeps handling media keys. Only explicit clicks submit commands."""

    def __init__(self, owner, ui_icon, transport_icon, logo, translate):
        flags = Qt.WindowType
        super().__init__(
            None,
            flags.Tool
            | flags.FramelessWindowHint
            | flags.WindowStaysOnTopHint
            | flags.WindowDoesNotAcceptFocus
            | flags.NoDropShadowWindowHint,
        )
        self.owner = owner
        self.ink_margin = InkMargin(self, owner, HALO_MARGIN)
        self.drop = DropLayer(self, owner, HALO_MARGIN)
        self.logo = logo
        self.translate = translate
        self.setWindowTitle("RE:MediaOverlay • Media")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.icons = {k: transport_icon(k, WHITE) for k in ("previous", "play", "pause", "next")}
        self.icons.update({k: ui_icon(k) for k in ("volume-2", "volume-x")})
        self.actions = {
            "mute": QRect(11, 4, 42, 30),
            "level": QRect(9, 31, 46, 68),
            "previous": QRect(181, 10, 46, 46),
            "toggle": QRect(238, 10, 46, 46),
            "next": QRect(295, 10, 46, 46),
            "open": QRect(364, 8, 46, 36),
        }
        self.native = WindowsOSD(self)
        self.companion = is_windows_11()
        self.native.appeared.connect(self._native_shown)
        self.native.media_card.connect(self._unconfirmed_media)
        self.active = False
        self.level = -1
        self.muted = False
        self.hovered = self.pressed = ""
        self.previewing = False
        self.writes = QTimer(self)
        self.writes.setSingleShot(True)
        self.writes.setInterval(35)
        self.writes.timeout.connect(self._send_level)
        self.expire = QTimer(self)
        self.expire.setSingleShot(True)
        self.expire.timeout.connect(self._timeout)
        self.fade = FrameAnimation(self, self.owner)
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.setDuration(190)
        self.fade.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.fade.valueChanged.connect(self._paint_opacity)
        self.fade.finished.connect(self._fade_done)
        self.intro = FrameAnimation(self, self.owner)
        self.intro.setStartValue(0.0)
        self.intro.setEndValue(1.0)
        self.intro.valueChanged.connect(self._step)
        self.drop.motion.finished.connect(self._resume_reveal)
        self.reveal = None
        self.progress = 1.0
        self._awaiting_frame = False
        self.last_trigger = -100.0
        self.last_native = -100.0
        self._quiet_until = 0.0
        self._song = None
        self._playing = False
        self._gap = QTimer(self)
        self._gap.setSingleShot(True)
        self._gap.timeout.connect(self._end_gap)
        self._last_labels = ("", "")
        self._strokes = []
        self._initialized = False
        self._paint_opacity(0.0)
        self._art_key = None
        self._art = None
        self._bg_key = None
        self._bg = self._previous_bg = self._display_bg = None
        self.blend = FrameAnimation(self, self.owner)
        self.blend.setStartValue(0.0)
        self.blend.setEndValue(1.0)
        self.blend.setDuration(640)
        self.blend.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.blend.valueChanged.connect(self._mix_frame)
        self.blend.finished.connect(self._blend_done)

    def enable(self, enabled):
        self.active = bool(enabled and supported())
        if self.active:
            if self.native.can_replace:
                self.native.start()
            self.owner.audio_worker.submit("master_watch", True)
        else:
            self.stop()
            self.owner.audio_worker.submit("master_watch", False)

    def stop(self):
        self.active = False
        self.last_trigger = self.last_native = -100.0
        self.native.stop()
        self.writes.stop()
        self.expire.stop()
        self.fade.stop()
        self.intro.stop()
        self.alpha = 0.0
        self.hide()
        self.previewing = False
        self.pressed = self.hovered = ""

    def audio(self, level, muted, changed):
        if not self.active and not self.previewing:
            return
        if self.pressed != "level" and not self.writes.isActive():
            self.level, self.muted = level, muted
        if changed and self.active:
            self.trigger()
        elif self.isVisible():
            self.update()

    def _end_gap(self):
        if not self.owner._has_track:
            self._song = None
            self._art = self._art_key = None
            if self.isVisible():
                self._place()
                self.update()

    def media(self, data):
        identity = None
        available = data.get("available")
        if self._song and self.isVisible() and not available:
            # Browser and music apps can briefly remove their media session
            # while skipping. Keep the current card and its original geometry.
            if not self._gap.isActive():
                self._gap.start(2100)
                self._animate(True)
                self._arm()
            return
        self._gap.stop()
        if available:
            identity = tuple(data.get(k) for k in ("app_id", "artist", "title", "album"))
            self._last_labels = (self.owner.title_label.text(), self.owner.artist_label.text())
        playing = bool(data.get("playing"))
        resized = bool(identity) != bool(self._song)
        switched = identity != self._song
        if switched:
            # A new source may publish paused metadata before playback.
            self._quiet_until = time.monotonic() + 1.3
        playback = playing != self._playing and time.monotonic() >= self._quiet_until
        changed = self._initialized and identity and (switched or playing != self._playing)
        self._initialized = True
        self._song, self._playing = identity, playing
        if changed and self.active and (self.owner.osd_on_change or playback):
            self.trigger()
        elif self.isVisible():
            if changed:
                self._animate(True)
                self._arm()
            self._place()
            self.update()
        elif resized and self.owner.ink_edges_active:
            self.owner._prepare_flyout()

    def _unconfirmed_media(self):
        if self.owner.osd_on_change or self.native.media_key():
            self.trigger()

    def _native_shown(self):
        if not self.active:
            return
        self.last_native = time.monotonic()
        if self.native.media_key() or self.last_native - self.last_trigger < 0.65:
            self.trigger()
        # A USB dial can change volume without a virtual key. A matching
        # endpoint notification will confirm this was an audio flyout.
        self.owner.audio_worker.submit("master_read")

    def trigger(self):
        if not self.active or self.owner._shutdown_done:
            return
        self.last_trigger = time.monotonic()
        if self.last_trigger - self.last_native < 0.85:
            self.native.dismiss()
        if self.owner.auto_hide_fullscreen and self.owner._is_fullscreen_foreground():
            return
        self._present()

    def preview(self):
        self.previewing = True
        if not self.active:
            self.owner.audio_worker.submit("master_watch", True)
        self._present()

    def _place(self):
        screen = QApplication.primaryScreen()
        if not screen:
            return
        area = screen.availableGeometry()
        self.card = bool(self.owner._has_track or self.previewing or self._gap.isActive())
        self.panel_width = 418 if self.card else 64
        width = self.panel_width + 2 * HALO_MARGIN
        if self.width() != width or self.height() != 126:
            self.setFixedSize(width, 126)
        edge = self.owner.osd_position
        # Reserve space for the actual bleed, not just the pearl's halo.
        # Split the available space evenly if the work area is unusually small.
        inset = 18
        if self.owner.ink_edges_active:
            inset = min(PAD, max(24, self.owner.options["ink_out"] + 4))
        dx = max(0, min(inset - HALO_MARGIN, (area.width() - self.width()) // 2))
        dy = max(0, min(inset, (area.height() - self.height()) // 2))
        # On a narrow display or at high DPI, leave the bottom center free
        # for the Windows 11 volume indicator. All sizes here are logical.
        if self.companion and edge.startswith("b") and area.width() // 2 - width - dx < 175:
            dy = min(dy + 92, max(0, (area.height() - self.height()) // 2))
        x = area.right() + 1 - self.width() - dx if edge.endswith("r") else area.left() + dx
        y = area.bottom() + 1 - self.height() - dy if edge.startswith("b") else area.top() + dy
        target = QPoint(max(area.left(), x), max(area.top(), y))
        if self.pos() != target:
            self.move(target)

    def _step(self, progress):
        finished = self.progress < 1 <= progress
        self.progress = progress
        self.update()
        if finished and self.owner.ink_edges_active:
            self.ink_margin.sync()

    def _present(self):
        opening = not self.isVisible()
        if opening:
            self.owner.record_event("flyout")
            # A layered window may still hold the previous track's last frame.
            # Reset both timelines before moving or exposing its native surface.
            self._awaiting_frame = True
            self._paint_opacity(0.0)
            self.fade.stop()
            self.fade.setDirection(QAbstractAnimation.Direction.Forward)
            self.fade.setCurrentTime(0)
            self.intro.stop()
            self.intro.setCurrentTime(0)
            self.reveal = None if self.owner.options["eco"] else InkReveal(self._song)
            self.progress = 1.0 if self.reveal is None else 0.0
        self._place()
        if opening:
            if self.reveal is not None:
                pearl_timing(self.intro, 860 if self.card else 540, 310 if self.card else 255)
            self.show()
            self.raise_()
            # Request one cheap transparent paint. If the platform delays the
            # first expose, the animation clock waits for that paint as well.
            if self._awaiting_frame:
                self.repaint()
            self.owner._sync_edge_clock()
            self.ink_margin.prepare(self.owner._edge_time)
        elif not self._awaiting_frame:
            self._animate(True)
            self._arm()
            self.update()

    def _arm(self):
        self.expire.start(
            self.owner.options["osd_duration"] * 1000
            + (self.intro.duration() - self.intro.currentTime() if self.progress < 1 else 0)
        )

    def _timeout(self):
        if (
            self.underMouse()
            or self.pressed
            or self._gap.isActive()
            or (self.card and self.owner._cover_timeout.isActive())
            or self.blend.state() == QAbstractAnimation.State.Running
        ):
            self._arm()
        else:
            self._animate(False)

    def _animate(self, show):
        if self._awaiting_frame:
            return
        if self.drop.kind:
            if show:
                self.drop.reverse()
                if not self.drop.kind:
                    self._resume_reveal()
            return
        if not show and self.isVisible() and self.alpha > 0 and not self.owner.options["eco"]:
            for animation in (self.fade, self.intro):
                if animation.state() == QAbstractAnimation.State.Running:
                    animation.pause()
            self.expire.stop()
            self.drop.start("close", done=self._close_done)
            return
        self.fade.setDirection(
            QAbstractAnimation.Direction.Forward if show else QAbstractAnimation.Direction.Backward
        )
        if self.fade.state() != QAbstractAnimation.State.Running and self.alpha != float(show):
            self.fade.start()

    def _resume_reveal(self):
        if self.isVisible():
            for animation in (self.fade, self.intro):
                if animation.state() == QAbstractAnimation.State.Paused:
                    animation.resume()

    def _close_done(self):
        self.fade.stop()
        self.intro.stop()
        self.alpha = 0.0
        self._fade_done()

    def _paint_opacity(self, value):
        self.alpha = float(value)
        self.setWindowOpacity(self.alpha)

    def _fade_done(self):
        if self.alpha == 0.0:
            self.hide()
            self.hovered = self.pressed = ""
            self.previewing = False
            if not self.active:
                self.owner.audio_worker.submit("master_watch", False)

    def enterEvent(self, event):
        self._animate(True)
        self.expire.stop()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hovered = ""
        if self.isVisible():
            self._arm()
        self.update()
        super().leaveEvent(event)

    def _enabled(self, key):
        if key in ("mute", "level"):
            return self.level >= 0
        if key in ("previous", "next", "toggle"):
            return self.owner._has_track and self.owner._capabilities.get("can_" + key, True)
        return True

    def hit(self, point):
        point = point - QPoint(HALO_MARGIN, 0)
        if not 0 <= point.x() < self.panel_width:
            return ""
        for key, rect in self.actions.items():
            if rect.contains(point):
                return key if self._enabled(key) else ""
        return "open" if self.card and point.x() >= 64 else ""

    def _set_level(self, value):
        if self.level < 0:
            return
        level = max(0, min(100, round(value)))
        if level != self.level or (level and self.muted):
            self.level = level
            if level > 0:
                self.muted = False
            if not self.writes.isActive():
                self.writes.start()
            self.update()
            self._arm()

    def _send_level(self):
        self.writes.stop()
        self.owner.audio_worker.submit("master_set", self.level)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self.owner.open_settings()
            self._animate(False)
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pt = event.position().toPoint()
        self.pressed = self.hit(pt)
        if self.pressed == "level":
            self._set_level((91 - pt.y()) * 100 / 53)
        self.update()

    def mouseMoveEvent(self, event):
        pt = event.position().toPoint()
        key = self.hit(pt)
        if self.pressed == "level":
            self._set_level((91 - pt.y()) * 100 / 53)
        if key != self.hovered:
            self.hovered = key
            self.setCursor(Qt.CursorShape.PointingHandCursor if key else Qt.CursorShape.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        key, self.pressed = self.pressed, ""
        if key == "level" and self.writes.isActive():
            self._send_level()
        if key and key == self.hit(event.position().toPoint()):
            if key == "open":
                self.owner._show_overlay()
                self._animate(False)
            elif key == "mute":
                self.owner.audio_worker.submit("master_mute")
            elif key == "toggle":
                self.owner._toggle_playback()
            elif key in ("next", "previous"):
                self.owner.worker.submit(key)
        self._arm()
        self.update()

    def wheelEvent(self, event):
        if event.angleDelta().y():
            self._set_level(self.level + event.angleDelta().y() / 60)
        event.accept()

    def _text(self, p, box, text, size, color, bold=False, center=False):
        font = QFont("Segoe UI")
        font.setPixelSize(size)
        font.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
        p.setFont(font)
        p.setPen(color)
        label = p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, box.width())
        p.drawText(
            box, ALIGN.AlignVCenter | (ALIGN.AlignHCenter if center else ALIGN.AlignLeft), label
        )

    def _brush_background(self, p, step):
        # Five overlapping passes reveal only the new glass. The previous
        # frame stays fully opaque under the bristles and the controls.
        width = self.panel_width
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        tint = self.owner.panel_colors()[1]
        for j, (row, bend, fibers) in enumerate(self._strokes):
            u = clamp((step - 0.053 * j) / 0.75)
            if u <= 0:
                continue
            reverse = row % 2 == 1
            base = 13 + row * 25
            tip = -19 + (width + 40) * u

            def point(x, offset, base=base, bend=bend, reverse=reverse):
                return QPointF(
                    width - x if reverse else x,
                    base + offset + bend * math.sin(math.pi * x / width),
                )

            band = QPainterPath(point(-3, -20))
            for k in range(1, 10):
                band.lineTo(point(tip * k / 9, -20))
            wet = QPainterPath()
            for k, fiber in enumerate(fibers):
                t = k / (len(fibers) - 1)
                x = tip + fiber + 6 * math.sin(math.pi * t)
                y = 40 * t - 20
                band.lineTo(point(x, y))
                if k % 2:
                    wet.moveTo(point(x - 17, y))
                    wet.lineTo(point(x + 3, y + 0.5))
            for k in range(9, -1, -1):
                band.lineTo(point(tip * k / 9, 20))
            band.lineTo(point(-3, 20))
            band.closeSubpath()
            p.save()
            p.setClipPath(band)
            p.drawPixmap(0, 0, self._bg)
            p.restore()
            if 0 < u < 1:
                tint.setAlpha(round(104 * math.sin(math.pi * u)))
                p.setPen(QPen(tint, 1.15))
                p.drawPath(wet)

    def _mix_frame(self, opacity):
        if self._previous_bg is None:
            return
        if opacity <= 0.0:
            self._display_bg = self._previous_bg
        elif opacity >= 1.0:
            self._display_bg = self._bg
        else:
            if self._display_bg is self._previous_bg or self._display_bg is self._bg:
                self._display_bg = QPixmap(self._bg.size())
                self._display_bg.setDevicePixelRatio(self._bg.devicePixelRatio())
            with QPainter(self._display_bg) as p:
                p.drawPixmap(0, 0, self._previous_bg)
                if self.owner.options["eco"]:
                    p.setOpacity(opacity)
                    p.drawPixmap(0, 0, self._bg)
                else:
                    self._brush_background(p, opacity)
        self.update()
        if self.owner.ink_edges_active:
            self.ink_margin.refresh_fringe()

    def _blend_done(self):
        self._display_bg = self._bg
        self._previous_bg = None

    def hideEvent(self, event):
        self.drop.release()
        # Releasing the closing snapshot restores its original window opacity.
        # Leave the hidden surface transparent, including on an immediate reopen.
        self._awaiting_frame = False
        self.expire.stop()
        self.fade.stop()
        self.intro.stop()
        self._paint_opacity(0.0)
        if self._gap.isActive():
            self._gap.stop()
            self._song = None
        self._art = self._art_key = None
        self.blend.stop()
        self._bg_key = self._bg = self._previous_bg = self._display_bg = None
        super().hideEvent(event)
        self.owner._sync_edge_clock()

    def _sync_background(self):
        owner = self.owner
        surface, accent = owner.panel_colors()
        ratio = self.devicePixelRatioF()
        key = (owner._backdrop.cacheKey(), surface.rgba(), accent.rgba(), ratio, self.panel_width)
        if key == self._bg_key or (owner._backdrop.isNull() and self._bg is not None):
            return
        # The base is opaque so two SourceOver draws give a true crossfade.
        # Controls, text, and the animated edges stay on separate live layers.
        # QSize uses Qt's own half-pixel rounding. At 125% a Python round()
        # would leave a one-pixel transparent line between the panel and ink.
        rect = QRect(0, 0, 418, 126)
        new = QPixmap(rect.size() * ratio)
        new.setDevicePixelRatio(ratio)
        new.fill(QColor("#171a27"))
        with QPainter(new) as p:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            if not owner._backdrop.isNull():
                p.drawPixmap(rect, owner._backdrop)
            dark = QLinearGradient(0, 0, self.panel_width, 126)
            dark.setColorAt(0, QColor(surface.red(), surface.green(), surface.blue(), 176))
            dark.setColorAt(1, QColor(11, 13, 22, 223))
            p.fillRect(rect, dark)
            sheen = QRadialGradient(QPointF(59, 0), 240)
            sheen.setColorAt(0, QColor(accent.red(), accent.green(), accent.blue(), 46))
            sheen.setColorAt(1, QColor(accent.red(), accent.green(), accent.blue(), 0))
            p.fillRect(rect, sheen)
        # Keep the actual composited frame on a rapid skip. Clip the result
        # only once, so the opacity at the rounded corners also stays stable.
        old = self._display_bg
        self.blend.stop()
        self._bg, self._bg_key, self._previous_bg = new, key, old
        if old is None:
            self._display_bg = new
        if old is not None:
            rng = random.Random(str(self._song))
            self._strokes = [
                (row, rng.uniform(-6.0, 6.0), [rng.uniform(-8.0, 7.0) for _ in range(24)])
                for row in (2, 1, 3, 0, 4)
            ]
            self.blend.setDuration(280 if owner.options["eco"] else 740)
            self.blend.start()

    def paintEvent(self, event):
        if self._awaiting_frame:
            with QPainter(self) as p:
                p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
                p.fillRect(self.rect(), Qt.GlobalColor.transparent)
            self._awaiting_frame = False
            if self.reveal is not None:
                self.intro.start()
            self._animate(True)
            self._arm()
            self.update()
            return
        # Build the card during the pearl's hold, before the first brush stroke.
        if self.progress >= 0.17:
            self._sync_background()
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.translate(HALO_MARGIN, 0)
            if self.progress < 1 and self.reveal is not None:
                colors = self.owner._target_colors or self.owner._pool_colors or []
                accent = self.owner.panel_colors()[1]
                if self.owner._pending_theme is not None:
                    accent = self.owner._pending_theme[1]
                tones = [accent] + list(colors) + [accent.lighter(128), accent.darker(155)]
                p.save()
                if self.reveal.prepare(p, self, self.progress, tones[:3]):
                    self._content(p)
                p.restore()
                self.reveal.finish(p)
                if self.owner.ink_edges_active:
                    self.ink_margin.sync()
            else:
                self._content(p)

    def _content(self, p):
        owner = self.owner
        surface, accent = owner.panel_colors()
        rect = QRectF(0.5, 0.5, self.panel_width - 1, self.height() - 1)
        if owner.ink_edges_active:
            rect = QRectF(0, 0, self.panel_width, self.height())
        panel = silhouette(rect, owner.ink_edges_active, 21)
        p.save()
        if owner.ink_edges_active:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setClipRect(QRectF(0, 0, self.panel_width, self.height()), Qt.ClipOperation.IntersectClip)
        if not owner.ink_edges_active:
            p.setClipPath(panel, Qt.ClipOperation.IntersectClip)
        p.drawPixmap(0, 0, self._display_bg)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.card:
            owner.paint_playhead(
                p, rect.width(), rect.height(), shade=True, bleed=int(owner.ink_edges_active)
            )
            self._artwork(p, surface, accent)
        p.restore()
        paint_edges(p, owner, rect, panel, self)
        if self.hovered == "mute":
            p.fillPath(rounded(QRectF(17, 4, 30, 30), 15), QColor(255, 255, 255, 34))
        self.icons["volume-x" if self.muted or self.level <= 0 else "volume-2"].paint(
            p, QRect(22, 9, 20, 20)
        )
        level = max(0, self.level)
        tone = QColor("#9196ab") if self.muted else accent
        y = 91 - 53 * level / 100.0
        p.setPen(QPen(QColor(255, 255, 255, 47), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(32, 38), QPointF(32, 91))
        if level:
            p.setPen(QPen(tone, 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(32, y), QPointF(32, 91))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(WHITE)
        p.drawEllipse(QPointF(32, y), 5.5, 5.5)
        self._text(
            p, QRect(0, 98, 64, 23), str(level) if self.level >= 0 else "—", 14, WHITE, True, True
        )
        if not self.card:
            return
        for action in ("previous", "toggle", "next"):
            box = self.actions[action]
            name = ("pause" if owner._was_playing else "play") if action == "toggle" else action
            p.save()
            if not self._enabled(action):
                p.setOpacity(0.4)
            p.setPen(Qt.PenStyle.NoPen)
            middle = action == "toggle"
            if middle or self.hovered == action:
                p.setBrush(
                    accent.lighter(113)
                    if middle and self.hovered == action
                    else accent
                    if middle
                    else QColor(255, 255, 255, 35)
                )
                inset = 4 if middle else 6
                p.drawEllipse(box.adjusted(inset, inset, -inset, -inset))
            icon = self.icons[name]
            if middle:
                # Use dark ink on the bright action button.
                pix = icon.pixmap(48, 48)
                with QPainter(pix) as mask:
                    mask.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
                    mask.fillRect(pix.rect(), QColor("#191826"))
                p.drawPixmap(box.adjusted(11, 11, -11, -11), pix)
            else:
                icon.paint(p, box.adjusted(12, 12, -12, -12))
            p.restore()
        p.save()
        p.setOpacity(1.0 if self.hovered == "open" else 0.85)
        p.translate(368, 18)
        p.scale(1.04, 1.04)
        p.setBrush(accent)
        self.logo(p)
        p.restore()
        title = owner.title_label.text() if owner._has_track else "RE:MediaOverlay"
        artist = (
            owner.artist_label.text() if owner._has_track else self.translate("Ожидание музыки…")
        )
        if self._gap.isActive():
            title, artist = self._last_labels
        self._text(p, QRect(187, 60, 215, 26), title, 17, WHITE, True)
        self._text(p, QRect(187, 86, 215, 22), artist, 13, QColor(235, 236, 255, 195))

    def _artwork(self, p, surface, accent):
        owner = self.owner
        artbox = QRect(72, 15, 96, 96)
        p.fillPath(rounded(artbox.translated(0, 3), 13), QColor(0, 0, 0, 75))
        p.save()
        p.setClipPath(rounded(artbox, 13), Qt.ClipOperation.IntersectClip)
        if (
            owner._has_track
            and not owner._cover_pixmap.isNull()
            and owner._cover_data_hash is not None
        ):
            key = owner._cover_pixmap.cacheKey()
            if self._art_key != key:
                self._art = owner._square(owner._cover_pixmap, 192)
                self._art_key = key
            p.drawPixmap(artbox, self._art)
        elif self._art is not None and (self._gap.isActive() or owner._cover_timeout.isActive()):
            p.drawPixmap(artbox, self._art)
        else:
            self._art = self._art_key = None
            p.fillRect(artbox, surface)
            p.translate(83, 49)
            p.setBrush(accent)
            p.scale(1.95, 1.95)
            self.logo(p)
        p.restore()
