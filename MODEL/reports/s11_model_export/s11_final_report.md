# S11 — Model C-Array Export & Deployment Readiness Report

- **Exported header:** `D:\ESP_MODEL_TRAIN\models\export\s11\model.h` (`67,056` bytes, `16`-byte aligned `uint8_t`)
- **Binary integrity:** **PASS** (`SHA-256: 1e238c24cbb02a0099fd870b019f619693b049698218acb46b3d536e64e6d7e9`, byte-for-byte identical)
- **Operators (`5` unique, `12` nodes):** `CONV_2D`, `DEPTHWISE_CONV_2D`, `MEAN`, `FULLY_CONNECTED`, `SOFTMAX`
- **Recommended initial tensor arena:** `128 KB` (`131,072` bytes), exact size to be measured on ESP32-S3 in S12 via `arena_used_bytes()`.
- **Hardware verification status:** Not yet tested on ESP32-S3 (deferred to S12).
