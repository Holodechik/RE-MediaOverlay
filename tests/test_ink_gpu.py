"""Offline OpenCL parity, cache, failure and worker-lifetime checks."""

import ctypes
import random
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from PySide6.QtGui import QImage
from shiboken6 import VoidPtr

import ink_gpu
import ink_margin as ink


def inputs(width=177, height=83, planes=4):
    rng = random.Random((width * height) ^ planes)
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.bits()[:] = rng.randbytes(image.sizeInBytes())
    fields = [bytearray(rng.randbytes(width * height)) for _ in range(planes)]
    weights = (2000, 2096, 0, 0) if planes == 2 else (1, 2047, 987, 1061)
    return image, fields, weights, ink.coverage(86)


def reference(image, fields, weights, table):
    """Use the DLL when installed. Keep the tests runnable on source-only builds."""
    expected = QImage(image.size(), QImage.Format.Format_ARGB32_Premultiplied)
    if len(fields) == 2:
        fields = fields * 2
    if ink._native:
        pointers = [ctypes.addressof(ctypes.c_ubyte.from_buffer(f)) for f in fields]
        ink._native.ink_mask(
            int(VoidPtr(expected.bits())),
            int(VoidPtr(image.constBits())),
            *pointers,
            (ctypes.c_uint32 * 256)(*table),
            image.width() * image.height(),
            *weights,
        )
    else:
        dst = expected.bits().cast("I")
        dist = image.constBits()[::4]
        for i, d in enumerate(dist):
            pressure = sum(w * field[i] for field, w in zip(fields, weights))
            dst[i] = table[(d * 4096 + pressure + 4096) >> 13]
    return expected


class Fallback(unittest.TestCase):
    def test_lazy_without_driver(self):
        with patch.object(ink_gpu, "_loader", side_effect=OSError("OpenCL unavailable")) as load:
            gpu = ink_gpu.InkGPU()
            self.assertFalse(load.called)
            self.assertIsNone(gpu.mask(*inputs()))
            self.assertIn("OpenCL unavailable", gpu.error)
            self.assertFalse(gpu.warmup())
            self.assertIsNone(gpu.mask(*inputs()))
            self.assertEqual(load.call_count, 1)
            gpu.close()
            gpu.close()

    def test_invalid_inputs_never_reach_device(self):
        gpu = ink_gpu.InkGPU()
        image, fields, weights, table = inputs()
        invalid = [
            (QImage(), fields, weights, table),
            (image, fields[:3], weights, table),
            (image, [fields[0], fields[1][:-1]], weights, table),
            (image, fields, (-1, 4097, 0, 0), table),
            (image, fields, (4096, 1, 0, 0), table),
            (image, fields, weights, table[:-1]),
        ]
        with patch.object(ink_gpu, "_loader") as load:
            for args in invalid:
                self.assertIsNone(gpu.mask(*args))
            load.assert_not_called()
        gpu.close()
        self.assertIsNone(gpu.mask(image, fields, weights, table))


class RealGPU(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gpu = ink_gpu.InkGPU()
        cls.addClassCleanup(cls.gpu.close)
        if not cls.gpu.warmup():
            raise unittest.SkipTest(cls.gpu.error or "No OpenCL device")
        print("OpenCL GPU:", cls.gpu.name, flush=True)

    def test_exact_native_output_and_buffer_reuse(self):
        # Include odd widths, a one-pixel image and bands larger than the first.
        for size in ((1, 1), (197, 131), (1864, 280), (2796, 420)):
            for planes in (2, 4):
                image, fields, weights, table = inputs(*size, planes)
                result = self.gpu.mask(image, fields, weights, table)
                self.assertIsNotNone(result, self.gpu.error)
                self.assertEqual(result.format(), QImage.Format.Format_ARGB32_Premultiplied)
                self.assertEqual(result.devicePixelRatio(), 1)
                expected = reference(image, fields, weights, table)
                self.assertEqual(result, expected)
                # Same planes, new pressure and density, no grain uploads.
                with patch.object(self.gpu, "_buffer", wraps=self.gpu._buffer) as alloc:
                    with patch.object(self.gpu, "_upload", wraps=self.gpu._upload) as upload:
                        actual = self.gpu.mask(image, fields[:], weights, list(table))
                        self.assertEqual(actual, expected)
                        upload.assert_not_called()
                        image.fill(0xFF888888)
                        lut = (ctypes.c_uint32 * 256)(*ink.coverage(35))
                        actual = self.gpu.mask(image, fields, weights, lut)
                        self.assertEqual(actual, reference(image, fields, weights, lut))
                        self.assertEqual(upload.call_count, 2)
                    alloc.assert_not_called()
                # A later dispatch must never overwrite a returned image.
                self.assertEqual(result, expected)

    def test_render_workers_and_eviction(self):
        jobs = [inputs(113 + i, 77, 2 if i % 2 else 4) for i in range(20)]
        with patch.object(ink_gpu, "_MAX_CACHE", 400_000):
            with ThreadPoolExecutor(max_workers=6) as pool:
                results = list(pool.map(lambda job: self.gpu.mask(*job), jobs + jobs[:4]))
            for image, args in zip(results, jobs + jobs[:4], strict=True):
                self.assertEqual(image, reference(*args))
            self.assertLessEqual(self.gpu._used, ink_gpu._MAX_CACHE)
            self.assertLessEqual(len(self.gpu._bands), ink_gpu._MAX_BANDS)

    def test_driver_error_releases_allocations(self):
        gpu = ink_gpu.InkGPU()
        self.addCleanup(gpu.close)
        args = inputs()
        self.assertIsNotNone(gpu.mask(*args), gpu.error)
        with patch.object(gpu._cl, "clEnqueueNDRangeKernel", return_value=-5):
            self.assertIsNone(gpu.mask(*args))
        self.assertIn("clEnqueueNDRangeKernel", gpu.error)
        self.assertIsNone(gpu._cl)
        self.assertFalse(gpu._bands)
        self.assertIsNone(gpu.mask(*args))


if __name__ == "__main__":
    unittest.main(verbosity=2)
