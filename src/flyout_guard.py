"""Own a temporary empty region on Explorer's Win10 flyout for the lifetime of a pipe."""

from __future__ import annotations

import ctypes as c
import sys
from ctypes import wintypes as wt


def function(dll, name, result, *args):
    fn = getattr(dll, name)
    fn.argtypes = args
    fn.restype = result
    return fn


class ShellSurface:
    def __init__(self):
        api = c.WinDLL("user32", use_last_error=True)
        gdi = c.WinDLL("gdi32", use_last_error=True)
        self.shell = function(api, "GetShellWindow", wt.HWND)
        self.pid = function(api, "GetWindowThreadProcessId", wt.DWORD, wt.HWND, c.POINTER(wt.DWORD))
        self.find = function(
            api, "FindWindowExW", wt.HWND, wt.HWND, wt.HWND, wt.LPCWSTR, wt.LPCWSTR
        )
        self.create = function(gdi, "CreateRectRgn", wt.HANDLE, *([c.c_int] * 4))
        self.delete = function(gdi, "DeleteObject", wt.BOOL, wt.HANDLE)
        self.get_region = function(api, "GetWindowRgn", c.c_int, wt.HWND, wt.HANDLE)
        self.set_region = function(api, "SetWindowRgn", c.c_int, wt.HWND, wt.HANDLE, wt.BOOL)
        self.owned = None

    def process(self, hwnd):
        pid = wt.DWORD()
        if hwnd:
            self.pid(hwnd, c.byref(pid))
        return pid.value

    def locate(self):
        pid = self.process(self.shell())
        host = None
        while pid:
            host = self.find(None, host, "NativeHWNDHost", None)
            if not host or (
                self.process(host) == pid and self.find(host, None, "DirectUIHWND", None)
            ):
                return pid, host
        return None, None

    def region(self, host):
        test = self.create(0, 0, 0, 0)
        if not test:
            return -1
        try:
            return self.get_region(host, test)
        finally:
            self.delete(test)

    def update(self, mask):
        target = self.locate()
        if self.owned != target:
            self.owned = None
        host = target[1]
        if not host:
            return
        state = self.region(host)
        if mask:
            # Do not replace any existing region (including a third-party one).
            if state != 0:
                return
            empty = self.create(0, 0, 0, 0)
            if empty and self.set_region(host, empty, True):
                self.owned = target  # USER32 now owns the region handle.
            elif empty:
                self.delete(empty)
        elif self.owned:
            # Only undo the empty region that we installed.
            if state == 1:
                self.set_region(host, None, True)
            self.owned = None


def serve():
    """An EOF also arrives if the player exits abnormally. No permanent OS changes."""
    if sys.platform != "win32" or not 10240 <= sys.getwindowsversion().build < 22000:
        return 2
    kernel = c.WinDLL("kernel32", use_last_error=True)
    stream = function(kernel, "GetStdHandle", wt.HANDLE, wt.DWORD)(-10)
    if not stream or function(kernel, "GetFileType", wt.DWORD, wt.HANDLE)(stream) != 3:
        return 2
    read = function(
        kernel,
        "ReadFile",
        wt.BOOL,
        wt.HANDLE,
        c.c_void_p,
        wt.DWORD,
        c.POINTER(wt.DWORD),
        c.c_void_p,
    )
    surface = ShellSurface()
    buf = c.create_string_buffer(1)
    count = wt.DWORD()
    try:
        while read(stream, buf, 1, c.byref(count), None) and count.value:
            if buf.raw not in (b"0", b"1"):
                break
            surface.update(buf.raw == b"1")
    finally:
        surface.update(False)
    return 0
