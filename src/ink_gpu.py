"""Optional OpenCL ink compositor. Only the system OpenCL loader is used.

The caller supplies immutable grain planes and owns the returned QImage.
There is one in-order queue per InkGPU and no dependency on a Qt GUI context.
"""

from __future__ import annotations

import ctypes as C
from collections import OrderedDict
from threading import Lock

from PySide6.QtGui import QImage
from shiboken6 import VoidPtr

# Keep the integer arithmetic identical to ink_raster.c, including the bias.
_SOURCE = b"""
__kernel void ink_mask(__global const uint *distance,
                       __global const uchar *a, __global const uchar *b,
                       __global const uchar *c, __global const uchar *d,
                       __constant const uint *table, __global uint *out, int4 w)
{
    size_t i = get_global_id(0);
    int pressure = w.x*a[i] + w.y*b[i] + w.z*c[i] + w.w*d[i];
    int value = ((int)(distance[i] & 255) * 4096 + pressure + 4096) >> 13;
    out[i] = table[value];
}
"""

_P, _U, _Z, _FLAGS = C.c_void_p, C.c_uint, C.c_size_t, C.c_uint64
_GPU, _READ, _WRITE, _COPY = 4, 4, 2, 32
_DEVICE_NAME = 0x102B
_MAX_CACHE = 96 << 20
_MAX_BANDS = 12


def _loader():
    # LOAD_LIBRARY_SEARCH_SYSTEM32 excludes the working and project directories.
    dll = C.WinDLL("OpenCL.dll", winmode=0x800)
    signatures = {
        "clGetPlatformIDs": (_U, _P, _P),
        "clGetDeviceIDs": (_P, _FLAGS, _U, _P, _P),
        "clGetDeviceInfo": (_P, _U, _Z, _P, _P),
        "clCreateContext": (_P, _U, _P, _P, _P, _P),
        "clCreateCommandQueue": (_P, _P, _FLAGS, _P),
        "clCreateProgramWithSource": (_P, _U, _P, _P, _P),
        "clBuildProgram": (_P, _U, _P, _P, _P, _P),
        "clCreateKernel": (_P, C.c_char_p, _P),
        "clCreateBuffer": (_P, _FLAGS, _Z, _P, _P),
        "clSetKernelArg": (_P, _U, _Z, _P),
        "clEnqueueNDRangeKernel": (_P, _P, _U, _P, _P, _P, _U, _P, _P),
        "clEnqueueWriteBuffer": (_P, _P, _U, _Z, _Z, _P, _U, _P, _P),
        "clEnqueueReadBuffer": (_P, _P, _U, _Z, _Z, _P, _U, _P, _P),
        "clReleaseMemObject": (_P,),
        "clReleaseKernel": (_P,),
        "clReleaseProgram": (_P,),
        "clReleaseCommandQueue": (_P,),
        "clReleaseContext": (_P,),
    }
    for name, args in signatures.items():
        fn = getattr(dll, name)
        fn.argtypes = args
        fn.restype = _P if name.startswith("clCreate") else C.c_int
    return dll


def _check(status, operation):
    if status:
        raise RuntimeError(f"{operation} ({status})")


def _create(fn, *args):
    status = C.c_int()
    handle = fn(*args, C.byref(status))
    _check(status.value, fn.__name__)
    if not handle:
        raise RuntimeError(fn.__name__)
    return handle


def _device(cl):
    count = _U()
    _check(cl.clGetPlatformIDs(0, None, C.byref(count)), "clGetPlatformIDs")
    if count.value:
        platforms = (_P * count.value)()
        _check(cl.clGetPlatformIDs(count.value, platforms, None), "clGetPlatformIDs")
        for platform in platforms:
            device = _P()
            if cl.clGetDeviceIDs(platform, _GPU, 1, C.byref(device), None) == 0 and device.value:
                return device
    raise RuntimeError("No OpenCL GPU")


class InkGPU:
    """Lazy, thread-safe GPU masks. A driver failure disables this instance."""

    def __init__(self):
        self.name = ""
        self.error = None
        self._lock = Lock()
        self._closed = False
        self._cl = self._context = self._queue = self._program = self._kernel = None
        self._output = self._table = self._table_key = None
        self._capacity = self._used = 0
        self._bands = OrderedDict()

    def _open(self):
        cl = self._cl = _loader()
        device = _device(cl)
        name = C.create_string_buffer(1024)
        _check(cl.clGetDeviceInfo(device, _DEVICE_NAME, len(name), name, None), "clGetDeviceInfo")
        self.name = name.value.decode("utf-8", "replace").strip()
        self._context = _create(cl.clCreateContext, None, 1, C.byref(device), None, None)
        self._queue = _create(cl.clCreateCommandQueue, self._context, device, 0)
        code = C.c_char_p(_SOURCE)
        self._program = _create(cl.clCreateProgramWithSource, self._context, 1, C.byref(code), None)
        _check(cl.clBuildProgram(self._program, 0, None, None, None, None), "clBuildProgram")
        self._kernel = _create(cl.clCreateKernel, self._program, b"ink_mask")

    def _initialize(self):
        if self._closed:
            return False
        if self._cl is None:
            try:
                self._open()
            except (
                AttributeError,
                OSError,
                RuntimeError,
                MemoryError,
                ValueError,
                C.ArgumentError,
            ) as exc:
                self.error = str(exc) or type(exc).__name__
                self._release()
                return False
        return True

    def warmup(self) -> bool:
        """Compile on a worker before first use, without allocating any images."""
        with self._lock:
            return self._initialize()

    def _buffer(self, size, ptr=None):
        flags = _READ | _COPY if ptr is not None else _WRITE
        return _create(self._cl.clCreateBuffer, self._context, flags, size, ptr)

    def _upload(self, buf, size, ptr):
        # Blocking transfers let the caller drop the host objects immediately.
        _check(
            self._cl.clEnqueueWriteBuffer(self._queue, buf, 1, 0, size, ptr, 0, None, None),
            "clEnqueueWriteBuffer",
        )

    def _evict(self):
        _, (_fields, buffers, _, cost) = self._bands.popitem(last=False)
        self._used -= cost
        for buf in buffers:
            self._cl.clReleaseMemObject(buf)

    def _inputs(self, distance, fields, count):
        # Holding references to the immutable planes also prevents id reuse.
        key = (distance.width(), distance.height(), *(id(f) for f in fields))
        stamp = distance.cacheKey()
        if key in self._bands:
            self._bands.move_to_end(key)
            planes, buffers, old, cost = self._bands[key]
            if stamp != old:
                # During snap transitions only the distance field changes.
                self._upload(buffers[0], count * 4, int(VoidPtr(distance.constBits())))
                self._bands[key] = (planes, buffers, stamp, cost)
        else:
            cost = (4 + len(fields)) * count
            while self._bands and (
                self._used + cost > _MAX_CACHE or len(self._bands) >= _MAX_BANDS
            ):
                self._evict()
            buffers = []
            self._bands[key] = (tuple(fields), buffers, stamp, cost)
            self._used += cost
            buffers.append(self._buffer(count * 4, int(VoidPtr(distance.constBits()))))
            for field in fields:
                buffers.append(self._buffer(count, C.addressof(C.c_ubyte.from_buffer(field))))
        if len(fields) == 2:
            return buffers + buffers[1:]
        return buffers

    def mask(
        self, distance: QImage, fields: list[bytearray], weights: list[int], table: list[int]
    ) -> QImage | None:
        """Return the unscaled premultiplied mask, or None for the CPU path."""
        with self._lock:
            if self._closed:
                return None
            try:
                count = distance.width() * distance.height()
                if (
                    not count
                    or distance.depth() != 32
                    or distance.bytesPerLine() != distance.width() * 4
                    or len(fields) not in (2, 4)
                    or any(len(f) != count for f in fields)
                    or (4 + len(fields)) * count > _MAX_CACHE
                    or len(table) != 256
                    or len(weights) != 4
                    or min(weights) < 0
                    or sum(weights) != 4096
                ):
                    return None
                if not self._initialize():
                    return None
                return self._render(distance, fields, weights, table, count)
            except (
                AttributeError,
                OSError,
                RuntimeError,
                MemoryError,
                ValueError,
                C.ArgumentError,
            ) as exc:
                self.error = str(exc) or type(exc).__name__
                self._release()
                return None

    def _render(self, distance, fields, weights, table, count):
        cl = self._cl
        inputs = self._inputs(distance, fields, count)
        lut = tuple(table)
        if lut != self._table_key:
            data = (C.c_uint32 * 256)(*lut)
            if self._table is None:
                self._table = self._buffer(C.sizeof(data), data)
            else:
                self._upload(self._table, C.sizeof(data), data)
            self._table_key = lut
        if self._capacity < count:
            if self._output:
                cl.clReleaseMemObject(self._output)
                self._output = None
            self._output = self._buffer(count * 4)
            self._capacity = count
        image = QImage(distance.size(), QImage.Format.Format_ARGB32_Premultiplied)
        if image.isNull():
            return None
        for i, buf in enumerate((*inputs, self._table, self._output)):
            _check(
                cl.clSetKernelArg(self._kernel, i, C.sizeof(_P), C.byref(_P(buf))), "clSetKernelArg"
            )
        flow = (C.c_int * 4)(*weights)
        _check(cl.clSetKernelArg(self._kernel, 7, C.sizeof(flow), flow), "clSetKernelArg")
        global_size = _Z(count)
        _check(
            cl.clEnqueueNDRangeKernel(
                self._queue, self._kernel, 1, None, C.byref(global_size), None, 0, None, None
            ),
            "clEnqueueNDRangeKernel",
        )
        _check(
            cl.clEnqueueReadBuffer(
                self._queue,
                self._output,
                1,
                0,
                count * 4,
                int(VoidPtr(image.bits())),
                0,
                None,
                None,
            ),
            "clEnqueueReadBuffer",
        )
        return image

    def _release(self):
        self._closed = True
        cl = self._cl
        if cl is None:
            return
        while self._bands:
            self._evict()
        for attr, release in (
            ("_table", cl.clReleaseMemObject),
            ("_output", cl.clReleaseMemObject),
            ("_kernel", cl.clReleaseKernel),
            ("_program", cl.clReleaseProgram),
            ("_queue", cl.clReleaseCommandQueue),
            ("_context", cl.clReleaseContext),
        ):
            handle = getattr(self, attr)
            if handle:
                release(handle)
                setattr(self, attr, None)
        self._cl = None

    def close(self):
        with self._lock:
            self._release()
