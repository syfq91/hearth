# Hardware Transcoding Guide (VAAPI)

Hearth supports hardware-accelerated video decoding, scaling, tonemapping, and encoding via **VA-API** (Video Acceleration API) on Linux hosts. This document explains how to identify your GPU, configure Docker container permissions, verify functionality, and troubleshoot common issues.

---

## 1. Requirements & Supported Hardware

Hearth's container image includes:
- `libva2` and standard VA-API runtime libraries
- `intel-media-va-driver-non-free` (Intel iHD driver for Gen 8+ GPUs; x86 images only — the package is best-effort on amd64/i386 and absent on arm64)
- Modern `ffmpeg` compiled with `--enable-vaapi` (Debian 13 ships FFmpeg 7.1.5)

### Hardware Support Matrix

| Vendor | Generation / Model | VA-API Driver | Supported Codecs (Decode / Encode) |
| :--- | :--- | :--- | :--- |
| **Intel** | Gen 8–11 (Broadwell through Ice Lake) | `iHD` | H.264, HEVC 8/10-bit decode & H.264 encode |
| **Intel** | Gen 12+ (Tiger Lake, Alder Lake, Raptor Lake, Arc) | `iHD` | H.264, HEVC 10-bit, VP9, AV1 (Gen 12.5+) |

Actual decode/encode support is probed at startup (`vainfo` entries plus a
test encode per codec); the table is a guide, not a guarantee.

> [!NOTE]
> AMD hardware transcoding is not supported (ADR 064), and the image ships no
> `i965` driver, so Gen 7–7.5 Intel parts have no VA-API driver in the
> container. Setting `LIBVA_DRIVER_NAME=i965` alone changes nothing. Hosts
> without a supported Intel GPU fall back automatically to CPU software
> transcoding (`libx264`).

---

## 2. Host Setup & Device Permissions

VA-API uses the Linux Direct Rendering Manager (DRM) render nodes, typically located at `/dev/dri/renderD128`.

### Step 1: Verify Host Device Node

Check that the DRM render node exists on the host:
```bash
ls -l /dev/dri
```
Expected output:
```text
crw-rw----+ 1 root video  226,   0 Nov  1 10:00 card0
crw-rw----+ 1 root render 226, 128 Nov  1 10:00 renderD128
```

### Step 2: Determine Render Group ID (GID)

Docker containers must run with supplemental groups matching the host render device permissions.

Run the following commands on the host:
```bash
# Get host render group ID
getent group render | cut -d: -f3
# Or inspect the render node directly
stat -c '%g' /dev/dri/renderD128
```

- Common render GID on Debian / Ubuntu: `105` or `107`
- Common render GID on Arch / Fedora / Alpine: `989` or `108`

Export these in your `.env` file:
```bash
RENDER_GID=105
RENDER_DEVICE=/dev/dri/renderD128
```

---

## 3. Docker Compose Configuration

### Standard Intel Setup (Default)

Enabled out of the box in `docker/compose.yaml`:

```bash
docker compose -f docker/compose.yaml up -d
```

Older Intel processors (Haswell through Skylake) are not covered: the image
contains no `i965` driver package, so they use the software fallback.

### CPU-Only Fallback (No GPU)

If your host has no compatible GPU, comment out the `devices` and `group_add` sections in `docker/compose.yaml`:
```bash
docker compose -f docker/compose.yaml up -d
```
Transcoding runs purely in software (`libx264 veryfast`).

---

## 4. Verification with `vainfo`

Verify VA-API acceleration inside the running container:

```bash
docker compose exec hearth vainfo
```

### Expected Intel Output

(Illustrative — VA-API and driver versions vary with the image; Debian 13
ships iHD 25.2.x.)

```text
vainfo: VA-API version: 1.17 (libva 2.12.0)
vainfo: Driver version: Intel iHD driver for Intel(R) Gen Graphics - 25.2.3
vainfo: Supported profile and entrypoints
      VAProfileH264Main               :	VAEntrypointVLD
      VAProfileH264Main               :	VAEntrypointEncSlice
      VAProfileH264High               :	VAEntrypointVLD
      VAProfileH264High               :	VAEntrypointEncSlice
      VAProfileHEVCMain               :	VAEntrypointVLD
      VAProfileHEVCMain10             :	VAEntrypointVLD
```

Key indicators:
- `VAEntrypointVLD`: Hardware decoding supported for that codec profile.
- `VAEntrypointEncSlice`: Hardware encoding supported (e.g. H.264 encode).

### Verify via Hearth API

Query the server's transcode capability probe endpoint:
```bash
curl -H "Authorization: Bearer $ADMIN_TOKEN" http://localhost:8000/api/v1/admin/transcoding/capabilities
```
Returns (`ServerTranscodeCapabilities`):
```json
{
  "render_device": "/dev/dri/renderD128",
  "available": true,
  "force_software": false,
  "driver_version": "Intel iHD driver for Intel(R) Gen Graphics - 25.2.3",
  "codecs": {
    "h264": {"codec": "h264", "decode": true, "encode": true, "encode_low_power": false, "test_encode_ok": true, "test_encode_error": null},
    "hevc": {"codec": "hevc", "decode": true, "encode": false, "encode_low_power": false, "test_encode_ok": false, "test_encode_error": null}
  },
  "tonemap_vaapi": false,
  "software_encoders": ["libx264", "aac"],
  "error": null,
  "probe_incomplete": false
}
```

---

## 5. Troubleshooting Common Errors

### 1. `vaInitialize failed (-1)` or `unknown libva error`
- **Cause**: Container process cannot access `/dev/dri/renderD128` due to permission mismatch.
- **Solution**: Check host node ownership with `stat -c '%g' /dev/dri/renderD128` and ensure `group_add` in compose matches the host GID.

### 2. `vaGetDriverNameByIndex() failed`
- **Cause**: No matching VA-API driver found for your GPU PCI ID, or `LIBVA_DRIVER_NAME` is invalid.
- **Solution**: Confirm the CPU is Gen 8 or newer (the shipped iHD driver covers Gen 8+). Gen 7–7.5 parts have no driver in the image and fall back to software transcoding.

### 3. `Failed to create VAAPI device: -19 (No such device)`
- **Cause**: The device `/dev/dri/renderD128` is not passed into the container or does not exist on the host.
- **Solution**: Run `ls -l /dev/dri` on the host. If your GPU node is `/dev/dri/renderD129`, set `RENDER_DEVICE=/dev/dri/renderD129`.

### 4. HDR to SDR Tonemapping Artifacts or Crash
- **Cause**: VAAPI tonemap filter requires OpenCL or driver support (`tonemap_vaapi`).
- **Solution**: Hearth's decision engine automatically falls back to software transcoding if hardware filter initialization fails. Check active session logs at `GET /api/v1/admin/transcoding/sessions/{id}/logs`.

### 5. `TranscodeCapacityExceededError` (HTTP 503)
- **Cause**: Free disk space in `/transcode` dropped below 50 MB, or active session limits reached.
- **Solution**: Increase the tmpfs size in `docker/compose.yaml` (e.g., `/transcode:size=8g`) or clear orphaned files.
