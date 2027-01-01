"""Generate a painting from a sleeve. All rendering runs on worker-owned QImages."""

from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)

import brush_motion

W, H = 720, 400
STEP = 16
COLS, ROWS = W // STEP + 1, H // STEP + 1

# Only grid points inside the sampling radius change weight. Cache the
# offsets once; the selected anchors and RNG sequence stay identical.
_ANCHOR_RADIUS_SQUARED = 110
_ANCHOR_RADIUS = math.isqrt(_ANCHOR_RADIUS_SQUARED)
_ANCHOR_OFFSETS = tuple(
    (dx, dy, (dx * dx + dy * dy) / _ANCHOR_RADIUS_SQUARED)
    for dy in range(-_ANCHOR_RADIUS, _ANCHOR_RADIUS + 1)
    for dx in range(-_ANCHOR_RADIUS, _ANCHOR_RADIUS + 1)
    if dx * dx + dy * dy < _ANCHOR_RADIUS_SQUARED
)


def mix(a, b, t, alpha=255):
    s = 1 - t
    return QColor(
        round(s * a.red() + t * b.red()),
        round(s * a.green() + t * b.green()),
        round(s * a.blue() + t * b.blue()),
        alpha,
    )


def primer(art):
    """Lay down a clean tint. Only the palette survives, never the cover layout."""
    sample = art.scaled(
        16, 16, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
    )
    swatches = sorted(
        (sample.pixelColor(x, y) for y in range(16) for x in range(16)),
        key=lambda c: (c.lightness(), c.rgb()),
    )

    def average(group):
        channels = zip(*(c.getRgb()[:3] for c in group))
        return QColor(*(round(sum(channel) / len(group)) for channel in channels))

    dark, mid, light = average(swatches[:80]), average(swatches[80:192]), average(swatches[192:])
    ink = mix(dark, QColor("#0a0d19"), 0.48)
    wash = QLinearGradient(0.0, H, W, 0.0)
    wash.setColorAt(0.0, mix(ink, mid, 0.32))
    wash.setColorAt(0.55, mix(ink, mid, 0.53))
    wash.setColorAt(1.0, mix(ink, light, 0.46))
    base = QImage(W, H, QImage.Format.Format_RGB32)
    with QPainter(base) as p:
        p.fillRect(base.rect(), wash)
    return base


def analyse(art, rng):
    """Sample the spatial colour structure, including edges of equal luminance."""
    sample = art.scaled(
        COLS, ROWS, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
    )
    colors = [sample.pixelColor(x, y) for y in range(ROWS) for x in range(COLS)]
    rgb = [c.getRgb()[:3] for c in colors]
    light = [(r * 2 + g * 5 + b) / 2040 for r, g, b in rgb]
    ordered = sorted(range(len(colors)), key=light.__getitem__)
    ink = mix(colors[ordered[35]], QColor("#060a1a"), 0.72)
    bright = colors[ordered[-31]]
    pearl = mix(bright, QColor("#fff3e4"), 0.45 + 0.36 * (1 - light[ordered[-31]]))
    accent = max(colors, key=lambda c: c.saturation() * c.value())
    span = light[ordered[-31]] - light[ordered[35]]
    vectors, weights = [], []
    for i, c in enumerate(colors):
        y, x = divmod(i, COLS)
        left, right = rgb[i - (x > 0)], rgb[i + (x < COLS - 1)]
        up, down = rgb[i - COLS * (y > 0)], rgb[i + COLS * (y < ROWS - 1)]
        # Orient each sample along its strongest channel transition.
        dx, dy = max(
            ((right[k] - left[k], down[k] - up[k]) for k in range(3)),
            key=lambda v: v[0] ** 2 + v[1] ** 2,
        )
        magnitude = math.hypot(dx, dy)
        vectors.append((-dy / (42 + magnitude), dx / (42 + magnitude)))
        weights.append(
            0.045 + 0.6 * c.saturationF() * c.valueF() + magnitude / 145 + 0.25 * light[i] ** 2
        )
    # Weighted, separated sampling avoids placing all the focal points on
    # a single high-contrast letter or on a white border.
    density = sum(math.hypot(*v) for v in vectors) / len(vectors)
    count = round(rng.uniform(3.2, 6.7) + density * 4)
    anchors = []
    for _ in range(count):
        i = rng.choices(range(len(colors)), weights, k=1)[0]
        y, x = divmod(i, COLS)
        anchors.append((x * STEP, y * STEP, colors[i], vectors[i], light[i]))
        for dx, dy, factor in _ANCHOR_OFFSETS:
            if 0 <= x + dx < COLS and 0 <= y + dy < ROWS:
                weights[i + dy * COLS + dx] *= factor
    return colors, vectors, anchors, ink, pearl, accent, span, density


class Flow:
    """A continuous direction field built once and interpolated across all passes."""

    def __init__(self, vectors, anchors, density, rng):
        u = rng.uniform
        # Mix rotation, attraction and shear around each focus. A sleeve with
        # straight high-contrast edges also influences the overall drift.
        axes = []
        for x, y, color, (tx, ty), light in anchors:
            radius = u(70, 235)
            angle = u(0, math.tau) + light * math.pi
            strength = u(0.8, 2.8) * (1 + color.saturationF() * 0.46)
            axes.append(
                (
                    x,
                    y,
                    1 / radius,
                    math.sin(angle) * strength,
                    math.cos(angle) * strength * 0.76,
                    tx,
                    ty,
                )
            )
        a = u(0, math.tau)
        # A directional image biases the whole canvas towards its dominant
        # edge axis. Work with double angles to merge opposite directions.
        axis = sum(complex(x, y) ** 2 for x, y in vectors)
        alignment = min(1.0, abs(axis) / (sum(x * x + y * y for x, y in vectors) + 0.001))
        bias = 0.08 + 2.25 * rng.random() ** 2 + 0.48 * alignment
        a = (1 - alignment) * a + alignment * 0.5 * math.atan2(axis.imag, axis.real)
        bx = bias * math.cos(a) + anchors[0][3][0] * 0.63
        by = bias * math.sin(a) + anchors[0][3][1] * 0.63
        shear = u(-0.87, 0.87)
        warp = u(0.12, 0.98)
        self.straightness = min(0.95, bias * 0.32 + u(0.0, 0.34))
        waves = []
        for freq in (0.006, 0.013, 0.023):
            angle = u(0, math.tau) + a * alignment
            k = freq * u(0.7, 1.35)
            fx, fy = k * math.cos(angle), k * math.sin(angle)
            waves.append(
                (
                    fx,
                    fy,
                    math.hypot(fx, fy),
                    u(0, math.tau),
                    warp * (0.008 / freq) ** 0.72,
                )
            )
        self.grid = []
        for i, (tx, ty) in enumerate(vectors):
            row, col = divmod(i, COLS)
            x, y = col * STEP, row * STEP
            vx = bx + shear * (y / H - 0.5)
            vy = by + shear * (x / W - 0.5)
            for fx, fy, frequency, phase, amplitude in waves:
                v = amplitude * math.sin(x * fx + y * fy + phase) / frequency
                vx -= v * fy
                vy += v * fx
            for ax, ay, scale, curl, pull, ex, ey in axes:
                dx, dy = (x - ax) * scale, (y - ay) * scale
                gain = 1 / (0.61 + dx * dx + dy * dy) ** 1.55
                vx += gain * (pull * dx - curl * dy + ex * 0.53)
                vy += gain * (pull * dy + curl * dx + ey * 0.53)
            # Tangents have no intrinsic sign. Align their sign to the
            # surrounding current to keep nearby strokes flowing together.
            strength = math.copysign(0.65 + density * 0.9, vx * tx + vy * ty)
            self.grid.append(complex(vx + strength * tx, vy + strength * ty))

    def at(self, z):
        x, y = z.real / STEP, z.imag / STEP
        # Most midpoints lie inside the grid and need no clipping.
        if x < 0.0:
            x = 0.0
        elif x > COLS - 1.0001:
            x = COLS - 1.0001
        if y < 0.0:
            y = 0.0
        elif y > ROWS - 1.0001:
            y = ROWS - 1.0001
        j, k = int(x), int(y)
        i = k * COLS + j
        a, b = x - j, y - k
        g = self.grid
        return (g[i] * (1 - a) + g[i + 1] * a) * (1 - b) + (
            g[i + COLS] * (1 - a) + g[i + COLS + 1] * a
        ) * b

    def trace(self, center, length, angle, inertia, step):
        # Trace both ways using midpoint integration. The inertial component
        # keeps a brush from doubling back on itself at a stagnation point.
        points = []
        turn = complex(math.cos(angle), math.sin(angle))
        n = max(3, round(0.5 * length / step))
        origin = self.at(center) * turn
        speed = abs(origin)
        direction = origin / speed if speed > 0.001 else turn
        half_step = 0.5 * step
        for sign in (-1, 1):
            z = center
            v = direction * sign
            if sign == 1:
                points.reverse()
                points.append(z)
            for _ in range(n):
                current = self.at(z + v * half_step) * turn * sign
                speed = abs(current)
                if speed > 0.001:
                    next_v = inertia * v + (1 - inertia) * current / speed
                    v = next_v / max(0.001, abs(next_v))
                z += v * step
                points.append(z)
                if not (-95 < z.real < W + 95 and -95 < z.imag < H + 95):
                    break
        return points


def paint_stroke(p, points, width, color, ink, pearl, opacity, hairs, dry, rng):
    """Pressure ribbon with two independent edges, broken bristles and pigment ridges."""
    u = rng.uniform
    n = len(points) - 1
    if n < 3:
        return
    start, end = points[0], points[-1]
    pressure, phase = u(0.18, 1.16), u(0, math.tau)
    load = u(0.0, 0.8) * dry
    lean = u(-0.55, 0.55)
    left, right, normals = [], [], []
    tooth = 0.024 + dry * 0.15
    for j, z in enumerate(points):
        t = j / n
        tangent = points[min(j + 1, n)] - points[max(0, j - 1)]
        profile = math.sin(math.pi * t) ** pressure
        radius = (
            width
            * (load + (1 - load) * profile)
            * (1 + lean * (t - 0.5) + 0.1 * math.sin(phase + 8 * t))
        )
        normal = 1j * tangent * (radius / max(0.01, abs(tangent)))
        normals.append(normal)
        left.append(z + normal * (1 + u(-tooth, tooth)))
        right.append(z - normal * (1 + u(-tooth, tooth)))
    path = QPainterPath()
    path.moveTo(left[0].real, left[0].imag)
    for z in left[1:]:
        path.lineTo(z.real, z.imag)
    for z in reversed(right):
        path.lineTo(z.real, z.imag)
    path.closeSubpath()
    grad = QLinearGradient(start.real, start.imag, end.real, end.imag)
    grad.setColorAt(0, mix(color, ink, u(0.14, 0.66), opacity))
    grad.setColorAt(u(0.31, 0.66), mix(color, pearl, u(0.0, 0.13), opacity))
    grad.setColorAt(1, mix(color, pearl, u(0.05, 0.46), round(opacity * u(0.34, 0.89))))
    if isinstance(p, brush_motion.RecordingPainter):
        p.ribbon(left, right)
    p.fillPath(path, grad)
    if not hairs:
        return
    for h in range(hairs):
        k = u(-1.04, 1.04)
        if h < 2:
            k = -0.92 if h == 0 else 0.86
        first = int(n * u(0, 0.35))
        last = int(n * u(0.62, 1))
        strand = QPainterPath()
        for j in range(first, last + 1):
            z = points[j] + normals[j] * (k + u(-0.018, 0.018))
            if j == first or rng.random() < dry * 0.067:
                strand.moveTo(z.real, z.imag)
            else:
                strand.lineTo(z.real, z.imag)
        tone = pearl if k > 0 else ink
        tint = mix(color, tone, u(0.34, 0.96), rng.randint(38, 125))
        p.setPen(
            QPen(
                tint,
                u(0.48, max(1.05, width * 0.072)),
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        p.drawPath(strand)


def render(art, cover, seed, blur, publish=None, plan=None):
    """Build the same final surface for live, prefetched and low-power rendering."""
    rng = random.Random(seed)
    u = rng.uniform
    colors, vectors, anchors, ink, pearl, accent, span, density = analyse(art, rng)
    field = Flow(vectors, anchors, density, rng)
    # Continuous controls shared by the painting, varied locally at each mark.
    dry = u(0.06, 0.89)
    momentum = 0.24 + 0.65 * field.straightness
    scale = u(0.74, 1.3)
    scatter = 0.035 + 0.51 * rng.random() ** 1.65
    tilt = u(-0.56, 0.56)
    impasto = u(0.12, 0.98)
    stretch = u(0.61, 1.43)
    drift = u(25, 94)
    relief = u(0.12, 0.95)
    grain = u(0.04, 0.91)
    location = complex(cover.center().x() * W, cover.center().y() * H)

    def index(z):
        x = max(0, min(COLS - 1, round(z.real / STEP)))
        y = max(0, min(ROWS - 1, round(z.imag / STEP)))
        return y * COLS + x

    def colour(z):
        v = field.at(z)
        source = colors[index(z + v * (drift / (0.9 + abs(v))))]
        if source.saturation() > 15:
            source = QColor.fromHsv(
                source.hue(),
                min(250, round(source.saturation() * 1.14)),
                min(248, round(source.value() * 1.03 + 16)),
            )
        return source

    canvas = primer(art)
    p = brush_motion.RecordingPainter(canvas, plan) if plan is not None else QPainter(canvas)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(Qt.BrushStyle.NoBrush)

    def wash(x, y, r, c, alpha):
        light = QRadialGradient(QPointF(x, y), r)
        light.setColorAt(0, mix(c, c, 0, alpha))
        light.setColorAt(1, mix(c, c, 0, 0))
        p.fillRect(canvas.rect(), light)

    def gesture(z, length, width, tint, alpha, hairs, bend, step=12):
        points = field.trace(z, length, bend, momentum, step)
        paint_stroke(p, points, width, tint, ink, pearl, alpha, hairs, dry, rng)
        return points

    try:
        # Keep one or two quieter regions to contrast the densely worked areas.
        for x, y, c, _, value in anchors:
            wash(
                x,
                y,
                u(116, 290),
                mix(c, pearl if value > 0.45 else ink, 0.19),
                rng.randint(104, 198),
            )
        for i in range(24):
            z = complex(u(-15, W + 15), u(-25, H + 25))
            tint = mix(colour(z), rng.choice((ink, accent, pearl)), u(0.12, 0.47))
            gesture(
                z,
                u(345, 875) * stretch,
                u(38, 113) * scale,
                tint,
                rng.randint(95, 186),
                0,
                tilt + u(-scatter, scatter),
                18,
            )
        if publish:
            publish(canvas.copy(), 0)

        # Build groups of related ribbons from prominent edges. Each group
        # has its own orientation, pressure and length distribution.
        flecks = []
        for ax, ay, c, (tx, ty), light in anchors:
            focus = complex(ax, ay)
            v = field.at(focus)
            slope = math.atan2(v.imag, v.real)
            cross = complex(-math.sin(slope), math.cos(slope))
            count = rng.randint(4, 8)
            spacing = u(14, 48)
            angle = u(-scatter, scatter) + (ty * v.real - tx * v.imag) * 0.28
            spread = u(0.01, 0.38) * (1 - 0.83 * field.straightness)
            reach = u(208, 630) * stretch
            for j in range(count):
                offset = j - (count - 1) * 0.5
                z = focus + cross * (offset * spacing + 1j * u(-77, 77))
                if not (-48 < z.real < W + 48 and -48 < z.imag < H + 48):
                    continue
                tint = mix(colour(z), c, u(0.18, 0.62))
                shade = u(-0.57, 0.42)
                tint = mix(tint, ink if shade < 0 else pearl, abs(shade))
                width = u(8, 38) * scale
                line = gesture(
                    z,
                    reach * u(0.53, 1.23),
                    width,
                    tint,
                    rng.randint(134, 219),
                    rng.randint(5, 11),
                    angle + spread * offset,
                )
                if len(line) > 5:
                    flecks.append((line[len(line) // 2], width, tint))
            # Raised paint catches light along nearby contours. The number
            # and spacing of parallel knife marks vary with the local edge.
            for _ in range(round(12 * grain**2 * (1 + math.hypot(tx, ty)))):
                pos = focus + cross * complex(u(-48, 48), u(-55, 55))
                tint = mix(c, pearl if rng.random() < light + 0.14 else ink, u(0.36, 0.93))
                gesture(
                    pos,
                    u(55, 278) * stretch,
                    u(0.6, 6),
                    tint,
                    rng.randint(79, 180),
                    0,
                    angle + u(-0.025, 0.025),
                    9,
                )
            wash(ax, ay, u(50, 191), mix(c, pearl, 0.47), round(34 + 68 * (1 - span)))
        if publish:
            publish(canvas.copy(), 1)

        # Return to the wet paint with progressively smaller tools. Short
        # neighbouring gestures echo each other without reusing any path.
        for _ in range(round(46 + impasto * 34)):
            center = complex(u(0, W), u(0, H))
            if flecks and rng.random() < 0.54:
                z, width, _ = rng.choice(flecks)
                center = z + complex(rng.gauss(0, width * 1.6), rng.gauss(0, width * 1.6))
            shade = u(-0.74, 0.81)
            tint = mix(colour(center), ink if shade < 0 else pearl, abs(shade))
            size = u(0.32, 1.34) * (0.72 + relief * 0.52)
            bend = rng.gauss(0, scatter + 0.1)
            line = gesture(
                center,
                u(42, 233) * size * stretch,
                u(2, 15) * size,
                tint,
                rng.randint(112, 218),
                rng.randint(2, 5),
                bend,
                8,
            )
            if len(line) < 5:
                continue
            # Delicate broken dabs echo the direction of the parent stroke.
            for _ in range(rng.randint(2, 9)):
                j = rng.randrange(1, len(line) - 1)
                v = line[j + 1] - line[j - 1]
                z = line[j] + v * complex(u(-0.33, 0.33), rng.gauss(0, 0.68))
                end = z + v * complex(u(0.12, 1.46), u(-0.14, 0.14))
                tint2 = mix(tint, pearl, u(0.0, 0.48), rng.randint(50, 159))
                p.setPen(
                    QPen(tint2, u(0.65, 3.8) * size, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                )
                p.drawLine(QPointF(z.real, z.imag), QPointF(end.real, end.imag))
        # Pigment deposited in sweeping clusters. These are short, broken
        # impasto marks, individually lit along the same local normal.
        for _ in range(round(4 + 32 * relief**2)):
            point = complex(u(0, W), u(0, H))
            tint = mix(colour(point), pearl if rng.random() < 0.58 else ink, u(0.27, 0.75))
            size = u(0.7, 1.8)
            shadow = mix(tint, ink, 0.42, 112)
            for _ in range(rng.randint(6, 21)):
                z = point + complex(rng.gauss(0, 34 * size), rng.gauss(0, 22 * size))
                v = field.at(z)
                v = v / max(0.01, abs(v)) * size
                tip = z + v * complex(u(4.0, 17.0), rng.gauss(0, 1.7))
                ridge = v * 1j
                width = u(1.7, 5.3) * size
                p.setPen(
                    QPen(
                        shadow,
                        width,
                        Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap,
                    )
                )
                p.drawLine(QPointF(z.real, z.imag), QPointF(tip.real, tip.imag))
                p.setPen(
                    QPen(
                        mix(tint, pearl, u(0.0, 0.55), 166),
                        width * 0.6,
                        Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap,
                    )
                )
                p.drawLine(QPointF((z + ridge).real, (z + ridge).imag), QPointF(tip.real, tip.imag))
        for _ in range(round(12 + dry * 23)):
            z = complex(u(0, W), u(0, H))
            gesture(
                z,
                u(84, 361),
                u(0.5, 2.4),
                mix(colour(z), pearl, u(0.35, 0.91)),
                rng.randint(92, 193),
                0,
                rng.gauss(0, scatter * 0.5),
                9,
            )
        p.setPen(Qt.PenStyle.NoPen)
        for z, width, tint in flecks:
            if rng.random() > impasto * 0.72:
                continue
            for _ in range(rng.randint(4, 18)):
                r = 0.45 + 3.1 * rng.random() ** 3
                p.setBrush(mix(tint, pearl, u(0.21, 0.98), rng.randint(64, 182)))
                p.drawEllipse(
                    QPointF(rng.gauss(z.real, width), rng.gauss(z.imag, width * 0.75)),
                    r,
                    r * u(0.51, 1.2),
                )
        wash(location.real, location.imag, 142, ink, 96)
        if blur:
            small = canvas.scaled(
                96,
                54,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            p.setOpacity(0.28 * blur / 100)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawImage(canvas.rect(), small)
    finally:
        p.end()
    return canvas
