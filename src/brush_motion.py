"""Replay a painting as its original ordered vector marks. No per-frame history."""

from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass
from heapq import heapreplace

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QTransform,
)


@dataclass(slots=True)
class Mark:
    kind: str
    shape: object
    transform: QTransform
    pen: QPen
    brush: QBrush
    edges: tuple | None
    milliseconds: float

    def draw(self, p, t=1.0, sheen=0):
        p.setTransform(self.transform)
        p.setPen(self.pen)
        p.setBrush(self.brush)
        p.setOpacity(1.0)
        if self.kind == "line":
            a, b = self.shape
            p.drawLine(a, b if t >= 1 else a + (b - a) * t)
        elif self.kind == "wash":
            p.setOpacity(t)
            p.fillRect(self.shape, self.brush)
        elif self.kind == "ellipse":
            if t < 1:
                p.setOpacity(t)
                c = self.shape.center()
                p.translate(c)
                p.scale(0.5 + 0.5 * t, 0.5 + 0.5 * t)
                p.translate(-c)
            p.drawEllipse(self.shape)
        else:
            path = self.shape
            if t < 1:
                if self.edges:
                    path, front, tangent = ribbon_prefix(*self.edges, t)
                elif self.brush.style() == Qt.BrushStyle.NoBrush and hasattr(path, "trimmed"):
                    path = path.trimmed(0.0, t)
                else:
                    p.setOpacity(t)
                    c = path.boundingRect().center()
                    p.translate(c)
                    p.scale(0.58 + 0.42 * t, 0.58 + 0.42 * t)
                    p.translate(-c)
            if self.kind == "fill":
                p.fillPath(path, self.brush)
            else:
                p.drawPath(path)
            if t < 1 and self.edges and sheen:
                wet_edge(p, front, tangent, t, sheen)


# Fibres keep the same spacing and wet fringe throughout every reveal.
_BRISTLE_COUNT = 24
_FIBRES = tuple(
    (j / _BRISTLE_COUNT, 0.7 + 0.21 * math.cos(j * 11.84) + 0.25 * math.sin(j * 28.1))
    for j in range(1, _BRISTLE_COUNT + 1)
)
_WET_OFFSETS = tuple(0.7 + 0.28 * math.sin(j * 9.91) for j in range(_BRISTLE_COUNT + 1))


def wet_edge(p, front, tangent, t, sheen):
    """Brief light on the moving bristle tips, never on the committed canvas."""
    centre = front[len(front) // 2]
    fade = min(1.0, t * 7, (1 - t) * 7)
    span = front[-1] - front[0]
    reach = min(38.0, (abs(span.real) + abs(span.imag)) * 0.36) * fade
    if reach < 1:
        return
    tail = tangent * reach
    start = centre - tail
    light = QLinearGradient(start.real, start.imag, centre.real, centre.imag)
    alpha = round(sheen * fade)
    light.setColorAt(0, QColor(255, 244, 211, 0))
    light.setColorAt(0.74, QColor(255, 245, 215, alpha // 3))
    light.setColorAt(1, QColor(255, 250, 226, alpha))
    path = QPainterPath()
    path.moveTo(front[0].real, front[0].imag)
    for pt in front[1:]:
        path.lineTo(pt.real, pt.imag)
    for pt, offset in zip(reversed(front), _WET_OFFSETS):
        q = pt - tail * offset
        path.lineTo(q.real, q.imag)
    path.closeSubpath()
    p.fillPath(path, light)


def ribbon_prefix(left, right, t):
    """Grow the two banks of the actual curved stroke together."""
    pos = t * (len(left) - 1)
    i = min(int(pos), len(left) - 2)
    f = pos - i

    def tip(side):
        return side[i] + (side[i + 1] - side[i]) * f

    path = QPainterPath()
    path.moveTo(left[0].real, left[0].imag)
    for pt in left[1 : i + 1]:
        path.lineTo(pt.real, pt.imag)
    a, b = tip(left), tip(right)
    path.lineTo(a.real, a.imag)
    direction = (left[i + 1] + right[i + 1] - left[i] - right[i]) * 0.5
    tangent = direction / max(0.01, math.hypot(direction.real, direction.imag))
    span = b - a
    bulge = min(10.0, (abs(span.real) + abs(span.imag)) * 0.14) * math.sin(math.pi * t)
    front = [a]
    # Stable spacing as the tip moves, with individual hairs taking up paint.
    for v, fibres in _FIBRES:
        advance = bulge * 4 * v * (1 - v) * fibres
        tip_point = a + span * v + tangent * advance
        front.append(tip_point)
        path.lineTo(tip_point.real, tip_point.imag)
    for j in range(i, -1, -1):
        pt = right[j]
        path.lineTo(pt.real, pt.imag)
    path.closeSubpath()
    return path, front, tangent


class Painting:
    def __init__(self):
        self.base = QImage()
        self.marks = []


class RecordedFrames(tuple):
    """Keep normal frame indexing for the cache and for the static background."""

    def __new__(cls, plan, final):
        frames = super().__new__(cls, (plan.base, final))
        frames.plan = plan
        return frames


def _visible_ribbon(edges, width, height):
    """Trim outside segments and time only the visible centreline.

    Keep the generator's complex coordinates instead of allocating Qt objects
    for each point and bounding box. Include 3 px of bleed and 1 px of antialiasing.
    """
    left, right = edges
    xmax, ymax = width + 4, height + 4
    first = last = None
    length = 0.0
    prev_l, prev_r = left[0], right[0]
    for j in range(1, len(left)):
        next_l, next_r = left[j], right[j]
        # QRectF.united skips a collapsed tip in favour of the other edge.
        a, b = (next_l, next_r) if prev_l == prev_r else (prev_l, prev_r)
        c, d = (a, b) if next_l == next_r else (next_l, next_r)
        if (
            max(a.real, b.real, c.real, d.real) > -4
            and min(a.real, b.real, c.real, d.real) < xmax
            and max(a.imag, b.imag, c.imag, d.imag) > -4
            and min(a.imag, b.imag, c.imag, d.imag) < ymax
        ):
            if first is None:
                first = j - 1
            last = j + 1
            delta = next_l + next_r - prev_l - prev_r
            length += 0.5 * math.hypot(delta.real, delta.imag)
        prev_l, prev_r = next_l, next_r
    return (left[first:last], right[first:last]), length


class RecordingPainter(QPainter):
    """Mirror only the primitives used by the two brush generators.

    The painter stays in the worker. Commands contain value objects only.
    The final image glaze is applied as one finishing pass by Playback.
    """

    def __init__(self, canvas, plan):
        plan.base = canvas.copy()
        self.plan = plan
        self.bounds = QRectF(canvas.rect())
        self.edges = None
        super().__init__(canvas)

    def ribbon(self, left, right):
        def as_points(bank):
            if bank and isinstance(bank[0], complex):
                return tuple(bank)
            return tuple(complex(z.x(), z.y()) for z in bank)

        self.edges = (as_points(left), as_points(right))

    def _record(self, kind, shape, rect, ms, brush=None):
        edges, self.edges = self.edges, None
        transform = self.transform()
        box = transform.mapRect(rect).normalized()
        pen = self.pen()
        pad = pen.widthF() + 2
        if not box.adjusted(-pad, -pad, pad, pad).intersects(self.bounds):
            return
        if edges:
            edges, length = _visible_ribbon(edges, self.bounds.width(), self.bounds.height())
            ms = 82 + min(490, length * 0.57)
        self.plan.marks.append(
            Mark(
                kind,
                shape,
                transform,
                pen,
                self.brush() if brush is None else QBrush(brush),
                edges,
                ms,
            )
        )

    def drawLine(self, a, b):
        self._record(
            "line",
            (QPointF(a), QPointF(b)),
            QRectF(a, b),
            15 + min(66, 0.14 * (b - a).manhattanLength()),
        )
        super().drawLine(a, b)

    def drawEllipse(self, *args):
        if len(args) == 3:
            center, rx, ry = args
            rect = QRectF(center.x() - rx, center.y() - ry, rx * 2, ry * 2)
        else:
            rect = QRectF(args[0])
        self._record("ellipse", rect, rect, 16 + min(134, rect.width() * 0.5))
        super().drawEllipse(*args)

    def drawPath(self, path):
        box = path.controlPointRect()
        self._record(
            "path", QPainterPath(path), box, 22 + min(108, 0.13 * (box.width() + box.height()))
        )
        super().drawPath(path)

    def fillPath(self, path, brush):
        self._record("fill", QPainterPath(path), path.controlPointRect(), 50, brush)
        super().fillPath(path, brush)

    def fillRect(self, rect, brush):
        self._record("wash", QRectF(rect), QRectF(rect), 140, brush)
        super().fillRect(rect, brush)


DEFAULT_PARALLEL = 7
MAX_PARALLEL = 12


class Playback:
    """Stagger independent gestures, compositing them in original paint order."""

    def __init__(
        self, plan, final, speed=100, pause=0, detail_speed=100, sheen=55, parallel=DEFAULT_PARALLEL
    ):
        self.sheen = sheen
        self.plan = plan
        self.final = final
        self.committed = plan.base.copy()
        self.frame = QImage(self.committed)
        self.index = 0
        self.timeline = []
        self._group_starts = []
        self.parallel = max(1, min(MAX_PARALLEL, int(parallel)))
        self.glaze = self._schedule(speed, pause, detail_speed)
        self.duration = math.ceil(self.glaze + 360 * 100 / speed)
        self.time = 0.0

    def _schedule(self, speed, pause, detail_speed):
        # Each brush has its own clock. Start with a slight offset so the
        # first row of marks doesn't land on a single frame.
        free = [0.0] * self.parallel
        marks = self.plan.marks
        start = 0.0
        i = 0
        # Bound the uncommitted tail when a long stroke overlaps many tiny dots.
        recent = [0.0] * (2 * self.parallel)
        cursor = 0
        while i < len(marks):
            start = max(start, free[0], recent[cursor])
            clock = start
            ribbon = bool(marks[i].edges)
            while True:
                mark = marks[i]
                ms = mark.milliseconds * (1 if mark.edges else 100 / detail_speed)
                end = clock + ms * 100 / speed
                self.timeline.append((clock, end))
                self._group_starts.append(start)
                clock = end + (pause if mark.edges else 0)
                i += 1
                # Filaments belong to the preceding ribbon. Keep them on
                # its brush so they cannot appear ahead of the paint.
                if (
                    not ribbon
                    or i == len(marks)
                    or marks[i].edges
                    or marks[i].kind != "path"
                    or marks[i].brush.style() != Qt.BrushStyle.NoBrush
                ):
                    break
            heapreplace(free, clock)
            recent[cursor] = clock
            cursor = (cursor + 1) % len(recent)
            start += min(42.0 * 100 / speed, (end - start) * 0.55 / self.parallel)
        return max(free)

    def advance(self, progress):
        elapsed = progress * self.duration
        if elapsed < self.time:
            self.committed = self.plan.base.copy()
            self.index = 0
        self.time = elapsed
        # Commit only a contiguous, finished prefix. A short overlapping
        # stroke can finish before the stroke underneath it.
        stop = bisect_right(self._group_starts, elapsed)
        if self.index < stop and elapsed >= self.timeline[self.index][1]:
            with QPainter(self.committed) as p:
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                while self.index < stop and elapsed >= self.timeline[self.index][1]:
                    self.plan.marks[self.index].draw(p)
                    self.index += 1
        self.frame = QImage(self.committed)
        if self.index < stop:
            with QPainter(self.frame) as p:
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                for i in range(self.index, stop):
                    start, end = self.timeline[i]
                    if elapsed <= start:
                        continue
                    mark = self.plan.marks[i]
                    if elapsed >= end:
                        mark.draw(p)
                    else:
                        t = (elapsed - start) / (end - start)
                        mark.draw(p, t * (0.6 + 0.4 * t * (3 - 2 * t)), self.sheen)
        elif elapsed > self.glaze:
            with QPainter(self.frame) as p:
                p.setOpacity(min(1.0, (elapsed - self.glaze) / (self.duration - self.glaze)))
                p.drawImage(0, 0, self.final)
