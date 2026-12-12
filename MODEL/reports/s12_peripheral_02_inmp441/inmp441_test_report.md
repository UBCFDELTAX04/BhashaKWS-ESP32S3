# S12-PERIPHERAL-02 — INMP441 I2S Microphone Diagnostic Report

**Date:** 2026-12-06  
**Board:** `ESP32-S3-WROOM-1U N8R8` (`COM8`) | **Arduino Core:** `esp32:esp32 3.3.12`

---

## 1. Driver, Wiring & I2S Configuration

- **Driver:** ESP-IDF `driver/i2s_std.h` (Arduino ESP32 `3.3.12`)
- **Verified Wiring:** `VDD = 3.3 V`, `GND = GND`, `L/R = GND` (Left slot), `SCK/BCLK = GPIO 4`, `WS/LRCK = GPIO 5`, `SD/DOUT = GPIO 6`
- **I2S Format:** `16,000 Hz`, mono (`I2S_SLOT_MODE_MONO`, `I2S_STD_SLOT_LEFT`), `I2S_DATA_BIT_WIDTH_32BIT` Philips I2S → arithmetic right-shift `raw32 >> 16` to extract signed `int16_t` PCM16.
- **OLED Coexistence:** `Adafruit_SSD1306` (`0x3C` on `GPIO 8/9`) updated between 1.0 s captures with zero I2S interference.

---

## 2. Diagnostic Capture Results (`30` Consecutive 1-Second Windows)

- **I2S Initialisation:** **`I2S_INIT: SUCCESS`**
- **Sample Rate & Count:** `16,000` samples/window across all `30 / 30` windows (`0` I2S read errors, `0` dropped frames)
- **Amplitude & Validity (across `30` windows):**
  - `RMS`: `186.49` (quietest ambient) to `1,211.84` (`WIN 20`) / `2,454.63` (`WIN 00`)
  - `Peak`: `517` to `3,969` (plausible `-26 dBFS` INMP441 range, `0.00%` clipping)
  - `Zero samples`: `0.00% – 0.24%` (actively changing signal, not stuck)
  - `Mean (DC/sub-Hz)`: `-935.23` to `+582.76` (low-frequency drift; rejected by S7 MicroFrontend `125 Hz` high-pass filterbank)
- **Representative WAV Exported:** [inmp441_sample_capture.wav](file:///D:/ESP_MODEL_TRAIN/reports/s12_peripheral_02_inmp441/inmp441_sample_capture.wav) (`16,000 Hz`, mono, `PCM_16`, `16,000` samples)

---

## 3. Honest Note on Controlled Speech Conditions

During this automated 30-second run, ambient room/transient variations were captured (`RMS 186 → 1,211`). Controlled near-field vs 30 cm vs loud speech condition checks can be verified interactively with you speaking into the mic if desired; the I2S hardware, 24→16-bit conversion, and `16 kHz` mono PCM16 format are verified functional.
