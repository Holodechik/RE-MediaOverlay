"""Offline checks for parallel row ownership, budget changes and cancellation."""

from unittest.mock import patch

from PySide6.QtCore import QThreadPool, QTimer

import ink_margin as ink


def check_pressure():
    """Rebuilding just the contact area must preserve every other texel."""
    for w, h, scale in ((447, 97, 1), (613, 231, 2), (711, 267, 3)):
        boxes = ((10, 8, 201, 28), (w - 41, 12, 24, 24), (5, h - 46, w - 10, 41))
        for area in ink.strips(w, h):
            previous = None
            for dock in ((), (0,), (0, 1), (1,), (1, 2), (2,), (2, 3), (3,), ()):
                args = (area, w, h, boxes, 72, 62, dock, scale)
                expected = ink.distance_map(*args)
                actual = ink.distance_map(*args, previous=previous)
                assert actual == expected, (area, dock, scale)
                previous = actual, dock


def check_frame(width, height, quality, output_scale):
    key = ((width, height, 96, quality, output_scale), ((14, 8, 24, 24),), 43, 37, ())
    host.ink_quality = quality
    margin._spec = lambda: key
    margin.clear_frame()
    initial = (1.0, 94, 1.0)
    parts = [
        ink.prepare_band(area, key, (None, None), initial) for area in ink.strips(width, height)
    ]
    ink.publish(margin, key, initial, parts)
    inputs = ink.band_inputs(margin, key)
    assert ink._row_counts(inputs, "medium", 16) == [1] * len(inputs)
    for limit in (1, 4, 8, 12, 16):
        pool.setMaxThreadCount(limit)
        stamp = 1.0 + limit / 5
        counts = ink._row_counts(inputs, quality, limit)
        assert len(inputs) <= sum(counts) <= max(limit, len(inputs))
        if ink._native and width > 1000:
            assert sum(counts) == max(limit, len(inputs))
        with patch.object(pool, "start", wraps=pool.start) as dispatch:
            margin.prepare(stamp)
            assert dispatch.call_count == sum(counts)
        # Reducing the limit must not starve a task waiting for its peers.
        pool.setMaxThreadCount(1)
        assert pool.waitForDone(6000)
        app.processEvents()
        assert margin._batch is None
        margin._present_ready(key)
        assert margin.stamp == (stamp, 94, 1.0)
        for (area, cache), (origin, actual) in zip(inputs, margin.frames, strict=True):
            expected = ink.prepare_band(area, key, cache, margin.stamp)[-1]
            assert origin == area.topLeft()
            assert actual.devicePixelRatio() == expected.devicePixelRatio()
            assert actual == expected, (width, height, quality, output_scale, limit, area)

    # Discard both queued and already-running jobs, as happens during shutdown.
    pool.setMaxThreadCount(16)
    margin.prepare(15)
    ticket = margin._batch[0]
    margin.clear_frame()
    pool.clear()
    assert ticket.is_set() and pool.waitForDone(6000)
    app.processEvents()
    assert not margin.frames and margin._batch is None and margin._ready is None


app = ink.QApplication([])
host = ink.QWidget()
host.isVisible = lambda: True
host._shutdown_done = False
host._active_gpu = None
host.render_device = "cpu"
host.ink_edges_active = True
host.options = {"ink_density": 94}
host.position_timer = QTimer(host)
host.position_timer.start(60000)
pool = host._render_pool = QThreadPool(host)
margin = ink.InkMargin(host, host)
try:
    check_pressure()
    check_frame(1117, 489, "high", None)
    check_frame(1117, 489, "ultra", 1)
    check_frame(741, 253, "ultra", 2)
    check_frame(411, 77, "ultra", 1)
    print("OK: identical masks across 1/4/8/12/16 threads, live limits and cancellation")
finally:
    host.position_timer.stop()
    margin.clear_frame()
    pool.clear()
    pool.waitForDone()
