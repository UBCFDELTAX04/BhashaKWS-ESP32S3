# S12-PERIPHERAL-03R — MAX98357A Speaker Re-Diagnostic Report

**Date:** 2026-12-07 | **Board:** ESP32-S3-WROOM-1U N8R8 (`COM8`) | **Arduino Core:** `esp32:esp32 3.3.12`  
**Firmware:** `D:\ESP_MODEL_TRAIN\firmware\max98357a_diagnostic_rerun\max98357a_diagnostic_rerun.ino`  
**Wiring:** `VIN=5V`, `GND=Common GND`, `BCLK=GPIO15`, `LRC=GPIO16`, `DIN=GPIO17`, `SD=3.3V`, `GAIN=GND`, `OUT+/OUT-=8-ohm speaker`

---

## 1. Inspection of Previous Diagnostic (`S12-PERIPHERAL-03`) & I2S TX Config

- In `S12-PERIPHERAL-03` (`max98357a_test_report.md`), all software/DMA checks passed (`dma_errors=0`, `heap` steady at `333,788 B`, `rst=USB_RESET`), **but physical listening and thermal confirmation were left pending**.
- `I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO)` in `esp32s3-libs/3.3.12/include/esp_driver_i2s/include/driver/i2s_std.h` configures `slot_bit_width=AUTO`, `slot_mode=STEREO`, `slot_mask=I2S_STD_SLOT_BOTH`, `ws_pol=false`, `bit_shift=true`, `left_align=true`, `big_endian=false`. Duplicating each signed 16-bit mono sample into `[L, R]` (`stereo_buf[2*i]` and `stereo_buf[2*i+1]`) drives both Left and Right I2S slots identically.
- Note: Previous amplitudes (`800–1500` / `2.4%–4.6% FS`) were very quiet; this rerun tests `amp=2500` (`7.6% FS`) and `amp=5000` (`15.3% FS`, still conservative) plus the prerecorded `"Keyword identified."` PCM16 clip.

---

## 2. Rerun Software & DMA Telemetry (`max98357a_rerun_serial_log.txt`)

| Test | Freq / Clip | Amp / Peak | Frames | L+R Samples | Write Errors | Heap Before / After (B) | Reset Reason |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| `SILENCE` (pre) | 0 Hz | 0 | 4,800 | 9,600 | 0 | 333,524 / 333,524 | `USB_RESET` |
| `TONE_440_LOW` | 440 Hz | 2,500 | 16,000 | 32,000 | 0 | 333,524 / 333,524 | `USB_RESET` |
| `TONE_880_LOW` | 880 Hz | 2,500 | 16,000 | 32,000 | 0 | 333,524 / 333,524 | `USB_RESET` |
| `TONE_1000_LOW` | 1,000 Hz | 2,500 | 16,000 | 32,000 | 0 | 333,524 / 333,524 | `USB_RESET` |
| `TONE_440_MED` | 440 Hz | 5,000 | 16,000 | 32,000 | 0 | 333,524 / 333,524 | `USB_RESET` |
| `AUDIO_CLIP` | `"Keyword identified."` | 5,000 | 17,064 | 34,128 | 0 | 333,524 / 333,524 | `USB_RESET` |
| `SILENCE` (post) | 0 Hz | 0 | 6,400 | 12,800 | 0 | 333,524 / 333,524 | `USB_RESET` |

- **Minimum Free Heap:** `328,212 B` (`0` bytes leaked, `0` brownouts/resets).

---

## 3. Physical Listening & Troubleshooting Gate (Observed)

- **Audible output:** **NONE** — user reported no sound produced during the rerun (`TONE_440_LOW`, `880`, `1000`, `TONE_440_MED`, `AUDIO_CLIP`).
- **Amplifier temperature:** **Cool** — user reported the MAX98357A remains cool (consistent with either shutdown/unpowered `VIN`/`SD` or open speaker load).
- **Ordered Hardware Checks Required Next:**
  1. `VIN` = `4.7–5.0 V` relative to `GND` (verify ESP32-S3 `5V` header pin is actually live).
  2. `SD` = `3.3 V` relative to `GND` (`> 1.4 V` required to exit shutdown).
  3. `BCLK` (`GPIO 15`), `LRC` (`GPIO 16`), `DIN` (`GPIO 17`) continuity / no swapped pins.
  4. `OUT+` and `OUT-` speaker wiring & coil impedance (~`8 Ω`, not open circuit).
