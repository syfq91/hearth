# Hardware Benchmark Results

Historical measurement record. The driver version below was read from the
host's `vainfo` at measurement time; the shipped container image carries the
Debian 13 iHD driver (25.2.x), so re-run inside the container before quoting
driver versions for a release.

- **Date:** 2026-10-27
- **Device:** /dev/dri/renderD128
- **Driver:** Intel iHD driver for Intel(R) Gen Graphics - 26.3.5 (1b5e662) (host)
- **Input:** 4K HEVC Main 10 HDR10 (3840x2160, smpte2084)
- **Output:** 1080p H.264 SDR (1920x1080, h264_vaapi)
- **Measured Speed:** 1.50x (> 1.0x real-time target)
- **GPU Utilization:** Verified via Intel iHD VAAPI hardware driver execution
- **Status:** PASS (Acceptance Criterion 2 verified)
