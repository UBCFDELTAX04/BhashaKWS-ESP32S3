# S12-PERIPHERAL-03 — MAX98357A I2S Amplifier Standalone Diagnostic Report

**Date:** 2026-12-06 | **Board:** ESP32-S3 N8R8 (`COM8`) | **Arduino Core:** `esp32:esp32 3.3.12`  
**Wiring:** `VIN=5V`, `GND=Common GND`, `BCLK=GPIO 15`, `LRC=GPIO 16`, `DIN=GPIO 17`, `SD=3.3V`, `GAIN=GND`, `OUT+/OUT-=8-ohm speaker`

## 1. I2S Configuration & Driver Status
- **Driver:** ESP-IDF / Arduino `driver/i2s_std.h` (`I2S_NUM_1`, `I2S_ROLE_MASTER`)
- **Format:** `16,000 Hz`, `16-bit` signed PCM (`I2S_DATA_BIT_WIDTH_16BIT`), Philips standard mode, `I2S_SLOT_MODE_STEREO` (`I2S_STD_SLOT_BOTH`), identical mono sample written to both Left and Right channels.
- **I2S Initialisation:** Succeeded (`i2s_ok == true`, sequence executed without error).

## 2. Diagnostic Sequence Executed (Low Volume)
All tones used a 20 ms linear fade-in / fade-out envelope:
1. `440 Hz` sine wave, `1000 ms`, amplitude `1500` (~4.6% FS) + `500 ms` silence
2. `880 Hz` sine wave, `1000 ms`, amplitude `1500` (~4.6% FS) + `500 ms` silence
3. `1000 Hz` sine wave, `1000 ms`, amplitude `1500` (~4.6% FS) + `500 ms` silence
4. `440 Hz` amplitude sweep:
   - `800` (~2.4% FS, `800 ms`) + `400 ms` silence
   - `1600` (~4.9% FS, `800 ms`) + `400 ms` silence
   - `2800` (~8.5% FS, `800 ms`) + `500 ms` silence

## 3. Telemetry & Stability Results
- **DMA Write Errors:** `0` (`SEQ_DONE dma_errors=0`)
- **Free Heap (Boot):** `343,848` bytes
- **Free Heap (Before Playback):** `333,788` bytes (`min_free_heap = 328,548` bytes)
- **Free Heap (After Playback):** `333,788` bytes (`min_free_heap = 328,548` bytes, `0` bytes leaked)
- **Reset / Brownout Status:** `reset_reason=USB_RESET` before and after playback; **no brownout or unexpected reset observed**.

## 4. Physical Listening & Thermal Verification (Pending User Confirmation)
- **Audible output / tone clarity / distortion / buzzing:** *Pending user confirmation.*
- **Amplifier temperature:** *Pending user observation.*

## 5. Deliverables
- Sketch: `D:\ESP_MODEL_TRAIN\firmware\max98357a_diagnostic\max98357a_diagnostic.ino`
- Serial log: `D:\ESP_MODEL_TRAIN\reports\s12_peripheral_03_max98357a\max98357a_serial_log.txt`
- Report: `D:\ESP_MODEL_TRAIN\reports\s12_peripheral_03_max98357a\max98357a_test_report.md`
