"""Windows 10/11 system volume and Windows 10-only shell flyout detection."""

from __future__ import annotations

import ctypes
import logging
import subprocess
import sys
import time
from ctypes import wintypes as wt
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from flyout_guard import ShellSurface

logger = logging.getLogger(__name__)


def supported():
    return sys.platform == "win32" and sys.getwindowsversion().build >= 10240


def is_windows_11():
    # Both releases report NT 10.0. Use the OS build, not the major version.
    return sys.platform == "win32" and sys.getwindowsversion().build >= 22000


def supports_replacement():
    return supported() and not is_windows_11()


class MasterVolume:
    """Only call from the existing COM audio worker. Never pass an interface to Qt."""

    def __init__(self, audio, emit):
        self.audio = audio
        self.emit = emit
        self.device = self.endpoint = None
        self.enabled = False
        self.refresh_at = 0.0
        self.next_read = 0.0
        self.last = None

    def close(self):
        self.enabled = False
        self.device = self.endpoint = self.last = None

    def command(self, name, value=None):
        if name == "master_watch":
            self.close()
            if not value:
                return
            self.enabled = True
            self.refresh_at = 0.0
        if not self.enabled:
            return
        now = time.monotonic()
        try:
            if now >= self.refresh_at or name in ("master_mute", "master_set"):
                device = self.audio.GetSpeakers()
                if not device:
                    raise RuntimeError("No audio endpoint")
                if self.device is None or self.device.id != device.id:
                    self.device = device
                    self.endpoint = device.EndpointVolume
                self.refresh_at = now + 2.0
            ep = self.endpoint
            if ep is None:
                return
            if name == "master_set":
                ep.SetMasterVolumeLevelScalar(max(0.0, min(1.0, value / 100.0)), None)
                if value > 0 and ep.GetMute():
                    ep.SetMute(0, None)
            elif name == "master_mute":
                ep.SetMute(int(not ep.GetMute()), None)
            state = (round(ep.GetMasterVolumeLevelScalar() * 100), bool(ep.GetMute()))
        except Exception:
            logger.debug("Default audio endpoint unavailable", exc_info=True)
            self.device = self.endpoint = None
            self.refresh_at = now + 1.0
            state = (-1, False)
        self.next_read = now + (0.12 if self.endpoint is not None else 1.0)
        if state != self.last or name == "master_read":
            changed = (
                self.last is not None and self.last[0] >= 0 and state[0] >= 0 and state != self.last
            )
            self.last = state
            self.emit(state[0], state[1], changed)


class WindowsOSD(QObject):
    """Observe only Explorer's Windows 10 media surface, without taking any keys."""

    appeared = Signal()
    media_card = Signal()
    EVENT_OBJECT_SHOW = 0x8002
    EVENT_OBJECT_HIDE = 0x8003
    SW_HIDE = 0

    def __init__(self, parent):
        super().__init__(parent)
        self.host = self.hook = self.pid = None
        self.guard = None
        self.pending = QTimer(self)
        self.pending.setSingleShot(True)
        self.pending.timeout.connect(self._release_unrelated)
        self.probe = QTimer(self)
        self.probe.setInterval(2400)
        self.probe.timeout.connect(self.discover)
        # Windows 11 uses endpoint and media session events only. Never look
        # up or modify a shell window there, even when the flyout is enabled.
        self.can_replace = supports_replacement()
        if not self.can_replace:
            return
        self.surface = ShellSurface()
        self.api = ctypes.WinDLL("user32", use_last_error=True)
        self._proc_type = ctypes.WINFUNCTYPE(
            None, wt.HANDLE, wt.DWORD, wt.HWND, wt.LONG, wt.LONG, wt.DWORD, wt.DWORD
        )
        self._callback = self._proc_type(self._event)
        # Pointer-sized signatures for both Python and the frozen x64 build.
        for name, result, args in (
            ("IsWindowVisible", wt.BOOL, [wt.HWND]),
            ("GetWindowRect", wt.BOOL, [wt.HWND, ctypes.POINTER(wt.RECT)]),
            ("ShowWindowAsync", wt.BOOL, [wt.HWND, ctypes.c_int]),
            (
                "SetWinEventHook",
                wt.HANDLE,
                [wt.DWORD, wt.DWORD, wt.HMODULE, self._proc_type, wt.DWORD, wt.DWORD, wt.DWORD],
            ),
            ("UnhookWinEvent", wt.BOOL, [wt.HANDLE]),
            ("GetAsyncKeyState", ctypes.c_short, [ctypes.c_int]),
        ):
            fn = getattr(self.api, name)
            fn.restype = result
            fn.argtypes = args

    def locate(self):
        return self.surface.locate() if self.can_replace else (None, None)

    def _shield(self, enabled):
        if not self.can_replace:
            return
        # The pipe is the lifetime of the mask. Only this process holds
        # the write end, so the helper can restore Explorer even on a crash.
        try:
            if self.guard is None or self.guard.poll() is not None:
                if not enabled:
                    return
                args = [sys.executable]
                if not getattr(sys, "frozen", False):
                    args.append(str(Path(__file__).with_name("main.py")))
                self.guard = subprocess.Popen(
                    [*args, "--flyout-guard"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    bufsize=0,
                )
            self.guard.stdin.write(b"1" if enabled else b"0")
        except OSError:
            logger.warning("Cannot prepare the Windows flyout mask", exc_info=True)

    def _release_unrelated(self):
        # The brightness indicator shares this host. Let non-audio events
        # through after checking for a delayed USB volume notification.
        if self.host and self.api.IsWindowVisible(self.host):
            rect = wt.RECT()
            if self.api.GetWindowRect(self.host, ctypes.byref(rect)) and (
                rect.right - rect.left > 2 * (rect.bottom - rect.top)
            ):
                # A wide transport card remains a media event even when
                # the volume was already 0/100 and there is no delta.
                self.dismiss()
                self.media_card.emit()
            else:
                self._shield(False)

    def start(self):
        if self.can_replace:
            self.probe.start()
            self.discover()

    def discover(self):
        if not self.can_replace:
            return
        pid, host = self.locate()
        if self.hook and self.pid == pid and self.host == host:
            if (
                host
                and not self.api.IsWindowVisible(host)
                and (
                    self.guard is None
                    or self.guard.poll() is not None
                    or self.surface.region(host) == 0
                )
            ):
                self._shield(True)
            return
        self._detach()
        self.pid, self.host = pid, host
        if not pid:
            return
        # Out-of-context delivery to this thread. No DLL loaded in Explorer.
        self.hook = self.api.SetWinEventHook(
            self.EVENT_OBJECT_SHOW, self.EVENT_OBJECT_HIDE, None, self._callback, pid, 0, 0
        )
        if not self.hook:
            logger.warning("Windows flyout event subscription unavailable")
        else:
            if host:
                self._shield(True)
            logger.info("Windows flyout listener active, shell surface present=%s", bool(host))

    def _event(self, hook, event, hwnd, object_id, child, thread, timestamp):
        if not self.hook or hook != self.hook or object_id or child or not hwnd:
            return
        if not self.host:
            self.pid, self.host = self.locate()
            if self.host:
                self._shield(True)
        if hwnd == self.host:
            if event == self.EVENT_OBJECT_HIDE:
                self.pending.stop()
                self._shield(True)
                return
            self.pending.start(360)
            self.appeared.emit()

    def media_key(self):
        # Only check the seven Windows volume/transport keys when a shell
        # flyout opens. Brightness and other shell flyouts stay untouched.
        return self.can_replace and any(
            self.api.GetAsyncKeyState(vk) & 0x8001 for vk in range(0xAD, 0xB4)
        )

    def dismiss(self):
        if not self.can_replace or not self.probe.isActive() or not self.host or not self.api.IsWindowVisible(self.host):
            return False
        if self.locate() != (self.pid, self.host):
            return False
        self.pending.stop()
        self._shield(True)
        return bool(self.api.ShowWindowAsync(self.host, self.SW_HIDE))

    def _detach(self):
        self.pending.stop()
        if self.guard is not None:
            self.guard.stdin.close()
            try:
                self.guard.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                logger.warning("Waiting for Explorer to release its flyout")
            self.guard = None
        if self.hook:
            self.api.UnhookWinEvent(self.hook)
        self.hook = self.host = self.pid = None

    def stop(self):
        self.probe.stop()
        self._detach()
