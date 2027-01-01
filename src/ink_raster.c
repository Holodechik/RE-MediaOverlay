/* Optional CPU rasterizer for RE:MediaOverlay. Buffers belong to the calling
   Python worker. All functions are reentrant, with no external state. */
typedef unsigned char u8;
typedef unsigned int u32;

/* The shared paper tiles are powers of two. Sample a rotated tile directly
   into a one-byte field instead of allocating four RGB32 layers per band. */
__declspec(dllexport) void sample_paper(
    u8 *dst, const u32 *src, int tw, int th, int w, int h, int left, int top,
    int cosine, int sine)
{
    const int mx = tw - 1, my = th - 1;
    for (int row = top; row < top + h; ++row) {
        int x = left * cosine + row * sine + (cosine + sine - 65536) / 2;
        int y = row * cosine - left * sine + (cosine - sine - 65536) / 2;
        for (int col = 0; col < w; ++col, x += cosine, y -= sine) {
            int a = (x >> 16) & mx, b = (a + 1) & mx;
            int c = (y >> 16) & my, d = (c + 1) & my;
            int u = (x >> 8) & 255, v = (y >> 8) & 255;
            const u32 *p = src + c * tw, *q = src + d * tw;
            int t = (p[a] & 255) * (256 - u) + (p[b] & 255) * u;
            int s = (q[a] & 255) * (256 - u) + (q[b] & 255) * u;
            *dst++ = (u8)((t * (256 - v) + s * v + 32768) >> 16);
        }
    }
}

/* Blend the moving pressure fields and apply the alpha lookup in one pass.
   The output is premultiplied black for QPainter DestinationIn. */
__declspec(dllexport) void ink_mask(
    u32 *dst, const u32 *distance, const u8 *a, const u8 *b, const u8 *c,
    const u8 *d, const u32 *table, int n, int wa, int wb, int wc, int wd)
{
    for (int i = 0; i < n; ++i) {
        int pressure = wa * a[i] + wb * b[i] + wc * c[i] + wd * d[i];
        int value = ((int)(distance[i] & 255) * 4096 + pressure + 4096) >> 13;
        dst[i] = table[value];
    }
}

/* Tent filter over coverage only. The first and last taps clamp to the
   strip rather than sampling transparent black outside it. One worker owns
   the complete band so a parallel tile boundary cannot leave a line. */
static void smooth_pass(u32 *restrict px, u32 *restrict temp, int w, int h, int r)
{
    for (int y = 0; y < h; ++y) {
        const u32 *p = px + y * w;
        u32 *q = temp + y * w;
        for (int x = 0; x < r; ++x)
            q[x] = (p[0] >> 24) + 2 * (p[x] >> 24) + (p[x+r] >> 24);
        for (int x = r; x < w - r; ++x)
            q[x] = (p[x-r] >> 24) + 2 * (p[x] >> 24) + (p[x+r] >> 24);
        for (int x = w - r; x < w; ++x)
            q[x] = (p[x-r] >> 24) + 2 * (p[x] >> 24) + (p[w-1] >> 24);
    }
    for (int y = 0; y < h; ++y) {
        const u32 *a = temp + (y < r ? 0 : y - r) * w;
        const u32 *b = temp + y * w;
        const u32 *c = temp + (y + r >= h ? h - 1 : y + r) * w;
        u32 *q = px + y * w;
        for (int x = 0; x < w; ++x)
            q[x] = ((a[x] + 2 * b[x] + c[x] + 8) >> 4) << 24;
    }
}

__declspec(dllexport) void soften_ink(u32 *px, u32 *temp, int w, int h, int scale)
{
    if (!px || !temp || w < 4 || h < 4) return;
    smooth_pass(px, temp, w, h, 1);
    if (scale >= 2) smooth_pass(px, temp, w, h, 2);
    if (scale >= 3) smooth_pass(px, temp, w, h, 2);
}

/* No C runtime is linked. The module needs no per-process initialisation. */
int _DllMainCRTStartup(void *instance, u32 reason, void *reserved) {
    (void)instance; (void)reason; (void)reserved;
    return 1;
}
