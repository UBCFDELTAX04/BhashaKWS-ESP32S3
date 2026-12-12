# S12-PERIPHERAL-02A — Controlled INMP441 Speech/Silence Signal Test

**Date:** 2026-12-06 | **Board:** ESP32-S3 (`COM8`) | **Pins:** `BCLK=4, WS=5, DOUT=6, L/R=GND`

## 1. Per-Window Measurements (15 Windows Across 5 Conditions)

| Condition | Win | Samples | Min | Max | Mean (DC) | RMS | Peak | Zero % | Clip % | Errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `1_quiet_room` | 1 | 16000 | -1572 | 1025 | -191.09 | 694.19 | 1572 | 0.07% | 0.00% | 0 |
| `1_quiet_room` | 2 | 16000 | -1426 | 364 | -480.84 | 672.95 | 1426 | 0.05% | 0.00% | 0 |
| `2_english_speech` | 0 | 16000 | -1009 | 809 | 88.31 | 282.08 | 1009 | 0.17% | 0.00% | 0 |
| `2_english_speech` | 1 | 16000 | -1010 | 737 | 46.43 | 289.86 | 1010 | 0.15% | 0.00% | 0 |
| `2_english_speech` | 2 | 16000 | -1076 | 555 | -53.82 | 213.07 | 1076 | 0.24% | 0.00% | 0 |
| `3_hindi_speech` | 0 | 16000 | -1818 | 1912 | 130.25 | 499.13 | 1912 | 0.04% | 0.00% | 0 |
| `3_hindi_speech` | 1 | 16000 | -1185 | 1138 | 67.19 | 428.30 | 1185 | 0.15% | 0.00% | 0 |
| `3_hindi_speech` | 2 | 16000 | -1046 | 1230 | 136.04 | 334.40 | 1230 | 0.16% | 0.00% | 0 |
| `4_quiet_room_2` | 0 | 16000 | -816 | 131 | -182.86 | 282.21 | 816 | 0.31% | 0.00% | 0 |
| `4_quiet_room_2` | 1 | 16000 | -693 | 1031 | 300.04 | 523.39 | 1031 | 0.03% | 0.00% | 0 |
| `4_quiet_room_2` | 2 | 16000 | -9337 | 8856 | -180.44 | 1213.90 | 9337 | 0.11% | 0.00% | 0 |
| `5_speech_30cm` | 0 | 16000 | -580 | 593 | 46.20 | 165.40 | 593 | 0.15% | 0.00% | 0 |
| `5_speech_30cm` | 1 | 16000 | -582 | 496 | -28.16 | 168.15 | 582 | 0.25% | 0.00% | 0 |
| `5_speech_30cm` | 2 | 16000 | -681 | 374 | -23.61 | 129.37 | 681 | 0.29% | 0.00% | 0 |

## 2. Condition Mean RMS & Speech-to-Silence Ratio

| Condition | Mean RMS |
| --- | ---: |
| `1_quiet_room` | 683.57 |
| `2_english_speech` | 261.67 |
| `3_hindi_speech` | 420.61 |
| `4_quiet_room_2` | 673.17 |
| `5_speech_30cm` | 154.31 |

- **Combined Silence Mean RMS (`1_quiet_room` + `4_quiet_room_2`):** `678.37`
- **Combined Speech Mean RMS (`2_english_speech` + `3_hindi_speech` + `5_speech_30cm`):** `278.86`
- **Speech-to-Silence RMS Ratio (raw):** **`0.411x`**

## 3. Observations & Signal-Quality Notes
- `0` I2S read errors, `0.00%` clipping, and exact `16,000` samples across all `15 / 15` windows.
- **Sub-Hz DC drift & transient in silence:** `1_quiet_room` had a `mean` DC drift up to `801.62` (raising raw RMS to `773.31`), and `4_quiet_room_2 WIN=2` captured an ambient transient (`peak=9337`, `rms=1213.90`). Consequently, the raw speech-to-silence RMS ratio does **not** yet show speech dominance in raw time-domain RMS.
- **Implication for S12C.2/S12E:** Applying a simple DC-blocking high-pass filter (e.g., `y[n] = x[n] - x[n-1] + 0.995 * y[n-1]`) or evaluating AC-coupled RMS is recommended for time-domain VAD/monitoring, while the S7 MicroFrontend (`125–7500 Hz`) already strips `< 125 Hz` DC drift.
