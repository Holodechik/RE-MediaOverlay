"""Bounded, opt-in report data. Never store media metadata or free-form messages."""

from collections import deque
import mmap
import os
from pathlib import Path
import re
from struct import Struct
from threading import RLock
import time

from PySide6.QtCore import QCoreApplication, QTimer


_EVENTS = {
    "start": "Player started",
    "track": "Track changed",
    "source": "Media source changed",
    "playback_start": "Playback started",
    "playback_pause": "Playback paused",
    "seek": "Playback position changed",
    "media_lost": "Media session unavailable",
    "cover": "Artwork loaded",
    "backdrop_start": "Background rendering started",
    "backdrop_ready": "Background ready",
    "mini": "Switching to mini player",
    "restore": "Restoring full player",
    "resize": "Player resized",
    "settings": "Settings opened",
    "flyout": "Windows flyout opened",
    "volume": "Volume changed",
    "lyrics_ready": "Lyrics ready",
    "lyrics_missing": "No synchronized lyrics found",
    "shutdown": "Shutdown requested",
}
_ERRORS = {
    "backdrop_error": "Background rendering failed",
    "gpu_fallback": "GPU unavailable, switched to CPU",
    "lyrics_error": "Lyrics lookup failed",
    "media_error": "Media session error",
    "audio_error": "Audio endpoint error",
    "python_error": "Unhandled Python exception",
    "qt_error": "Qt diagnostic",
}
_CODES = _EVENTS | _ERRORS

# The OS retains dirty pages after a process crash. The whole ring fits in
# one page, with no file opens or synchronous flushes in event handlers.
_HEADER = Struct("<4s20sIQI")  # format, version, local PID, last tick, next slot
_SLOT = Struct("<Q20s")  # monotonic milliseconds, known event code
_COUNT = 128
_SIZE = _HEADER.size + _SLOT.size * _COUNT
_WINDOW = 30_000
_VERSION = re.compile(rb"[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}")
_FRAME = re.compile(
    rb'  File "(?:[^"\r\n]*[\\/])?'
    rb'(main|brush_art|brush_motion|ink_gpu|ink_margin|ink_reveal|system_flyout|win_osd|lyrics'
    rb'|settings_help|bug_report|report_journal|report_details)'
    rb'\.py", line ([0-9]{1,5})\b'
)


def _crash_details(path, pid):
    """Extract only known codes and source locations from this process's fatal log."""
    try:
        with path.open("rb") as stream:
            stream.seek(max(0, stream.seek(0, os.SEEK_END) - 65536))
            lines = stream.read(65536).splitlines()
    except OSError:
        return []
    details = []
    selected = False
    for line in lines:
        marker = re.fullmatch(rb"[\d: -]{19} PID (\d{1,10}) started", line)
        if marker:
            selected = int(marker[1]) == pid
            if selected:
                details.clear()
        elif selected and len(details) < 6:
            if line.startswith(b"Windows fatal exception: access violation"):
                details.append("Windows access violation")
            elif line.startswith((b"Windows fatal exception:", b"Fatal Python error:")):
                details.append("Fatal process error")
            elif frame := _FRAME.match(line):
                details.append(f"{frame[1].decode('ascii')}.py:{int(frame[2])}")
    return details


def _now():
    return time.monotonic_ns() // 1_000_000


def _report(data, previous_folder=None):
    # Validate recovered data just as strictly as input from the running app.
    if len(data) != _SIZE:
        return None
    magic, version, pid, end, cursor = _HEADER.unpack_from(data)
    version = version.rstrip(b"\0")
    if magic != b"REJ1" or not _VERSION.fullmatch(version) or cursor >= _COUNT:
        return None
    events, errors = [], []
    for i in range(_COUNT):
        offset = _HEADER.size + (cursor + i) % _COUNT * _SLOT.size
        stamp, raw = _SLOT.unpack_from(data, offset)
        code = raw.rstrip(b"\0").decode("ascii", "replace")
        age = end - stamp
        if code not in _CODES or not 0 <= age <= _WINDOW:
            continue
        line = f"-{age / 1000:.3f}s  {_CODES[code]}"
        events.append(line)
        if code in _ERRORS:
            errors.append(line)
    if previous_folder is not None:
        errors.extend(_crash_details(previous_folder / "crash.log", pid))
    return {"version": version.decode("ascii"), "events": events, "errors": errors}


class ReportJournal:
    """The instance-lock owner calls begin and finish on the Qt main thread."""

    def __init__(self, folder: Path, version: str):
        self.path = Path(folder) / "report-session.bin"
        self._version = version.encode("ascii", "replace")
        if not _VERSION.fullmatch(self._version):
            self._version = b"0.0.0"
        self._lock = RLock()
        self._data = None
        self._timer = None
        self._slots = deque(maxlen=_COUNT)
        self._cursor = 0

    def begin(self):
        with self._lock:
            if self._data is not None:
                return None
            prior = None
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                # Claim an old marker only if we can replace it. A read-only
                # folder should never cause repeated reports on every launch.
                with self.path.open("a+b") as stream:
                    stream.seek(0)
                    old = stream.read(_SIZE + 1)
                    stream.truncate(0)
                    stream.truncate(_SIZE)
                    self._data = mmap.mmap(stream.fileno(), _SIZE, access=mmap.ACCESS_WRITE)
                prior = _report(old, self.path.parent)
            except (OSError, ValueError):
                self._data = bytearray(_SIZE)
            self._cursor = 0
            self._slots.clear()
            self.record("start")
            if QCoreApplication.instance() is not None:
                self._timer = QTimer()
                self._timer.timeout.connect(self._tick)
                self._timer.start(1000)
            return prior

    def _tick(self, kind=None):
        with self._lock:
            if self._data is None or (not self._slots and kind is None):
                return
            now = _now()
            while self._slots and now - self._slots[0][0] > _WINDOW:
                _, slot, _ = self._slots.popleft()
                _SLOT.pack_into(self._data, _HEADER.size + slot * _SLOT.size, 0, b"")
            if kind is not None:
                # A single slider drag can emit hundreds of volume changes.
                # Keep its most recent instant without evicting the whole history.
                if self._slots and kind in ("volume", "seek", "resize", "flyout"):
                    last, slot, previous = self._slots[-1]
                    if previous == kind and now - last < 250:
                        self._slots.pop()
                        self._cursor = slot
                offset = _HEADER.size + self._cursor * _SLOT.size
                _SLOT.pack_into(self._data, offset, now, kind.encode("ascii"))
                self._slots.append((now, self._cursor, kind))
                self._cursor = (self._cursor + 1) % _COUNT
            _HEADER.pack_into(self._data, 0, b"REJ1", self._version, os.getpid(), now, self._cursor)

    def record(self, kind: str):
        if isinstance(kind, str) and kind in _CODES:
            self._tick(kind)

    def snapshot(self):
        with self._lock:
            if self._data is None:
                return {"version": self._version.decode("ascii"), "events": [], "errors": []}
            self._tick()
            return _report(bytes(self._data))

    def flush(self):
        """Optional explicit checkpoint, e.g. for isolated crash-recovery tests."""
        with self._lock:
            self._tick()
            if isinstance(self._data, mmap.mmap):
                try:
                    self._data.flush()
                except OSError:
                    pass

    def finish(self):
        with self._lock:
            if self._timer is not None:
                self._timer.stop()
                self._timer = None
            data, self._data = self._data, None
            self._slots.clear()
            if isinstance(data, mmap.mmap):
                # Invalidate before unlink, even if another program prevents deletion.
                data[:] = bytes(_SIZE)
                data.close()
                try:
                    self.path.unlink(missing_ok=True)
                except OSError:
                    pass
