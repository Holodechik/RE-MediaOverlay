"""Paint a liquid pearl and reveal the live player with outward brush strokes."""

from __future__ import annotations

import math
import random

from PySide6.QtCore import (
    QAbstractAnimation,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
)
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from ink_margin import PAD, paint_fringe


class FrameAnimation(QVariantAnimation):
    """Limit visual updates without stretching time or dropping either endpoint."""

    def __init__(self, parent, owner):
        self._owner = owner
        self._bucket = None
        self._seeking = False
        super().__init__(parent)

    def setCurrentTime(self, ms):
        self._seeking = True
        try:
            super().setCurrentTime(ms)
        finally:
            self._seeking = False

    def updateCurrentTime(self, ms):
        limit = self._owner.render_fps
        if limit != "auto" and not self._seeking and 0 < ms < self.duration():
            bucket = (limit, ms * int(limit) // 1000)
            if bucket == self._bucket:
                return
            self._bucket = bucket
        else:
            self._bucket = None
        super().updateCurrentTime(ms)


def clamp(value):
    return min(1.0, max(0.0, value))


def smooth(value):
    t = clamp(value)
    return t * t * (3 - 2 * t)


def paint_pearl(p, colors, radius, angle):
    a, b, c = colors
    p.setPen(Qt.PenStyle.NoPen)
    halo = QRadialGradient(0.0, 0.0, radius)
    for stop, alpha in ((0, 233), (0.35, 136), (0.7, 37), (1.0, 0)):
        col = QColor(a)
        col.setAlpha(alpha)
        halo.setColorAt(stop, col)
    p.setBrush(halo)
    p.drawEllipse(QPointF(), radius, radius)
    iris = QConicalGradient(QPointF(-3, 3), angle)
    for stop, tint in (
        (0.0, a),
        (0.19, b.lighter(140)),
        (0.38, a.lighter(150)),
        (0.65, c),
        (0.83, b),
        (1.0, a),
    ):
        iris.setColorAt(stop, tint)
    p.setBrush(iris)
    p.drawEllipse(QPointF(), 20, 20)
    shine = QRadialGradient(-7.0, -8.0, 29.0)
    shine.setColorAt(0.0, QColor(255, 255, 255, 212))
    shine.setColorAt(0.46, QColor(255, 255, 255, 26))
    shine.setColorAt(0.84, QColor(35, 12, 56, 89))
    shine.setColorAt(1.0, QColor(255, 255, 255, 133))
    p.setBrush(shine)
    p.setPen(QPen(QColor(255, 255, 255, 139), 0.85))
    p.drawEllipse(QPointF(), 20, 20)
    p.setBrush(QColor(255, 255, 255, 194))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QPointF(-7, -9), 3.7, 2.4)


def tone(color, alpha):
    result = QColor(color)
    result.setAlpha(round(255 * clamp(alpha)))
    return result


class Stroke:
    """One curved stroke in the expanding fan. The bristle lengths stay fixed."""

    def __init__(self, rng, index, count):
        step = math.tau / count
        self.angle = step * (index + rng.uniform(-0.07, 0.07))
        self.spread = step * rng.uniform(0.66, 0.83)
        self.delay = rng.uniform(0.225, 0.335) + 0.033 * (index % 2)
        self.duration = rng.uniform(0.505, 0.615)
        self.skew = rng.uniform(-0.095, 0.095)
        self.swing = rng.uniform(-0.06, 0.06)
        self.fibers = []
        for k in range(35):
            t = k / 17 - 1
            variation = rng.uniform(-0.027, 0.023) + rng.choice((0.0, 0.0, 0.0, 0.027))
            self.fibers.append((t, self.skew * t - 0.055 * t * t + variation))

    def paint(self, mask, p, radius_x, radius_y, twist, time, ink):
        u = clamp((time - self.delay) / self.duration)
        if u <= 0:
            return
        extent = 1.69 * smooth(u)
        lead_scale = smooth(u / 0.31)
        if u == 1 and getattr(self, "_finished_size", None) == (radius_x, radius_y, twist):
            mask.fillPath(self._finished_path, Qt.GlobalColor.white)
            return

        def point(r, side):
            turn = max(0.0, 1 - r)
            angle = (
                self.angle + twist * turn * turn + self.swing * math.sin(3 * r) + side * self.spread
            )
            # Start round, then follow the aspect ratio of the actual glass.
            rx = radius_y + (radius_x - radius_y) * (0.12 + 0.88 * smooth(r / 0.86))
            return QPointF(rx * r * math.cos(angle), radius_y * r * math.sin(angle))

        path = QPainterPath(QPointF())
        for i in range(1, 13):
            path.lineTo(point(extent * i / 12, -1))
        wet = QPainterPath()
        bristles = QPainterPath()
        for k, (side, lead) in enumerate(self.fibers):
            r = extent + lead * lead_scale
            tip = point(r, side)
            path.lineTo(tip)
            if k:
                wet.lineTo(tip)
            else:
                wet.moveTo(tip)
            if k % 3 == 1:
                bristles.moveTo(point(r * 0.91, side))
                bristles.lineTo(point(r * 1.015, side))
        for i in range(12, 0, -1):
            path.lineTo(point(extent * i / 12, 1))
        path.closeSubpath()
        if u == 1:
            self._finished_size = (radius_x, radius_y, twist)
            self._finished_path = path
        mask.fillPath(path, Qt.GlobalColor.white)
        shine = smooth(u / 0.2) * (1 - smooth((u - 0.56) / 0.38))
        if shine <= 0.001:
            return
        wash = QLinearGradient(point(0.64 * extent, 0), point(extent, 0))
        wash.setColorAt(0, tone(ink, 0))
        wash.setColorAt(1, tone(ink, 0.29 * shine))
        p.fillPath(path, wash)
        for width, alpha in ((8, 0.09), (2, 0.26)):
            p.setPen(
                QPen(
                    tone(ink, alpha * shine),
                    width,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
            )
            p.drawPath(wet)
        p.setPen(QPen(tone(ink.lighter(124), 0.38 * shine), 1.0))
        p.drawPath(bristles)


def brush_pattern(width):
    rng = random.Random()
    count = 18 if width < 920 else 22
    strokes = [Stroke(rng, i, count) for i in range(count)]
    return strokes, rng.choice((-1, 1)) * rng.uniform(0.58, 0.8)


def paint_fan(p, image, strokes, twist, ink, t, cx, cy, pad, scale=1.0, clip=None):
    """Use the same fibres, wet pigment and glow in either direction of travel."""
    if t >= 0.95:
        # The central ellipse now covers all four corners, including the bleed.
        image.fill(Qt.GlobalColor.white)
        return
    image.fill(0)
    p.save()
    if clip is not None:
        p.setClipPath(clip)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
    with QPainter(image) as mask:
        mask.setRenderHint(QPainter.RenderHint.Antialiasing)
        mask.translate(cx + pad, cy + pad)
        mask.setPen(Qt.PenStyle.NoPen)
        mask.setBrush(Qt.GlobalColor.white)
        core = 22 * scale * smooth((t - 0.225) / 0.075)
        tail = smooth((t - 0.59) / 0.385)
        mask.drawEllipse(
            QPointF(), core + 1.46 * (cx + pad) * tail, core + 1.46 * (cy + pad) * tail
        )
        for i, stroke in enumerate(strokes):
            stroke.paint(mask, p, cx, cy, twist, t, ink[i % 3])
    p.restore()
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
    p.drawImage(QPointF(-cx - pad, -cy - pad), image)


class ImpactWave(QVariantAnimation):
    """A single travelling crest in the artwork, underneath controls and lyrics."""

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setDuration(860)
        self.setStartValue(0.0)
        self.setEndValue(1.0)
        self.valueChanged.connect(self.redraw)
        self.finished.connect(self.redraw)

    def land(self, origin):
        self.stop()
        self.origin = QPointF(self.owner.mapFromGlobal(origin.toPoint()))
        self.start()
        self.redraw()

    def redraw(self):
        self.owner.update()
        if self.owner.ink_edges_active:
            self.owner.ink_margin.sync()

    def paint(self, p):
        if self.state() != QAbstractAnimation.State.Running:
            return
        t = self.currentValue()
        w, h = self.owner.width(), self.owner.height()
        far = (
            math.hypot(
                max(self.origin.x(), w - self.origin.x()), max(self.origin.y(), h - self.origin.y())
            )
            + PAD
        )
        radius = 10 + (far + 90) * (1 - (1 - t) ** 1.43)
        accent = self.owner.panel_colors()[1]
        alpha = (1 - smooth((t - 0.58) / 0.42)) * (1 - 0.36 * t)
        p.save()
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
        grad = QRadialGradient(self.origin, radius + 42)
        for offset, col, amount in (
            (-106, accent, 0),
            (-68, accent, 0.13),
            (-44, accent.darker(175), 0.21),
            (-18, accent, 0.28),
            (-6, accent.lighter(144), 0.39),
            (0, QColor(255, 255, 255), 0.58),
            (3, accent.lighter(134), 0.31),
            (18, accent, 0.10),
            (42, accent, 0),
        ):
            grad.setColorAt(max(0, (radius + offset) / (radius + 42)), tone(col, alpha * amount))
        p.fillRect(QRect(-PAD, -PAD, w + 2 * PAD, h + 2 * PAD), grad)
        p.restore()


def pearl_timing(motion, duration, linger):
    # Slow just the full-size pearl, keeping the original brush velocity.
    total = duration + linger
    motion.setDuration(total)
    motion.setKeyValues(
        [
            (0.0, 0.0),
            (0.17 * duration / total, 0.17),
            ((0.225 * duration + linger) / total, 0.225),
            (1.0, 1.0),
        ]
    )


class PlayerEntrance(QWidget):
    """Last transparent child in the same Qt backing store as the live controls."""

    def __init__(self, owner):
        super().__init__(owner)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.hide()
        self.mask_image = QImage()
        self._opacity = None
        self._unveil = QTimer(self)
        self._unveil.setSingleShot(True)
        self._unveil.timeout.connect(self._restore_opacity)
        self.motion = FrameAnimation(self, owner)
        self.motion.setStartValue(0.0)
        self.motion.setEndValue(1.0)
        pearl_timing(self.motion, 1210, 330)
        self.motion.valueChanged.connect(self._step)
        self.motion.finished.connect(self.finish)
        self.t = 0.0
        self.strokes = []

    def begin(self):
        owner = self.parentWidget()
        if owner.options["eco"] or owner._idle_geometry is not None or owner._shutdown_done:
            return
        self.motion.stop()
        # A layered HWND can show the last complete frame immediately at
        # ShowWindow, before Qt paints its first frame after a tray restore.
        self._unveil.stop()
        self.park()
        self.mask_image = QImage()
        self.strokes, self.twist = brush_pattern(owner.width())
        self.t = 0.0
        self.setGeometry(owner.rect())
        if owner.ink_edges_active:
            owner.ink_margin.prepare(owner._edge_time, preload=True)
        self.show()
        self.raise_()
        # Hold frame zero until Qt has actually painted it. A cold show,
        # layout pass or tray restore must not consume the pearl's timeline.
        self.motion.start()
        self.motion.pause()
        self.update()

    def park(self):
        """Keep a hidden layered window from exposing its last opaque buffer."""
        owner = self.parentWidget()
        if self._opacity is None:
            self._opacity = owner.windowOpacity() or 1.0
        owner.setWindowOpacity(0.0)

    def _restore_opacity(self):
        self._unveil.stop()
        if self._opacity is not None:
            self.parentWidget().setWindowOpacity(self._opacity)
            self._opacity = None
        if self.motion.state() == QAbstractAnimation.State.Paused and self.isVisible():
            self.motion.resume()

    def finish(self):
        self.motion.stop()
        self._restore_opacity()
        self.hide()
        self.mask_image = QImage()
        self.strokes.clear()
        if self.parentWidget().ink_edges_active:
            self.parentWidget().ink_margin.sync()

    def _step(self, t):
        self.t = t
        self.raise_()
        self.update()

    def _pearl(self, p, colors, scale):
        t = self.t
        a, b, _c = colors
        rise = smooth(t / 0.225)
        melt = smooth((t - 0.235) / 0.23)
        p.save()
        p.scale(scale, scale)
        # A low meniscus and two receding reflections read as liquid rising
        # through the screen rather than arriving from either edge.
        for delay in (0.0, 0.085):
            k = clamp((t - delay) / 0.39)
            if 0 < k < 1:
                radius = 5 + 53 * (1 - (1 - k) ** 1.5)
                alpha = math.sin(k * math.pi) ** 2
                p.setPen(QPen(tone(a, 0.27 * alpha), 1.15))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(0, 5), radius, radius * 0.64)
                p.setPen(
                    QPen(
                        tone(b.lighter(135), 0.67 * alpha),
                        1.4,
                        Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap,
                    )
                )
                p.drawArc(
                    QRectF(-radius, 5 - radius * 0.64, 2 * radius, 1.28 * radius),
                    int((k * 137 + 34) * 16),
                    74 * 16,
                )
        if rise > 0.001 and melt < 1:
            p.setOpacity(smooth(t / 0.085) * (1 - melt))
            p.translate(0, 6 - 10 * rise + 4 * melt)
            p.scale(
                (0.1 + 0.98 * rise) * (1 + 0.7 * melt), (0.06 + 1.07 * rise) * (1 - 0.18 * melt)
            )
            paint_pearl(p, colors, 48, 660 * t + self.motion.currentTime() * 0.18)
        p.restore()

    def paintEvent(self, event):
        owner = self.parentWidget()
        t = self.t
        if t >= 1 or not self.strokes:
            return
        accent = owner.panel_colors()[1]
        colors = owner._target_colors if owner._cover_data_hash is not None else []
        tones = [accent] + list(colors) + [accent.lighter(136), accent.darker(175)]
        ink = tones[:3]
        cx, cy = self.width() / 2, self.height() / 2
        scale = min(1.7, cy / 78)
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.translate(cx, cy)
            p.save()
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(-cx, -cy, 2 * cx - 1, 2 * cy - 1), 15, 15)
            if t < 0.225:
                p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
                p.fillRect(QRectF(-cx, -cy, 2 * cx, 2 * cy), Qt.GlobalColor.black)
            else:
                ratio = self.devicePixelRatioF()
                pad = PAD if owner.ink_edges_active else 0
                size = (self.size() + QSize(2 * pad, 2 * pad)) * ratio
                if self.mask_image.size() != size:
                    self.mask_image = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
                    self.mask_image.setDevicePixelRatio(ratio)
                paint_fan(
                    p,
                    self.mask_image,
                    self.strokes,
                    self.twist,
                    ink,
                    t,
                    cx,
                    cy,
                    pad,
                    scale,
                    None if pad else clip,
                )
                if pad:
                    owner.ink_margin.sync()
            p.restore()
            if t < 0.47:
                self._pearl(p, ink, scale)
        # Defer until Qt has flushed the cleared backing store. finish()
        # covers a hidden/rapidly closed window that received no paint.
        if self._opacity is not None and self.isVisible() and not self._unveil.isActive():
            self._unveil.start(0)


class DropLayer(QWidget):
    """Paint a transition in screen coordinates. Real layouts change only at the drop."""

    def __init__(self, host, owner, margin=0):
        flags = Qt.WindowType
        super().__init__(
            host,
            flags.Tool
            | flags.FramelessWindowHint
            | flags.WindowDoesNotAcceptFocus
            | flags.WindowTransparentForInput
            | flags.NoDropShadowWindowHint
            | flags.WindowStaysOnTopHint,
        )
        for attr in (
            Qt.WidgetAttribute.WA_TranslucentBackground,
            Qt.WidgetAttribute.WA_TransparentForMouseEvents,
            Qt.WidgetAttribute.WA_ShowWithoutActivating,
        ):
            self.setAttribute(attr)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.host = host
        self.owner = owner
        self.margin = margin
        self.kind = None
        self.frame = None
        self.mask_image = QImage()
        self.strokes = []
        self.done = None
        self.motion = FrameAnimation(self, owner)
        self.motion.setStartValue(0.0)
        self.motion.setEndValue(1.0)
        self.motion.valueChanged.connect(self.step)
        self.motion.finished.connect(self.finish)
        self.hide()

    def capture(self):
        """Freeze only the two endpoints, including skin, artwork, text and margin."""
        host = self.host
        pad = PAD if hasattr(host, "ink_margin") and self.owner.ink_edges_active else 0
        area = host.geometry().adjusted(self.margin, 0, -self.margin, 0)
        self.area = QRectF(area)
        self.pad = pad
        shot = host.grab()
        if not pad and not self.margin:
            self.frame = shot
            return
        size = area.adjusted(-pad, -pad, pad, pad).size()
        self.frame = QPixmap(size * shot.devicePixelRatioF())
        self.frame.setDevicePixelRatio(shot.devicePixelRatioF())
        self.frame.fill(Qt.GlobalColor.transparent)
        with QPainter(self.frame) as p:
            p.drawPixmap(pad - self.margin, pad, shot)
            if pad:
                if host is self.owner:
                    key = (
                        "mini_transparency"
                        if host.compact_bar.isVisible()
                        else "player_transparency"
                    )
                    p.setOpacity(1 - host.options[key] / 100)
                paint_fringe(
                    p,
                    self.owner,
                    QRectF(pad, pad, area.width(), area.height()),
                    self.owner._edge_time,
                    host,
                )

    def start(self, kind, *, destination=None, origin=None, done=None, opacity=None, closing=False):
        host = self.host
        self.original_opacity = host.windowOpacity() if opacity is None else opacity
        self.kind = kind
        self.done = done
        if self.frame is None:
            self.capture()
        accent = self.owner.panel_colors()[1]
        colors = self.owner._target_colors if self.owner._cover_data_hash is not None else []
        self.colors = ([accent] + list(colors) + [accent.lighter(124), accent.darker(165)])[:3]
        self.anchor = self.area.center()
        bounds = self.area.toAlignedRect()
        if destination is not None:
            bounds = bounds.united(destination)
            self.anchor = QRectF(destination if kind == "fold" else self.area).center()
        self.strokes, self.twist = brush_pattern(self.area.width())
        self.origin = QPointF(origin) if origin is not None else self.anchor
        self.bounds = bounds.adjusted(-PAD, -PAD, PAD, PAD)
        self.motion.stop()
        self.motion.setDirection(
            QAbstractAnimation.Direction.Backward
            if closing
            else QAbstractAnimation.Direction.Forward
        )
        if kind == "settings":
            self.setWindowOpacity(0.0)
            self.returning = closing
            self.sinking = closing and origin is None
            self.sink_point = QPointF(self.anchor)
            self.sink_time = 0.43
            self.point = self.anchor if closing else self.origin
            rng = random.Random()
            self.drops = [
                (
                    # Send the longer spray inwards across the player.
                    (i * math.tau / 17 if i < 17 else rng.uniform(1.85, 3.03))
                    + rng.uniform(-0.12, 0.12),
                    rng.uniform(47, 105) if i < 17 else rng.uniform(95, 155),
                    rng.uniform(2.0, 4.3),
                    rng.uniform(0.008, 0.08),
                )
                for i in range(25)
            ]
            # One stationary backing store for the entire flight. Resizing
            # or moving the native window used to re-expose the previous pearl.
            source_box = QRect(self.origin.toPoint() - QPoint(188, 152), QSize(376, 332))
            self.flight = self.bounds.united(source_box)
            if (
                self.flight.width() * self.flight.height() * host.devicePixelRatioF() ** 2
                > 12_000_000
            ):
                # Bound memory when the two windows are several monitors apart.
                self.flight = None
            else:
                self.setGeometry(self.flight)
        self.phase = 1.0 if closing else 0.0
        if kind not in ("fold", "unfold"):
            # Reuse of the layer after a reverse trip must start at the correct
            # endpoint before Windows can expose its first frame.
            self.motion.setDuration(970 if kind == "settings" else 610)
            self.motion.setCurrentTime(self.motion.duration() if closing else 0)
        self.setAttribute(
            Qt.WidgetAttribute.WA_DontShowOnScreen,
            host.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen),
        )
        if kind != "settings":
            self.setGeometry(self.bounds)
        self.step(self.phase)
        self.show()
        self.raise_()
        self.repaint()
        if kind == "settings":
            self.setWindowOpacity(1.0)
        if hasattr(host, "ink_margin"):
            host.ink_margin.hide()
        host.setWindowOpacity(0.0)
        if kind in ("fold", "unfold"):
            return
        self.motion.start()

    def reverse(self):
        if self.kind == "close":
            if self.motion.currentTime() == 0:
                self.release()
            else:
                self.motion.setDirection(QAbstractAnimation.Direction.Backward)

    def turn_settings(self, closing):
        # A second click, or Escape during take-off, traverses the same frame.
        self.returning = closing
        self.motion.setDirection(
            QAbstractAnimation.Direction.Backward
            if closing
            else QAbstractAnimation.Direction.Forward
        )
        if closing and self.motion.currentTime() == 0:
            self.finish()
        elif not closing and self.motion.currentTime() == self.motion.duration():
            self.release()

    def _settings_step(self, t):
        if self.returning and not self.sinking:
            target = self.host.landing_point()
            if target is None:
                # The player vanished in flight. Sink here without jumping back.
                self.sinking = True
                self.sink_point = self.point
                self.sink_time = max(0.001, min(self.phase, 0.43))
            else:
                self.origin = QPointF(target)
        if self.sinking:
            depth = 1 - smooth(t / self.sink_time)
            # Reopening while the player was hidden must still reach the panel centre.
            blend = smooth((t - self.sink_time) / max(0.001, 0.43 - self.sink_time))
            self.point = (
                self.sink_point + (self.anchor - self.sink_point) * blend + QPointF(0, 14 * depth)
            )
        else:
            k = smooth((t - 0.05) / 0.38)
            lift = math.sin(math.pi * k)
            headroom = self.origin.y() - self.owner.screen().availableGeometry().top() - 24
            self.point = self.origin + (self.anchor - self.origin) * k
            self.point += QPointF(22 * lift, -min(70.0, max(0.0, headroom)) * lift)
        if self.flight is not None and self.flight.contains(self.point.toPoint()):
            return
        # A player moving mid-return can leave the initial flight bounds.
        self.flight = None
        if t >= 0.43:
            target = self.bounds
        else:
            target = QRect(self.point.toPoint() - QPoint(52, 52), QSize(104, 104))
            if not self.returning and not self.sinking and t < 0.43:
                target = target.united(
                    QRect(self.origin.toPoint() - QPoint(188, 152), QSize(376, 332))
                )
        if self.geometry() != target:
            self.setGeometry(target)

    def step(self, t):
        if self.kind == "settings":
            self._settings_step(t)
        self.phase = float(t)
        self.update()

    def release(self):
        if not self.kind:
            return
        host = self.host
        self.motion.stop()
        self.kind = None
        self.done = None
        if host.isVisible():
            host.repaint()
        host.setWindowOpacity(self.original_opacity)
        if hasattr(host, "ink_margin") and host.isVisible():
            host.ink_margin.sync()
            if host.ink_margin.isVisible():
                host.ink_margin.repaint()
        self.hide()
        self.frame = None
        self.strokes.clear()
        self.mask_image = QImage()

    def finish(self):
        if self.kind == "settings" and self.returning:
            target = None if self.sinking else self.host.landing_point()
            self.host.hide()
            if target is not None:
                self.owner.impact.land(QPointF(target))
            return
        done = self.done if self.phase >= 0.999 else None
        if done is not None:
            done()
        self.release()

    def _splash(self, p, t):
        """Short ballistic droplets leave the gear as the large pearl lifts off."""
        p.save()
        p.translate(self.origin)
        p.setPen(Qt.PenStyle.NoPen)
        for i, (angle, distance, radius, delay) in enumerate(self.drops):
            u = clamp((t - delay) / 0.34)
            if not 0 < u < 1:
                continue
            travel = 6 + distance * (1 - (1 - u) ** 1.85)
            x = travel * math.cos(angle)
            y = travel * math.sin(angle) * 0.82 + 32 * u * u - 13 * u
            r = radius * smooth(u / 0.15) * (1 - 0.64 * smooth((u - 0.36) / 0.64))
            p.save()
            p.translate(x, y)
            p.rotate(math.degrees(angle))
            p.scale(1 + 0.85 * (1 - u), 1.0)
            p.setOpacity(1 - smooth((u - 0.64) / 0.36))
            color = self.colors[i % 3]
            p.setPen(QPen(QColor(246, 250, 255, 180), 0.75))
            bead = QRadialGradient(-r * 0.31, -r * 0.32, r * 1.52)
            bead.setColorAt(0, QColor(255, 255, 255, 246))
            bead.setColorAt(0.31, color.lighter(155))
            bead.setColorAt(0.7, self.colors[(i + 1) % 3])
            bead.setColorAt(1, color.darker(151))
            p.setBrush(bead)
            p.drawEllipse(QPointF(), r, r)
            p.restore()
        p.restore()

    def paintEvent(self, event):
        if self.kind is None or self.frame is None:
            return
        t = self.phase
        center = QPointF(self.anchor)
        scale = opacity = 1.0
        if self.kind == "settings":
            center = self.point
            if self.sinking:
                scale = 0.02 + 0.98 * smooth(t / self.sink_time)
                opacity = smooth(t / (0.66 * self.sink_time))
            else:
                scale = 0.12 + 0.88 * smooth(t / 0.18)
                opacity = smooth(t / 0.085)
            progress = clamp((t - 0.43) / 0.57)
        elif self.kind == "close":
            progress = clamp(1 - t / 0.65)
            sink = smooth((t - 0.69) / 0.31)
            scale = 1 - 0.98 * sink
            opacity = 1 - smooth((t - 0.82) / 0.18)
            center += QPointF(0, 13 * sink)
        else:
            progress = clamp((abs(t - 0.5) - 0.055) / 0.445)
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            if self.kind == "settings":
                p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
                p.fillRect(self.rect(), Qt.GlobalColor.transparent)
                p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            p.translate(-self.pos())
            p.save()
            if self.host is self.owner and self.owner.options["snap_edges"]:
                # During a move the native window may still report its old monitor.
                screen = (
                    QGuiApplication.screenAt(self.owner.geometry().center()) or self.owner.screen()
                )
                p.setClipRect(screen.availableGeometry())
            pos = center + (self.area.center() - center) * smooth(progress)
            p.translate(pos)
            if progress > 0:
                self._paint_image(p, progress)
            if progress < 0.34 and opacity > 0:
                p.scale(scale, scale)
                p.setOpacity(opacity * (1 - smooth((progress - 0.06) / 0.28)))
                paint_pearl(p, self.colors, 42, 110 + 260 * t)
            p.restore()
            if self.kind == "settings" and not self.returning and not self.sinking and t < 0.43:
                # Draw the fine droplets last, above both the pearl and the glass.
                self._splash(p, t)

    def _paint_image(self, p, progress):
        cx, cy = self.area.width() * 0.5, self.area.height() * 0.5
        p.save()
        zoom = 0.72 + 0.28 * smooth(progress)
        p.scale(zoom, zoom)
        # Both rasters already contain antialiased alpha. Fractional coverage
        # of the transformed rectangle would leave a hairline outside the mask.
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.drawPixmap(QPointF(-cx - self.pad, -cy - self.pad), self.frame)
        if progress < 0.999:
            ratio = self.frame.devicePixelRatioF()
            if (
                self.mask_image.size() != self.frame.size()
                or self.mask_image.devicePixelRatioF() != ratio
            ):
                self.mask_image = QImage(
                    self.frame.size(), QImage.Format.Format_ARGB32_Premultiplied
                )
                self.mask_image.setDevicePixelRatio(ratio)
            paint_fan(
                p,
                self.mask_image,
                self.strokes,
                self.twist,
                self.colors,
                0.225 + 0.775 * progress,
                cx,
                cy,
                self.pad,
            )
        p.restore()
