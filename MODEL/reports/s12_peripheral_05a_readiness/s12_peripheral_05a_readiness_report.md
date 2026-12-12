# S12-PERIPHERAL-05A — Integrated Firmware Readiness Report

**Project:** ESP_32s3_TINY_MLFM  
**Board:** ESP32-S3-WROOM-1U N8R8 (`COM8`) | **Arduino Core:** `esp32:esp32 3.3.12`  
**TFLM Library:** `Chirale_TensorFLowLite 2.0.0` (`#include <Chirale_TensorFlowLite.h>`)  
**Review Type:** Read-Only Engineering Review (No flashing, compilation, or protected-file edits)

---

## 1. Executive Summary & Go / No-Go Recommendation

- **Recommendation:** **GO — Technically Feasible for S12-PERIPHERAL-05B Integrated Firmware**, subject to explicit user approval and the dual-task architecture constraints below.
- **No hardware pin conflicts, I2S controller conflicts, or internal RAM blockers were found.**

---

## 2. Component Readiness Matrix (Confirmed Facts)

| Subsystem | Assignment / Spec | Verified Status | Evidence Source |
| --- | --- | --- | --- |
| **SSD1306 OLED** | I2C `SDA=GPIO8`, `SCL=GPIO9`, `0x3C`, `128×64` | PASS | `oled_test_report.md` (`Adafruit SSD1306 2.5.17`) |
| **INMP441 Mic** | `I2S_NUM_0` RX `BCLK=4, WS=5, DIN=6`, `L/R=GND`, `16 kHz`, `32-bit` slot (`raw32 >> 16`) | PASS | `inmp441_test_report.md`, `inmp441_signal_quality_investigation.md` |
| **MAX98357A Amp** | `I2S_NUM_1` TX `BCLK=15, LRC=16, DIN=17`, `SD=3.3V`, `GAIN=GND`, `16 kHz`, `16-bit` stereo | PASS | `max98357a_test_report.md` (`0` DMA errors) |
| **3× Push Buttons** | `GPIO10`, `GPIO11`, `GPIO12`, `INPUT_PULLUP`, `40 ms` debounce | PASS | `button_test_report.md` (`0` glitches, `0` false triggers) |
| **S7 MicroFrontend** | Exact TFLM `FrontendProcessSamples`, `49×40`, `27.17 ms` | PASS | `s12c1_frontend_equivalence_report.md`, `s12c1_memory_performance_report.md` |
| **S11 INT8 Model** | `model.h` (`Chirale 2.0.0`), `72,092 / 131,072 B` arena, `309.28 ms` | PASS | `s12d_inference_report.md`, `s12d_memory_reconciliation.md` |

---

## 3. Summary of Critical Technical Findings

1. **I2S Dual-Controller Feasibility:**
   - ESP32-S3 (`SOC_I2S_NUM = 2`) provides independent `I2S_NUM_0` (INMP441 RX) and `I2S_NUM_1` (MAX98357A TX) controllers with separate GDMA channels and GPIO matrix routing.
   - Single-port full-duplex must **not** be used due to different slot widths (`32-bit` mono RX vs `16-bit` stereo TX) and separate pin pairs.
   - During speaker playback, software mic-capture gating (`playback_mute_until_ms`) is required to prevent acoustic echo/self-triggering.

2. **Internal RAM & PSRAM Budget:**
   - Total internal DRAM ceiling is `327,680 B`.
   - Combined internal DRAM commitment (`~26 KB` system + `131 KB` TFLM arena + `11.7 KB` Frontend + `3.9 KB` `fe_u16` + `18.4 KB` I2S0 RX DMA + `9.2 KB` I2S1 TX DMA + `32 KB` PCM snapshot + `~2 KB` OLED + `4 KB` RX task stack) is **`~238,408 B`** (estimated), leaving **`~89,272 B`** free internal DRAM headroom with the snapshot in internal DRAM (or **`~121,272 B`** remaining if the `32,000 B` snapshot is moved to `8 MB` OPI PSRAM). Actual free internal heap, `MALLOC_CAP_DMA`, and PSRAM must be verified at runtime in S12-PERIPHERAL-05B.
   - **Constraint:** I2S DMA buffers (`27,648 B` total) and `tensor_arena` (`131,072 B`) must stay in internal SRAM; `FrontendState` must be allocated once at boot (`FrontendReset()` between windows) to avoid heap fragmentation.

3. **Real-Time Scheduling Requirement:**
   - Inference + OLED (`~360–429 ms`) exceeds the `256 ms` I2S0 RX DMA ring capacity.
   - A **two-task FreeRTOS design** (Core 0 high-priority `audioCaptureTask` + Core 1 `loopTask` for Frontend/TFLM/OLED/playback) is mandatory to avoid dropping microphone frames.

---

## 4. Unresolved Technical Questions & Pre-Deployment Checks (For S12-PERIPHERAL-05B)

1. **USB 5 V Power & Brownout Under Concurrent Load:** All peripherals + `309 ms` CPU inference + MAX98357A chime must be stress-tested together on USB power while monitoring `esp_reset_reason()` for brownouts (keep speaker amplitude conservative, `<= 1600` initially).
2. **SSD1306 I2C Clock Speed:** `100 kHz` is verified (`~92 ms` update); `400 kHz` (`~23 ms`) should be tested on the physical bus if faster UI refresh is needed.
3. **OLED Unicode Font Support:** `Adafruit_GFX` default 5×7 font renders ASCII (`_silence_`, `_unknown_`, `stop`, `no`, `go`), whereas Hindi UTF-8 labels (`बंद`, `नहीं`, `शुरू`) will require ASCII/romanized labels (`BAND`, `NAHI`, `SHURU`) on the OLED while preserving exact UTF-8 labels in Serial/model reporting.

---

## 5. Deliverables Created
- [s12_peripheral_05a_readiness_report.md](file:///D:/ESP_MODEL_TRAIN/reports/s12_peripheral_05a_readiness/s12_peripheral_05a_readiness_report.md)
- [s12_peripheral_05a_i2s_resource_analysis.md](file:///D:/ESP_MODEL_TRAIN/reports/s12_peripheral_05a_readiness/s12_peripheral_05a_i2s_resource_analysis.md)
- [s12_peripheral_05a_memory_budget.md](file:///D:/ESP_MODEL_TRAIN/reports/s12_peripheral_05a_readiness/s12_peripheral_05a_memory_budget.md)
- [s12_peripheral_05a_integration_architecture.md](file:///D:/ESP_MODEL_TRAIN/reports/s12_peripheral_05a_readiness/s12_peripheral_05a_integration_architecture.md)
