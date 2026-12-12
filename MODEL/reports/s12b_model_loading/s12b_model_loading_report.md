# S12B — Bare-Board Model Loading & Memory Measurement Report

**Date:** 2026-12-06  
**Firmware:** `D:\ESP_MODEL_TRAIN\firmware\s12b_model_load_test\s12b_model_load_test.ino`  
**Result:** **PASS — Model parsed, all 5 ops registered, tensors allocated, and I/O contract matched on physical ESP32-S3 (`COM8`)**

---

## 1. Build Footprint

- **Program storage:** `468,176` bytes (`35%` of `1,310,720` bytes)
- **Global / static RAM:** `154,424` bytes (`47%` of `327,680` bytes), leaving `173,256` bytes for local/heap.

---

## 2. On-Device Memory & Tensor Arena Measurements

- **Chip & Memory:** `ESP32-S3 rev 2`, `240 MHz`, Flash `8,388,608 B` (`8 MB`), PSRAM `8,388,608 B` (`8 MB`, Free PSRAM: `8,386,096 B`)
- **Arena Placement:** `0x3FC99810` (`in_internal_ram=true`, 16-byte aligned static `128 KB` buffer)
- **AllocateTensors():** **`kTfLiteOk (0)`**
- **Measured `arena_used_bytes()`:** **`123,404` bytes (`120.51 KB`)** out of `131,072` bytes (`128 KB`) — `7,668` bytes headroom remaining.
- **Free Internal Heap:** `213,836 B` (before interpreter) → `213,356 B` (after `AllocateTensors()`).

---

## 3. Model & Interface Contract Verification

| Check | Expected (S11) | Observed on ESP32-S3 (`COM8`) | Status |
| --- | --- | --- | --- |
| Schema version | `3` (`TFLITE_SCHEMA_VERSION`) | `3` | **PASS** |
| Model byte length | `67,056` bytes | `67,056` bytes | **PASS** |
| Op registration | `MicroMutableOpResolver<5>` | `5/5 OK` | **PASS** |
| Input tensor | `(1, 49, 40, 1)`, `INT8`, `scale=0.10248162`, `zp=-128` | `dims=(1,49,40,1) type=INT8 bytes=1960 scale=0.10248162 zero_point=-128` | **PASS** |
| Output tensor | `(1, 8)`, `INT8`, `scale=0.00390625`, `zp=-128` | `dims=(1,8) type=INT8 bytes=8 scale=0.00390625 zero_point=-128` | **PASS** |

*(Note: `[5]..[7]` UTF-8 Devanagari labels printed as `?` in PowerShell's default ASCII `SerialPort.ReadLine()` reader; firmware string array holds the exact UTF-8 literals.)*
