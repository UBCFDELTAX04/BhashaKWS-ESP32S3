# S12-PERIPHERAL-02 — INMP441 Memory & Performance Report

**Date:** 2026-12-06  
**Firmware:** `D:\ESP_MODEL_TRAIN\firmware\inmp441_diagnostic\inmp441_diagnostic.ino`

---

## 1. Build Footprint

- **Program storage:** `354,384` bytes (`27%` of `1,310,720` B)
- **Static RAM:** `58,408` bytes (`17%` of `327,680` B)

---

## 2. Runtime Stability (`30` Consecutive 1-Second Captures)

- **I2S Read Errors:** **`0 / 30`**
- **Unexpected Resets / OLED Interference:** **None**
- **Capture Timing (`dt_ms`):** `950.7 – 983.1 ms` per 16,000-sample window
- **Free Internal Heap:** `288,144 B` (`WIN 00`) → `287,680 B` (steady from `WIN 10` through `WIN 29`, zero progressive leak)
