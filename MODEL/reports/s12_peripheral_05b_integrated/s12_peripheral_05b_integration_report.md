# S12-PERIPHERAL-05B — Controlled Peripheral Integration Report

**Date:** 2026-12-06 | **Board:** ESP32-S3-WROOM-1U N8R8 (`COM8`) | **Arduino Core:** `esp32:esp32 3.3.12`  
**Firmware:** `D:\ESP_MODEL_TRAIN\firmware\s12_peripheral_05b_integrated\s12_peripheral_05b_integrated.ino`  
**Build Footprint:** Program `530,812 B` (`40%` of `1,310,720 B`), Static RAM `211,472 B` (`64%` of `327,680 B`, `116,208 B` remaining for local/heap).

---

## 1. Staged Checkpoint Results

### 05B-1: I2S Controller Coexistence (`CP1`) — **PASS**
- `I2S_NUM_0` RX (`GPIO 4/5/6`, `16 kHz`, `32-bit` mono Left) and `I2S_NUM_1` TX (`GPIO 15/16/17`, `16 kHz`, `16-bit` stereo) initialized concurrently (`0,0,0`).
- `CP1_RX_PRE`: `16,000` samples, `rms=3149.48`, `peak=4152`, `rx_err=0`.
- `CP1_TX_TONE`: `440 Hz`, `amp=1200`, `dur_ms=278.48`, `tx_err=0`.
- `CP1_RX_POST`: `16,000` samples, `rms=1389.18`, `peak=2655`, `rx_err=0`.

### 05B-2: Continuous Microphone Acquisition (`CP2`) — **PASS**
- Core 0 `audioCaptureTask` (priority `3`, `4,096 B` stack) drained `I2S_NUM_0` DMA into the `24,000`-sample (`1.5 s`) internal ring buffer while Core 1 executed `400 ms` simulated CPU load per window.
- `3 / 3` exact `16,000`-sample windows captured with **`delta_ovf=0`, `delta_und=0`, `delta_drop=0`, `rx_err=0`**.

### 05B-3: Frontend & Model Integration (`CP3`) — **PASS**
- **`CP3_REF`:** `10 / 10` S12D reference INT8 vectors matched S12D argmax and probabilities (`310.15–310.60 ms` inference).
- **`CP3_LIVE`:** `5 / 5` live ring-captured `16,000`-sample windows processed through exact S7 MicroFrontend (`26.38–26.48 ms`) + TFLM (`310.53–310.60 ms`) with **`delta_ovf=0`, `delta_drop=0`**.
- *(Note: `ovf=25792` accumulated only during the `3.1 s` offline `CP3_REF` vector loop when Core 1 was intentionally not draining the ring buffer; `resetRingBuffer()` cleared it prior to live windows.)*

### 05B-4: OLED & Buttons Integration (`CP4`) — **PASS**
- `Adafruit_SSD1306` (`GPIO 8/9`, `100 kHz` I2C, `0x3C`) updated in **`26.28–26.29 ms`** with ASCII/romanised Hindi labels (`BAND`, `NAHI`, `SHURU`) on OLED and UTF-8 strings on Serial.
- `GPIO 10, 11, 12` (`INPUT_PULLUP`, `40 ms` debounce) polled in `audioCaptureTask` with `0` false triggers.
- `3 / 3` live windows completed with **`delta_ovf=0`, `delta_drop=0`**.

### 05B-5: Amplifier Feedback & Mute Gating (`CP5`) — **PASS**
- Played `880 Hz`, `200 ms`, `amp=1200` tone (`spk_ms=83.33 ms` DMA enqueue, `tx_err=0`) with `g_mute_until_us` active for playback + `150 ms`.
- Muted window (`4,608` samples): **`muted_rms=0.00`, `muted_peak=0`** (zero acoustic self-triggering).
- Post-mute window: `post_rms=320.00`, `pred=_silence_ (0.9453)`, `delta_ovf=0`, `delta_drop=0`.

---

## 2. Measured Runtime Memory & Stability (`s12_peripheral_05b_runtime_memory.csv`)

| Stage | Free Internal Heap (B) | Min Free Internal (B) | Free DMA (B) | Free PSRAM (B) | Reset Reason |
| --- | ---: | ---: | ---: | ---: | --- |
| `BOOT` | 155,468 | 150,192 | 147,708 | 8,386,096 | `USB_RESET` |
| `INIT_COMPLETE` | 112,840 | 112,740 | 105,080 | 8,352,548 | `USB_RESET` |
| `CP1_DONE` | 112,608 | 112,524 | 104,848 | 8,352,548 | `USB_RESET` |
| `CP2_DONE` | 107,880 | 107,880 | 100,120 | 8,352,548 | `USB_RESET` |
| `CP3_DONE` | 107,680 | 107,572 | 99,920 | 8,352,548 | `USB_RESET` |
| `CP4_DONE` | 107,680 | 107,500 | 99,920 | 8,352,548 | `USB_RESET` |
| `CP5_DONE` | 107,680 | 107,500 | 99,920 | 8,352,548 | `USB_RESET` |

- **Total Heap Margin:** `~107.7 KB` free internal heap (`99.9 KB` DMA-capable) and `8.35 MB` PSRAM remain free with **zero progressive leak** and **zero brownouts/resets**.

---

## 3. Deliverables
- Firmware: `D:\ESP_MODEL_TRAIN\firmware\s12_peripheral_05b_integrated\s12_peripheral_05b_integrated.ino`
- Integration report: `s12_peripheral_05b_integration_report.md`
- Runtime memory CSV: `s12_peripheral_05b_runtime_memory.csv`
- Concurrency serial log: `s12_peripheral_05b_i2s_concurrency_log.txt`
- Model validation: `s12_peripheral_05b_model_validation.md`
