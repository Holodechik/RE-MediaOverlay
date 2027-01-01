"""Expose the live player artwork through a single porous, moving boundary."""

from __future__ import annotations

import ctypes
import logging
import math
import random
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from threading import Event, Lock
from time import monotonic
from typing import NamedTuple

from PySide6.QtCore import QAbstractAnimation, QEvent, QPoint, QRect, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QRegion,
    QTransform,
)
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import VoidPtr

PAD = round(96 * 2 / 2.54)  # 2 cm at the Windows logical DPI
DEPTH = 64
RGB = QImage.Format.Format_RGB32
MODE = QPainter.CompositionMode


def _load_raster():
    # Windows x64 builds include the independent CPU kernels. A source build
    # without the library keeps the pure Qt rendering path.
    try:
        lib = ctypes.CDLL(str(Path(__file__).resolve().parent / "assets" / "ink_raster.dll"))
        ptr, num = ctypes.c_void_p, ctypes.c_int
        lib.sample_paper.argtypes = [ptr, ptr] + [num] * 8
        lib.ink_mask.argtypes = [ptr] * 7 + [num] * 5
        lib.sample_paper.restype = lib.ink_mask.restype = None
        if hasattr(lib, "soften_ink"):
            lib.soften_ink.argtypes = [ptr, ptr, num, num, num]
            lib.soften_ink.restype = None
        return lib
    except (OSError, AttributeError):
        return None


_native = _load_raster()


class RenderLane:
    """Cancel pending work in one queue without discarding other render requests."""

    def __init__(self, pool):
        self.pool = pool
        self.generation = 0

    def start(self, task, priority=0):
        ticket = self.generation

        def run():
            if ticket == self.generation:
                task()

        self.pool.start(run, priority)

    def clear(self):
        self.generation += 1

    def waitForDone(self, timeout=-1):
        return self.pool.waitForDone(timeout)


_paper_lock = Lock()


def ramp(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def mask_scale(quality):
    return 3 if quality == "ultra" else 2 if quality == "high" else 1


@lru_cache(maxsize=1)
def paper(quality="medium"):
    """Create seamless, multi-scale noise once, in Qt's raster engine."""
    rng = random.Random(38502)

    # Keep power-of-two tiles for both raster paths. At 3x, use the same
    # memory as high for the shared tile, with finer grains per logical pixel.
    scale = min(mask_scale(quality), 2)
    span = 1024 * scale / mask_scale(quality)

    def layer(octaves):
        image = QImage(1024 * scale, 512 * scale, RGB)
        image.fill(Qt.GlobalColor.black)
        with QPainter(image) as p:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.setCompositionMode(MODE.CompositionMode_Plus)
            for cell, amount in octaves:
                w, h = round(span / cell), round(span / (2 * cell))
                data = rng.randbytes(w * h)
                tile = QImage(data, w, h, w, QImage.Format.Format_Grayscale8).convertToFormat(RGB)
                p.save()
                p.setOpacity(amount)
                p.scale(image.width() / w, image.height() / h)
                p.fillRect(tile.rect(), QBrush(tile))
                p.restore()
        return image

    # Fibres and pores stay in place as pressure changes. This makes a
    # droplet follow the same channels when it spreads and when it recedes.
    if quality == "low":
        pores = layer(((25, 0.54), (9, 0.46)))
    elif quality == "ultra":
        # Stationary, increasingly fine pores break up the contact line.
        # Only the broad pressure fields move, avoiding flicker at small scales.
        pores = layer(
            (
                (23, 0.225),
                (11, 0.245),
                (5, 0.215),
                (2.6, 0.135),
                (1.45, 0.088),
                (0.90, 0.055),
                (0.56, 0.025),
                (0.36, 0.012),
            )
        )
    elif quality == "high":
        # Continuous fine grain, without little detached line or fork shapes.
        pores = layer(((23, 0.24), (11, 0.26), (5, 0.25), (2.5, 0.15), (1.3, 0.075), (0.75, 0.025)))
    else:
        pores = layer(((23, 0.27), (11, 0.28), (5, 0.29), (2, 0.13), (1, 0.03)))
    fields = []
    for _ in range(2 if quality == "low" else 4):
        pressure = (
            ((61, 0.65), (25, 0.28), (12, 0.07)) if quality == "ultra" else ((61, 0.68), (25, 0.32))
        )
        image = layer(pressure)
        with QPainter(image) as p:
            p.setOpacity(0.44)
            p.drawImage(0, 0, pores)
        fields.append(QBrush(image))
    return fields


def protected(host, owner):
    """Leave a dry margin for foreground content, in panel coordinates."""
    if host is not owner:
        boxes = [(13, 6, 38, 114)]
        if host.card:
            boxes.extend([(72, 15, 96, 96), (366, 15, 42, 22), (187, 60, 215, 48)])
            boxes.extend(host.actions[k].getRect() for k in ("previous", "toggle", "next"))
        return tuple(boxes)
    fields = (
        owner.cover,
        owner.project_btn,
        owner.source_selector,
        owner.lyrics_btn,
        owner.mini_btn,
        owner.settings_btn,
        owner.pin_btn,
        owner.hide_btn,
        owner.track_info_widget,
        owner.resize_grip,
        owner.mini_title,
        owner.mini_artist,
        owner.mini_lyrics,
        owner.lyrics_label,
    )
    boxes = tuple(
        QRect(f.mapTo(owner, QPoint()), f.size()).getRect() for f in fields if f.isVisibleTo(owner)
    )
    if owner.volume_widget.isVisibleTo(owner) and hasattr(owner, "_volume_ink_rect"):
        boxes += (owner._volume_ink_rect,)
    return boxes


def strips(w, h):
    # Exclude the centre from all raster work, also on large monitors.
    if h <= DEPTH * 2 or w <= DEPTH * 2:
        yield QRect(-PAD, -PAD, w + 2 * PAD, h + 2 * PAD)
        return
    yield QRect(-PAD, -PAD, w + 2 * PAD, DEPTH + PAD)
    yield QRect(-PAD, h - DEPTH, w + 2 * PAD, DEPTH + PAD)
    yield QRect(-PAD, DEPTH, DEPTH + PAD, h - DEPTH * 2)
    yield QRect(w - DEPTH, DEPTH, DEPTH + PAD, h - DEPTH * 2)


def docked(host, owner):
    """Match the magnet on the active screen, tolerating one logical pixel of DPI rounding."""
    if host is not owner or not owner.options["snap_edges"]:
        return ()
    box = host.geometry()
    screen = QApplication.screenAt(box.center()) or host.screen()
    if screen is None:
        return ()
    area = screen.availableGeometry()
    offsets = (
        box.left() - area.left(),
        box.top() - area.top(),
        area.right() - box.right(),
        area.bottom() - box.bottom(),
    )
    return tuple(i for i, gap in enumerate(offsets) if abs(gap) <= 1)


@lru_cache(maxsize=48)
def _control_ramp(radius, scale):
    """Continuous pressure around a rounded corner, with a 1 px straight span."""
    extent = (radius + 28) * scale
    tile = QImage(extent * 2 + 1, extent * 2 + 1, RGB)
    center = extent + 0.5
    gradient = QRadialGradient(center, center, extent)
    # Interpolate through the wet zone, including the outer falloff. Hard
    # concentric rectangles used to cut horizontal terraces into long edges.
    for gap, level in (
        (3, 255),
        (4.5, 204),
        (7, 164),
        (11, 144),
        (17, 124),
        (22, 98),
        (26, 48),
        (28, 0),
    ):
        gradient.setColorAt((radius + gap) / (radius + 28), QColor(level, level, level))
    with QPainter(tile) as p:
        p.fillRect(tile.rect(), gradient)
    return tile


def _protect_control(p, coords, dirty, scale):
    x, y, w, h = coords
    if w <= 0 or h <= 0 or not QRect(x - 28, y - 28, w + 56, h + 56).intersects(dirty):
        return
    radius = min(13, int(min(w, h) * 0.35))
    tile = _control_ramp(radius, scale)
    extent = 28 + radius
    edge = extent * scale

    def spans(pos, size):
        return (
            (pos - 28, extent, 0, edge),
            (pos + radius, size - 2 * radius, edge, 1),
            (pos + size - radius, extent, edge + 1, edge),
        )

    for left, width, sx, sw in spans(x, w):
        for top, height, sy, sh in spans(y, h):
            target = QRect(left, top, width, height)
            if not dirty.intersects(target):
                continue
            if sw == sh == 1:
                p.setCompositionMode(MODE.CompositionMode_Source)
                p.fillRect(target, Qt.GlobalColor.white)
                p.setCompositionMode(MODE.CompositionMode_Lighten)
            else:
                p.drawImage(target, tile, QRect(sx, sy, sw, sh))


def distance_map(area, width, height, boxes, outward, inward, dock=(), scale=1, previous=None):
    """Reuse unchanged pressure when only the magnetic contact has moved."""
    sides = ((0, 0, 1, 0), (0, 0, 0, 1), (width, 0, -1, 0), (0, height, 0, -1))

    def support(side, extent):
        return (
            QRect(-PAD, -PAD, extent + PAD, height + 2 * PAD),
            QRect(-PAD, -PAD, width + 2 * PAD, extent + PAD),
            QRect(width - extent, -PAD, extent + PAD, height + 2 * PAD),
            QRect(-PAD, height - extent, width + 2 * PAD, extent + PAD),
        )[side].intersected(area)

    dirty = area
    if previous is not None:
        original, old_dock = previous
        dirty = QRect()
        for side in set(old_dock).symmetric_difference(dock):
            dirty = dirty.united(support(side, max(DEPTH, outward)))
        if dirty.isEmpty():
            return original
        if dirty != area:
            image = original.copy()
    if dirty == area:
        image = QImage(area.size() * scale, RGB)
        image.fill(Qt.GlobalColor.white)

    with QPainter(image) as p:
        p.scale(scale, scale)
        p.translate(-area.topLeft())
        if dirty != area:
            p.setClipRect(dirty)
            p.fillRect(dirty, Qt.GlobalColor.white)

        def axis_fill(side, rect, gradient, extent):
            target = support(side, extent).intersected(rect).intersected(dirty)
            if target.isEmpty():
                return
            if side == 2 and target.left() > max(area.left(), rect.left()):
                # Qt steps horizontal gradients from the first covered pixel.
                # Preserve rounding at the right edge even when only a sliver
                # needs repainting. A single physical scanline gives the ramp.
                line = QImage(area.width() * scale, 1, RGB)
                with QPainter(line) as q:
                    q.scale(scale, scale)
                    q.translate(-area.left(), 0)
                    q.fillRect(QRect(rect.left(), 0, rect.width(), 1), gradient)
                src = QRect((target.left() - area.left()) * scale, 0, target.width() * scale, 1)
                p.drawImage(target, line, src)
            else:
                p.fillRect(target, gradient)

        stops = (
            (-outward, 0),
            (-outward * 0.76, 85),
            (0, 139),
            (inward * 0.69, 175),
            (inward, 255),
        )
        # Start with the dominant ramp. Only its crossings need Darken.
        p.setCompositionMode(MODE.CompositionMode_Source)
        for i in (1, 3, 0, 2):
            if i in dock or not support(i, inward + 1).intersects(dirty):
                continue
            x, y, dx, dy = sides[i]
            path = QLinearGradient(x - PAD * dx, y - PAD * dy, x + DEPTH * dx, y + DEPTH * dy)
            for d, value in stops:
                path.setColorAt((d + PAD) / (PAD + DEPTH), QColor(value, value, value))
            axis_fill(i, area, path, inward + 1)
            p.setCompositionMode(MODE.CompositionMode_Darken)
        p.setCompositionMode(MODE.CompositionMode_Darken)
        # Within each corner use distance along a radius. The values and
        # slopes meet the side fields tangentially, even outside the window.
        radius = min(width // 2, height // 2, round(18 + outward * 0.44))
        for cx, sx in ((radius, -1), (width - radius, 1)):
            for cy, sy in ((radius, -1), (height - radius, 1)):
                if (0 if sx < 0 else 2) in dock or (1 if sy < 0 else 3) in dock:
                    continue
                patch = QRectF(cx, cy, sx * (radius + PAD), sy * (radius + PAD)).normalized()
                if not patch.intersects(QRectF(dirty)):
                    continue
                gradient = QRadialGradient(cx, cy, radius + outward)
                for (d, value), (next_d, next_value) in pairwise(stops):
                    gradient.setColorAt(
                        (radius - d) / (radius + outward), QColor(value, value, value)
                    )
                    if next_d >= radius:
                        value = round(value + (next_value - value) * (radius - d) / (next_d - d))
                        gradient.setColorAt(0, QColor(value, value, value))
                        break
                else:
                    gradient.setColorAt(
                        (radius - inward) / (radius + outward), Qt.GlobalColor.white
                    )
                p.fillRect(patch, gradient)
        p.setCompositionMode(MODE.CompositionMode_Lighten)
        # Seal only the contact line. Its ends must taper through the SAME
        # pressure field as the outer bleed, without a rectangular cut at y=0/h
        # (or x=0/w). Elliptical ends match the straight band tangentially.
        for i in dock:
            x, y, dx, dy = sides[i]
            span = min(42.0, max(21.0, outward * 0.9))
            end = outward * 0.95
            spots = ((0, 255), (0.16, 255), (0.35, 183), (0.68, 131), (1.0, 0))
            wet = QLinearGradient(x, y, x + dx * span, y + dy * span)
            for pos, level in spots:
                wet.setColorAt(pos, QColor(level, level, level))
            if dx:
                strip = QRect(-1, 0, width + 2, height)
                ends = ((x, 0, 1), (x, height, 3))
            else:
                strip = QRect(0, -1, width, height + 2)
                ends = ((0, y, 0), (width, y, 2))
            axis_fill(i, strip, wet, math.ceil(span) + 1)
            for cx, cy, side in ends:
                if side in dock:
                    continue
                rx, ry = (span, end) if dx else (end, span)
                if not QRectF(cx - rx, cy - ry, 2 * rx, 2 * ry).intersects(QRectF(dirty)):
                    continue
                p.save()
                p.translate(cx, cy)
                p.scale(rx, ry)
                cap = QRadialGradient(0.0, 0.0, 1.0)
                for pos, level in spots:
                    cap.setColorAt(pos, QColor(level, level, level))
                p.fillRect(QRectF(-1, -1, 2, 2), cap)
                p.restore()

        # A docked side used to extend at full pressure across the hidden
        # desktop margin. When pulled free, that would expose a square slab
        # for one frame. Keep the 1 px DPI allowance and taper beyond it.
        p.setCompositionMode(MODE.CompositionMode_Darken)
        for i in dock:
            x, y, dx, dy = sides[i]
            cap = QLinearGradient(x - dx, y - dy, x - outward * dx, y - outward * dy)
            cap.setColorAt(0, Qt.GlobalColor.white)
            cap.setColorAt(0.35, QColor(136, 136, 136))
            cap.setColorAt(1, Qt.GlobalColor.black)
            axis_fill(i, area, cap, 0)
        p.setCompositionMode(MODE.CompositionMode_Lighten)

        for coords in boxes:
            _protect_control(p, coords, dirty, scale)
    return image


@lru_cache(maxsize=12)
def coverage(density):
    # The table carries alpha only. Thin deposits can be translucent while
    # saturated paper stays solid, even at the lowest density setting.
    strength = density / 100
    return [
        round(255 * ramp((i - 123) / 9) * (strength + (1 - strength) * ramp((i - 131) / 25))) << 24
        for i in range(256)
    ]


def threshold(base, noise, table):
    # Indexed conversion applies the absorption curve to a complete strip
    # without looping over pixels in Python.
    field = base.copy()
    with QPainter(field) as p:
        p.setOpacity(0.5)
        p.drawImage(0, 0, noise)
    # All RGB channels are equal. Take one byte per pixel without a
    # colour-space conversion. The owned result outlives the byte buffer.
    pixels = bytes(field.constBits())[::4]
    mask = QImage(
        pixels, field.width(), field.height(), field.width(), QImage.Format.Format_Indexed8
    )
    mask.setColorTable(table)
    return mask.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)


def material(area, size, quality, scale):
    textures = []
    # Several strips may be cold together. Build the shared tile only once.
    with _paper_lock:
        brushes = paper(quality)
    for brush in brushes:
        if _native is not None:
            tile = brush.textureImage()
            w, h = area.width() * scale, area.height() * scale
            tw, th = tile.width(), tile.height()
            if (
                tile.isNull()
                or tile.format() != RGB
                or tw & (tw - 1)
                or th & (th - 1)
                or tile.bytesPerLine() != tw * 4
            ):
                raise ValueError("Invalid paper tile")
            field = bytearray(w * h)
            angle = math.radians(29.5)
            _native.sample_paper(
                ctypes.addressof(ctypes.c_ubyte.from_buffer(field)),
                int(VoidPtr(tile.constBits())),
                tw,
                th,
                w,
                h,
                area.x() * scale,
                area.y() * scale,
                round(65536 * math.cos(angle) / size),
                round(65536 * math.sin(angle) / size),
            )
            textures.append(field)
            continue
        image = QImage(area.size() * scale, RGB)
        with QPainter(image) as p:
            p.scale(scale, scale)
            p.translate(-area.topLeft())
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            # Sample obliquely so the paper grain never follows the window grid.
            rotated = QBrush(brush)
            rotated.setTransform(QTransform().rotate(29.5).scale(size / scale, size / scale))
            p.fillRect(area, rotated)
        textures.append(image)
    return textures


def warm_paper(quality):
    """Build the reusable grain once, before the first animation starts."""
    with _paper_lock:
        paper(quality)


def layout_spec(owner, host, w, h):
    options = owner.options
    return (
        (
            w,
            h,
            options["ink_size"],
            owner.ink_quality,
            min(3, math.ceil(host.devicePixelRatioF())) if owner.ink_quality == "ultra" else None,
        ),
        protected(host, owner),
        options["ink_out"],
        options["ink_in"],
        docked(host, owner),
    )


class Contact(NamedTuple):
    """Only keep both endpoint fields while ink is settling on a screen edge."""

    start: QImage
    target: QImage | None = None
    current: QImage | None = None
    previous: tuple[QImage, tuple] | None = None


def _flow(stamp):
    return 0.5 + 0.5 * math.sin(stamp * 0.88), 0.5 + 0.5 * math.sin(stamp * 1.17 + 1.6)


def _weights(stamp, count):
    a, b = _flow(stamp)
    if count == 2:
        return (4096 - round(a * 4096), round(a * 4096), 0, 0)
    va, vb = round(a * 2048), round(b * 2048)
    return (2048 - va, va, 2048 - vb, vb)


def gpu_fields_available():
    # The Qt-only fallback keeps RGB texture images, not compact byte planes.
    return _native is not None


class _NativeMask:
    """Own the buffers until the last worker has written its disjoint rows."""

    def __init__(self, distance, fields, stamp, density):
        self.width = distance.width()
        count = self.width * distance.height()
        self.image = QImage(distance.size(), QImage.Format.Format_ARGB32_Premultiplied)
        if (
            not count
            or self.image.isNull()
            or distance.bytesPerLine() != self.width * 4
            or len(fields) not in (2, 4)
            or any(len(field) != count for field in fields)
        ):
            raise ValueError("Mismatched ink fields")
        # Detach once, before dispatch. No calls to QImage while workers write.
        self.dst = int(VoidPtr(self.image.bits()))
        self.src = int(VoidPtr(distance.constBits()))
        self.distance, self.fields = distance, fields
        self.planes = [ctypes.addressof(ctypes.c_ubyte.from_buffer(f)) for f in fields]
        if len(fields) == 2:
            self.planes *= 2
        self.weights = _weights(stamp, len(fields))
        self.table = (ctypes.c_uint32 * 256)(*coverage(density))

    def render(self, first, stop):
        # The CDLL releases the GIL for this entire contiguous range.
        offset = self.width * first
        _native.ink_mask(
            self.dst + 4 * offset,
            self.src + 4 * offset,
            *(ptr + offset for ptr in self.planes),
            self.table,
            self.width * (stop - first),
            *self.weights,
        )


def _soften_mask(image, scale):
    """Feather only the high-resolution alpha, about 0.7 logical pixels."""
    if _native is not None and hasattr(_native, "soften_ink"):
        scratch = QImage(image.size(), RGB)
        if not scratch.isNull():
            _native.soften_ink(
                int(VoidPtr(image.bits())),
                int(VoidPtr(scratch.bits())),
                image.width(),
                image.height(),
                scale,
            )
        return image
    # Portable equivalent when the optional SIMD helpers aren't available.
    for step in (1, 2, 2)[:scale]:
        for dx, dy in ((step, 0), (0, step)):
            dest = image.copy()
            with QPainter(dest) as p:
                p.setCompositionMode(MODE.CompositionMode_Source)
                p.setOpacity(1 / 3)
                p.drawImage(dx, dy, image)
                p.setOpacity(0.25)
                p.drawImage(-dx, -dy, image)
            image = dest
    return image


def _resolve_mask(area, mask, scale, output_scale):
    feather = scale == 3
    if output_scale and output_scale < scale:
        # A direct 3:1 bilinear blit would skip most of the fine samples.
        # Resolve the full band once so filtering never stops at a worker join.
        mask = mask.scaled(
            area.size() * output_scale,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        scale = output_scale
    if feather:
        mask = _soften_mask(mask, scale)
    mask.setDevicePixelRatio(scale)
    return mask


def prepare_band(area, key, cached, frame_key, gpu=None):
    """Pure image work. No widgets, native handles or pixmaps on render threads."""
    (w, h, size, quality, output_scale), boxes, outward, inward, dock = key
    scale = mask_scale(quality)
    pressure, fields = cached
    if fields is None:
        fields = material(area, size * 0.01, quality, scale)
    contact = pressure if isinstance(pressure, Contact) else None
    distance = contact.target if contact else pressure
    if distance is None:
        distance = distance_map(
            area, w, h, boxes, outward, inward, dock, scale, contact.previous if contact else None
        )
    pressure = distance
    stamp, density, amount = frame_key
    if contact and amount < 1 and distance is not contact.start:
        # Interpolate pressure *before* applying the moving grain, so pigment
        # follows the same pores as the rest of the edge, without a crossfade.
        distance = contact.start.copy()
        with QPainter(distance) as p:
            p.setOpacity(amount)
            p.drawImage(0, 0, pressure)
        pressure = Contact(contact.start, pressure, distance)
    if isinstance(fields[0], bytearray):
        mask = None
        if gpu is not None:
            mask = gpu.mask(distance, fields, _weights(stamp, len(fields)), coverage(density))
        if mask is None:
            job = _NativeMask(distance, fields, stamp, density)
            job.render(0, distance.height())
            mask = job.image
    else:
        a, b = _flow(stamp)
        flow = fields[0].copy()
        with QPainter(flow) as p:
            for image, amount in zip(fields[1:], (a, (1 - b) / (2 - b), b * 0.5)):
                p.setOpacity(amount)
                p.drawImage(0, 0, image)
        mask = threshold(distance, flow, coverage(density))
    return area, pressure, fields, _resolve_mask(area, mask, scale, output_scale)


def band_inputs(margin, key, amount=1.0):
    if margin.layout_key == key:
        return [(area, (distance, fields)) for area, distance, fields in margin.bands]
    if amount < 1 and margin.layout_key and margin.layout_key[:-1] == key[:-1]:
        # Rapid changes (left -> corner -> top) resume from the last visible
        # pressure, never from an unpresented endpoint. Paper stays immutable.
        inputs = []
        for area, old, fields in margin.bands:
            start, endpoint = (old.current, old.target) if isinstance(old, Contact) else (old, old)
            contact = Contact(start, previous=(endpoint, margin.layout_key[-1]))
            inputs.append((area, (contact, fields)))
        return inputs
    if margin.shape == key[0]:
        return [(area, (None, fields)) for area, fields in margin.textures]
    return [(area, (None, None)) for area in strips(*key[0][:2])]


def _row_counts(inputs, quality, limit):
    """Share spare workers between the longest borders and single-band mini."""
    counts = [1] * len(inputs)
    if limit <= len(inputs) or quality not in ("high", "ultra") or _native is None:
        return counts
    sizes = []
    for _, (pressure, fields) in inputs:
        # Build or morph pressure in workers as before. Slice only warm masks.
        if not isinstance(pressure, QImage) or not fields or not isinstance(fields[0], bytearray):
            return counts
        sizes.append(pressure.width() * pressure.height())
    for _ in range(min(16, limit) - len(inputs)):
        i = max(range(len(inputs)), key=lambda j: sizes[j] / (counts[j] + 1))
        # Avoid creating more Python jobs than the native pixel work warrants.
        if sizes[i] < (counts[i] + 1) * 96_000:
            break
        counts[i] += 1
    return counts


def _queue_rows(pool, ticket, ready, index, area, cached, key, frame_key, count):
    """Post independent tasks. The last to finish resolves the mask, without waiting."""
    distance, fields = cached
    scale, output = mask_scale(key[0][3]), key[0][4]
    height = distance.height()
    try:
        job = _NativeMask(distance, fields, *frame_key[:2])
    except Exception:
        logging.getLogger(__name__).exception("Ink mask allocation failed")
        ready.emit(ticket, index, False)
        return
    lock = Lock()
    remaining = count
    failed = False

    def render(part):
        nonlocal failed, remaining
        if ticket.is_set():
            return
        success = True
        try:
            job.render(height * part // count, height * (part + 1) // count)
        except Exception:
            logging.getLogger(__name__).exception("Ink row rendering failed")
            success = False
        with lock:
            failed |= not success
            remaining -= 1
            if remaining or ticket.is_set():
                return
        result = False
        if not failed:
            try:
                mask = _resolve_mask(area, job.image, scale, output)
                result = area, distance, fields, mask
            except Exception:
                logging.getLogger(__name__).exception("Ink mask filtering failed")
        if not ticket.is_set():
            ready.emit(ticket, index, result)

    for i in range(count):
        pool.start(lambda part=i: render(part))


def publish(margin, key, frame_key, parts):
    # Publish every strip atomically so the margin never lags the player.
    frames = [(area.topLeft(), mask) for area, _, _, mask in parts]
    margin.frames = margin._blend_resize(key[0], frames)
    margin.shape = key[0]
    margin.layout_key = key
    margin.stamp = frame_key
    margin.textures = [(area, fields) for area, _, fields, _ in parts]
    margin.bands = [(area, distance, fields) for area, distance, fields, _ in parts]


def wet_frame(owner, host, w, h, stamp):
    margin = host.ink_margin
    key = layout_spec(owner, host, w, h)
    frame_key = (margin.phase(stamp), owner.options["ink_density"], 1.0)
    if (
        margin._settling
        and margin.live
        and stamp == owner._edge_time
        and margin.layout_key
        and key[:-1] == margin.layout_key[:-1]
    ):
        # Moving the native window may trigger a paint before the next timer
        # tick. Keep presenting the latest complete frame on both surfaces.
        return margin.frames
    if key == margin.layout_key and (
        frame_key == margin.stamp
        or (margin.live and stamp == owner._edge_time and frame_key[1] == margin.stamp[1])
    ):
        return margin.frames
    # Synchronous path for layout changes, explicit frame captures and
    # a reveal which has to finish before its asynchronous warm-up completes.
    margin.cancel_pending()
    margin._settling = None
    parts = [
        prepare_band(area, key, cached, frame_key) for area, cached in band_inputs(margin, key)
    ]
    publish(margin, key, frame_key, parts)
    return margin.frames


def _stretch_masks(p, margin, w, h):
    """Reuse the last complete grain while the grip moves, keeping corners fixed."""
    old_w, old_h = margin.shape[:2]
    if min(w, h, old_w, old_h) <= 2 * DEPTH:
        # A very short surface has one mask rather than four edge strips.
        if len(margin.frames) == 1:
            p.drawImage(QRect(-PAD, -PAD, w + 2 * PAD, h + 2 * PAD), margin.frames[0][1])
            return True
        return False

    # Scale the middle of the horizontal bands only. Their ends must still
    # match the side bands exactly. Source rectangles use physical pixels.
    cap = PAD + min(160, min(old_w, w) // 3)
    for area, (_, image) in zip(strips(w, h), margin.frames):
        if area.width() == PAD + DEPTH:
            p.drawImage(area, image)
            continue
        ratio = image.devicePixelRatio()
        src_width = old_w + 2 * PAD
        dst_width = area.width()
        for x, width, sx, sw in (
            (0, cap, 0, cap),
            (cap, dst_width - 2 * cap, cap, src_width - 2 * cap),
            (dst_width - cap, cap, src_width - cap, cap),
        ):
            target = QRect(area.x() + x, area.y(), width, area.height())
            source = QRectF(sx * ratio, 0, sw * ratio, image.height())
            p.drawImage(QRectF(target), image, source)
    return True


def apply_ink(p, owner, host, w, h, stamp):
    # Trim the artwork in place. The outer window supplies the 76 px bleed
    # from canvas(), with the same mask coordinates as the live player.
    p.save()
    # The ink already carries fractional alpha. Antialiasing adjoining image
    # rectangles a second time leaves a visible row at 125/150/175% scaling.
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.setCompositionMode(MODE.CompositionMode_DestinationIn)
    margin = host.ink_margin
    if not margin.resizing or not margin.frames or not _stretch_masks(p, margin, w, h):
        for origin, mask in wet_frame(owner, host, w, h, stamp):
            p.drawImage(origin, mask)
    p.restore()


def silhouette(rect, active, radius):
    outline = QPainterPath()
    if active:
        outline.addRect(QRectF(rect))
    else:
        outline.addRoundedRect(QRectF(rect), radius, radius)
    return outline


def paint_edges(p, owner, rect, clip, host=None):
    p.save()
    if not owner.ink_edges_active:
        p.setPen(QPen(QColor(255, 255, 255, 58 if host is None else 50), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(clip)
    else:
        surface = host if host is not None else owner
        if host is None and not owner.entrance.isHidden() and owner.entrance.t < 0.225:
            # The pearl clears the entire canvas. No expensive invisible mask.
            p.restore()
            return
        w, h = round(rect.width()), round(rect.height())
        p.setClipRect(QRect(0, 0, w, h), Qt.ClipOperation.IntersectClip)
        apply_ink(p, owner, surface, w, h, owner._edge_time)
    p.restore()


def canvas(owner, host, width, height):
    """Render a full-density backdrop plus two centimetres of bleed per side.

    Generate the extra area from the current composited frame, so even an
    unfinished stroke or a crossfade continues over the window boundary.
    The original drawing and its coordinate system stay intact.
    """
    margin = host.ink_margin
    ratio = host.devicePixelRatioF()
    if host is owner:
        key = owner._glass_key()
    else:
        frame = host._display_bg
        key = (frame.cacheKey() if frame is not None else None,)
    key += (width, height, ratio)
    if margin.canvas_key == key:
        return margin.canvas
    area = QRect(0, 0, width, height)
    core = None
    if host is owner:
        path = silhouette(area, True, 0)
        core = owner._glass_for_frame(area, path, ratio)
    if core is None:
        core = QPixmap(area.size() * ratio)
        core.setDevicePixelRatio(ratio)
        core.fill(Qt.GlobalColor.transparent)
        with QPainter(core) as p:
            if host is owner:
                owner._paint_glass(p, area, path)
            elif frame is not None:
                p.drawPixmap(0, 0, frame)
    bleed = QPixmap(area.adjusted(-PAD, -PAD, PAD, PAD).size() * ratio)
    bleed.setDevicePixelRatio(ratio)
    bleed.fill(Qt.GlobalColor.transparent)
    with QPainter(bleed) as p:
        p.translate(PAD, PAD)
        # Reflect the local colour field about each edge, including corners.
        # Neither the source nor the visible centre is scaled to fill the bleed.
        nx, ny = math.ceil(PAD / width), math.ceil(PAD / height)
        for i in range(-nx, nx + 1):
            for j in range(-ny, ny + 1):
                p.save()
                # Match the physical texel at each join. Fractional DPI rounds
                # the core once, before reflection, on both axes.
                p.translate(
                    (i + i % 2) * core.width() / ratio,
                    (j + j % 2) * core.height() / ratio,
                )
                p.scale(1 - 2 * (i % 2), 1 - 2 * (j % 2))
                p.drawPixmap(0, 0, core)
                p.restore()
    margin.canvas_key = key
    margin.canvas = bleed
    return bleed


def _draw_resize_canvas(p, margin, w, h):
    # Reuse the full-resolution glass until the grip stops. Keep the bleed
    # at its original width so reflection axes stay on the moving edges.
    pixmap = margin.canvas
    ratio = pixmap.devicePixelRatio()
    edge = round(PAD * ratio)

    def spans(length, pixels):
        return (
            (-PAD, PAD, 0, edge),
            (0, length, edge, pixels - 2 * edge),
            (length, PAD, pixels - edge, edge),
        )

    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    for x, width, sx, sw in spans(w, pixmap.width()):
        for y, height, sy, sh in spans(h, pixmap.height()):
            p.drawPixmap(QRect(x, y, width, height), pixmap, QRect(sx, sy, sw, sh))


def paint_fringe(p, owner, rect, stamp, host, *, whole=False):
    if not owner.ink_edges_active:
        return
    p.save()
    opacity = p.opacity()
    p.setOpacity(1)
    w, h = round(rect.width()), round(rect.height())
    p.translate(rect.topLeft())
    outside = QRegion(-PAD, -PAD, w + 2 * PAD, h + 2 * PAD) - QRegion(0, 0, w, h)
    if host is owner and owner.options["snap_edges"]:
        # Bound the bleed in desktop coordinates, including the taskbar and
        # shared edges between two monitors. Keep a possible 1 px DPI gap filled.
        box = host.geometry()
        screen = QApplication.screenAt(box.center()) or host.screen()
        if screen is not None:
            area = screen.availableGeometry()
            desktop = QRegion(area)
            # While crossing monitors the player can genuinely straddle both.
            # Clipping to just the monitor with its centre chops off half the ink.
            if not area.adjusted(-1, -1, 1, 1).contains(box):
                for other in QApplication.screens():
                    if other is not screen and box.intersects(other.availableGeometry()):
                        desktop |= QRegion(other.availableGeometry())
            outside &= desktop.translated(-box.topLeft())
    if whole:
        # Keep the centre even as a dragged window crosses displays. One
        # continuous glass, mask and progress pass serves the entire surface.
        outside |= QRegion(0, 0, w, h)
    p.setClipRegion(outside, Qt.ClipOperation.IntersectClip)
    reveal = host is owner and not owner.entrance.isHidden()
    intro = host.reveal if host is not owner and host.progress < 1 else None
    if intro is not None:
        # Keep a binary clip here. Fractional coverage applied again by
        # DestinationIn would leave a bright ghost outside the wet mask.
        p.setClipPath(getattr(intro, "mask", QPainterPath()), Qt.ClipOperation.IntersectClip)
    margin = host.ink_margin
    if whole and margin.resizing and margin.canvas is not None:
        _draw_resize_canvas(p, margin, w, h)
    else:
        p.drawPixmap(-PAD, -PAD, canvas(owner, host, w, h))
    # Extend the actual playhead and the seek halo, in panel coordinates.
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if host is owner:
        owner._paint_elapsed(p, w, h, owner.compact_bar.isVisibleTo(owner), bleed=PAD)
        owner.impact.paint(p)
    elif host.card:
        owner.paint_playhead(p, w, h, shade=True, bleed=PAD)
    apply_ink(p, owner, host, w, h, stamp)
    if intro is not None and hasattr(intro, "mask"):
        intro.paint_tips(p)
    if reveal and not owner.entrance.mask_image.isNull():
        p.setCompositionMode(MODE.CompositionMode_DestinationIn)
        p.drawImage(QPoint(-PAD, -PAD), owner.entrance.mask_image)
    if opacity < 1:
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setCompositionMode(MODE.CompositionMode_DestinationIn)
        p.fillRect(outside.boundingRect(), QColor(0, 0, 0, round(255 * opacity)))
    p.restore()


class InkMargin(QWidget):
    """Input-transparent continuation of the ink past the window bounds."""

    prepared = Signal(object, int, object)

    def __init__(self, host, owner, margin=0):
        flags = Qt.WindowType
        super().__init__(
            host,
            flags.Tool
            | flags.WindowDoesNotAcceptFocus
            | flags.FramelessWindowHint
            | flags.WindowTransparentForInput
            | flags.NoDropShadowWindowHint,
        )
        self.host = host
        self.owner = owner
        self.margin = margin
        self.prepared.connect(self._collect, Qt.ConnectionType.QueuedConnection)
        self._batch = None
        self._strength = 0.0
        self._drag_frame = None
        self._drag_dirty = False
        self._capturing = False
        self.resizing = False
        self._time_offset = 0.0
        self._held_time = None
        self.clear_frame()
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.hide()
        host.installEventFilter(self)

    def cancel_pending(self):
        self._ready = None
        if self._batch is not None:
            self._batch[0].set()
            self._batch = None

    def clear_frame(self):
        self.live = False
        self.cancel_pending()
        self._settling = None
        self.canvas = None
        self.canvas_key = None
        self.textures = []
        self.shape = None
        self.bands = []
        self.frames = []
        self.layout_key = None
        self.stamp = None
        self._resize_blend = None

    def phase(self, stamp):
        # The Windows flyout shares the timer, but must keep its own clock.
        return self._held_time if self._held_time is not None else stamp - self._time_offset

    def _blend_resize(self, shape, frames):
        """Hand off the preview without replacing the stretched grain in one tick."""
        if self.resizing and self.frames and self.shape != shape:
            width, height = shape[:2]
            # Project the final preview once, at mask resolution. Only the four
            # narrow edge strips need blending, never the centre or controls.
            preview = []
            for origin, target in frames:
                image = QImage(target.size(), target.format())
                image.setDevicePixelRatio(target.devicePixelRatio())
                image.fill(Qt.GlobalColor.white)
                with QPainter(image) as p:
                    p.translate(-origin)
                    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                    p.setCompositionMode(MODE.CompositionMode_Source)
                    if not _stretch_masks(p, self, width, height):
                        return frames
                preview.append((origin, image))
            self._resize_blend = (shape, self._held_time, preview)
            return preview
        if self._resize_blend is None:
            return frames
        size, start, preview = self._resize_blend
        if size != shape:
            self._resize_blend = None
            return frames
        t = ramp((self.phase(self.owner._edge_time) - start) / 0.24)
        if t >= 1:
            self._resize_blend = None
            return frames
        if t <= 0:
            return preview
        result = []
        for (origin, source), (_, target) in zip(preview, frames):
            image = source.copy()
            with QPainter(image) as p:
                # Interpolate alpha once. SourceOver would fill transparent
                # pores instead of interpolating them.
                p.setCompositionMode(MODE.CompositionMode_Source)
                p.setOpacity(t)
                p.drawImage(0, 0, target)
            result.append((origin, image))
        return result

    def _spec(self):
        width = self.host.width() if self.host is self.owner else self.host.panel_width
        return layout_spec(self.owner, self.host, width, self.host.height())

    def _contact_changed(self):
        """Track magnetic contact during a drag, including after mouse release."""
        if self.host is not self.owner or not self.layout_key:
            return
        target = docked(self.host, self.owner)
        previous = self._settling[0] if self._settling else self.layout_key[-1]
        if previous == target:
            return
        self.cancel_pending()
        self._settling = None
        if (
            self.owner.ink_edges_active
            and self.owner.options["snap_edges"]
            and self.owner.position_timer.isActive()
            and (self.dragging or self.owner.drag_origin is not None or self.owner._drag_started)
        ):
            self._settling = (target, monotonic(), bool(set(target) - set(previous)))
            self.live = True
        if not self.dragging:
            self.host.update()

    def _contact_amount(self, key):
        if not self._settling or key[-1] != self._settling[0]:
            return 1.0
        _, start, attaching = self._settling
        t = ramp((monotonic() - start) / 0.48)
        # Most pores fill at low pressure. Spend more of the motion near
        # that end, in either direction, without changing the ink speed.
        return t * t if attaching else 1 - (1 - t) ** 2

    def prepare(self, stamp, *, preload=False):
        """One frame in flight per surface, regardless of load or monitor speed."""
        host, owner = self.host, self.owner
        # A session can appear while a hidden 64 px volume strip is warming
        # up. Don't wait for obsolete work before starting the wider card.
        if preload and host is not owner and self._batch is not None and self._batch[1] != self._spec():
            self.cancel_pending()
        if (
            self._batch is not None
            or (self.resizing and owner._is_resizing)
            or (not preload and not host.isVisible())
            or owner._shutdown_done
            or not owner.ink_edges_active
            or not owner.position_timer.isActive()
        ):
            return
        self.live = True
        key = self._spec()
        self._present_ready(key)
        amount = self._contact_amount(key)
        frame_key = (self.phase(stamp), owner.options["ink_density"], amount)
        if self.layout_key == key and (preload or self.stamp == frame_key):
            return
        inputs = band_inputs(self, key, amount)
        ticket = Event()
        self._batch = (ticket, key, frame_key, [None] * len(inputs))
        ready = self.prepared
        priority = 2 if self.shape != key[0] else 0
        pool = owner._render_pool
        counts = _row_counts(inputs, owner.ink_quality, pool.maxThreadCount())
        gpu = owner._active_gpu
        # Auto splits work between devices: send the largest strip to OpenCL
        # while the CPU processes other strips. Never wait for a GPU on the UI.
        largest = max(
            range(len(inputs)), key=lambda i: inputs[i][0].width() * inputs[i][0].height()
        )
        for index, (area, cached) in enumerate(inputs):
            device = gpu if owner.render_device == "gpu" or index == largest else None
            if device is None and counts[index] > 1:
                _queue_rows(pool, ticket, ready, index, area, cached, key, frame_key, counts[index])
                continue

            def render(i=index, region=area, reuse=cached, accelerator=device):
                if ticket.is_set():
                    return
                try:
                    result = prepare_band(region, key, reuse, frame_key, accelerator)
                    if accelerator is not None and accelerator.error:
                        owner.gpu_checked.emit(accelerator, False)
                except Exception:
                    logging.getLogger(__name__).exception("Ink rendering failed")
                    result = False
                if not ticket.is_set():
                    ready.emit(ticket, i, result)

            pool.start(render, priority)

    def _collect(self, ticket, index, result):
        batch = self._batch
        if not batch or batch[0] is not ticket:
            return
        _, key, frame_key, parts = batch
        parts[index] = result
        if any(part is None for part in parts):
            return
        self._batch = None
        if not all(parts) or self.owner._shutdown_done or not self.owner.ink_edges_active:
            if self.resizing:
                self.end_drag()
            return
        # A queued worker signal can arrive between painting the centre and
        # painting the fringe (particularly during grab-and-drag). Latch the
        # complete frame at the next shared tick, never between the two paints.
        self._ready = (key, frame_key, parts)
        if self.resizing:
            # Release the single-window preview only once the final grain
            # is ready. A late result for another size cannot replace it.
            self._present_ready(self._spec())
            self.end_resize()
        elif (
            not self.frames
            or not self.owner.position_timer.isActive()
            or (self.host is not self.owner and (not self.host.isVisible() or self.host.progress < 0.235))
        ):
            self._present_ready(self._spec())

    def _present_ready(self, layout):
        if self._ready is None:
            return
        key, frame_key, parts = self._ready
        self._ready = None
        if key != layout or frame_key[1] != self.owner.options["ink_density"]:
            return
        if self.stamp is not None and frame_key[0] < self.stamp[0]:
            return
        publish(self, key, frame_key, parts)
        if frame_key[2] == 1:
            self._settling = None

    def begin_resize(self):
        if not self.owner.ink_edges_active:
            return
        if not self.dragging:
            self.sync()
            self.begin_drag()
        if self.dragging and self.frames:
            self.cancel_pending()
            self._settling = None
            self.resizing = True

    def end_resize(self):
        if not self.resizing or self.owner._is_resizing:
            return
        if self.layout_key != self._spec():
            self.prepare(self.owner._edge_time, preload=True)
            if self._batch is not None:
                return
        self.end_drag()

    def begin_drag(self):
        """Present the player and its bleed in one native surface while moving.

        The original window still owns mouse capture. Its independent native
        moves must not expose a frame between the centre and the ink margin.
        """
        host = self.host
        if (
            self._drag_frame is not None
            or not self.isVisible()
            or not self.owner.ink_edges_active
            or host.drop.kind
            or not host.entrance.isHidden()
            or not host.windowOpacity()
        ):
            return
        self._drag_opacity = host.windowOpacity()
        # Freeze the last *published* grain. A worker may already be a frame
        # ahead. Magnet pressure still evolves independently of this phase.
        self.cancel_pending()
        self._held_time = self.stamp[0] if self.stamp else self.phase(host._edge_time)
        host._hold_drag_brush()
        self._capture_controls()
        self.repaint()
        host.setWindowOpacity(0.0)
        host.settings_panel.keep_above_player()

    @property
    def dragging(self):
        return self._drag_frame is not None

    def _capture_controls(self):
        # The foreground is independent of every ink and timeline frame.
        # Let Qt draw live text and controls on transparency, without painting
        # the glass or asking for a second ink mask.
        self._capturing = True
        try:
            self._drag_frame = self.host.grab()
            self._drag_dirty = False
        finally:
            self._capturing = False

    def _follow_host(self):
        target = self.host.pos() - QPoint(PAD, PAD)
        if self.pos() != target:
            # Keep mouse movement independent from the ink/foreground clock.
            self.move(target)

    def end_drag(self):
        self.resizing = False
        if self._drag_frame is None:
            return
        self._drag_frame = None
        self._drag_dirty = False
        self._time_offset = self.host._edge_time - self._held_time
        self._held_time = None
        if self.host.isVisible():
            self.host.repaint()
        self.host.setWindowOpacity(self._drag_opacity)
        # Clear the centre even though normal repaints only update the fringe.
        if self.isVisible():
            self.repaint()
        self.host._resume_drag_brush()

    def eventFilter(self, watched, event):
        if watched is self.host:
            if event.type() in (QEvent.Type.Hide, QEvent.Type.Close):
                self.end_drag()
                self.hide()
                # Retain only the current geometry's reusable fields for the
                # next opening. Do not retain frame content or old artwork.
                self.cancel_pending()
                self.canvas = self.canvas_key = None
                if self._settling or not self.owner.ink_edges_active or self.owner._shutdown_done:
                    self.clear_frame()
            elif self.resizing:
                # The grip polls through native ungrabs. Resize only after
                # the host has laid out its controls, not in this early filter.
                if event.type() == QEvent.Type.Move:
                    self._follow_host()
            elif event.type() in (QEvent.Type.UngrabMouse, QEvent.Type.WindowDeactivate):
                if self.dragging and self.owner._dock_motion.state() != QAbstractAnimation.State.Running:
                    self.end_drag()
            elif event.type() in (QEvent.Type.Move, QEvent.Type.Resize):
                if event.type() == QEvent.Type.Move:
                    self._contact_changed()
                    if self.dragging and self.isVisible():
                        self._follow_host()
                        return False
                if self.isVisible():
                    self.sync()
        return False

    def sync(self):
        host = self.host
        owner = self.owner
        if not owner.ink_edges_active:
            paper.cache_clear()
        if (
            owner._shutdown_done
            or not owner.ink_edges_active
            or not host.isVisible()
            or host.isMinimized()
        ):
            self.end_drag()
            self.hide()
            if owner._shutdown_done or not owner.ink_edges_active:
                self.clear_frame()
            return
        if host.drop.kind or host.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen):
            self.hide()
            return
        if host is owner:
            key = "mini_transparency" if owner._idle_geometry is not None else "player_transparency"
            strength = 1 - owner.options[key] / 100
            if not owner.entrance.isHidden() and (
                owner.entrance.t < 0.225 or owner.entrance.mask_image.isNull()
            ):
                strength = 0
        else:
            strength = host.alpha if host.progress >= 0.235 else 0
        if strength <= 0.001:
            self.end_drag()
            self.hide()
            return
        self._strength = strength
        target = host.geometry().adjusted(self.margin - PAD, -PAD, PAD - self.margin, PAD)
        if self.geometry() != target:
            self.setGeometry(target)
        if not self.isVisible():
            self.show()
            if host is owner:
                owner.settings_panel.keep_above_player()
        if self.dragging:
            if (
                self._drag_dirty
                or self._drag_frame.devicePixelRatio() != host.devicePixelRatioF()
                or self._drag_frame.size() != host.size() * host.devicePixelRatioF()
            ):
                self._capture_controls()
            self.update()
            return
        self.refresh_fringe()

    def refresh_fringe(self, left=None, right=None):
        """Keep shading changes in step with the host without redrawing its centre."""
        if not self.isVisible():
            return
        if self.dragging:
            # The next ink tick already samples progress and the current art.
            return
        area = self.rect()
        outside = QRegion(area) - QRegion(area.adjusted(PAD, PAD, -PAD, -PAD))
        if left is not None:
            outside &= QRegion(left + PAD, 0, right - left, area.height())
        self.update(outside)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setOpacity(self._strength)
            rect = QRectF(self.rect().adjusted(PAD, PAD, -PAD, -PAD))
            paint_fringe(p, self.owner, rect, self.owner._edge_time, self.host, whole=self.dragging)
            if self.dragging:
                p.setOpacity(1.0)
                p.drawPixmap(PAD, PAD, self._drag_frame)
