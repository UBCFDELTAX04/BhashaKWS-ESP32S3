# S12-PERIPHERAL-05A — Memory & Processing Budget

**Project:** ESP_32s3_TINY_MLFM  
**Target:** ESP32-S3-WROOM-1U N8R8 (`327,680 B` usable static/heap DRAM, `8 MB` OPI PSRAM, `1,310,720 B` app Flash)  
**TFLM Runtime:** `#include <Chirale_TensorFlowLite.h>` (`Chirale_TensorFLowLite 2.0.0`)

---

## 1. Confirmed Baseline Measurements (From Accepted Diagnostics)

| Component / Stage | Metric | Measured Value | Source |
| --- | --- | ---: | --- |
| TFLM Arena (`Chirale 2.0.0`) | Arena allocated / used | `131,072 B` / `72,092 B` (`58,980 B` spare) | `s12d_memory_reconciliation.md` |
| S12D Free Internal Heap | `MALLOC_CAP_INTERNAL` after 100 inferences | `211,116 B` (with `128 KB` static arena) | `s12d_memory_reconciliation.md` |
| S12D Free PSRAM | `ESP.getFreePsram()` | `8,386,096 B` (`8 MB`) | `s12d_memory_reconciliation.md` |
| S12D Task Stack | `uxTaskGetStackHighWaterMark` | `23,504 B` free (`5,876` words) | `s12d_memory_reconciliation.md` |
| MicroFrontend (`S12C.1`) | `FrontendPopulateState` internal heap delta | `11,672 B` (`sizeof(FrontendState)=136 B`) | `s12c1_memory_performance_report.md` |
| Frontend Latency (`S12C.1`) | 1.0 s window (`49 × 40`) | `27.17 ms` mean (`25.25–28.15 ms`) | `s12c1_memory_performance_report.md` |
| Model Inference (`S12D`) | `interpreter.Invoke()` | `309.28 ms` mean (`309.25–309.60 ms`) | `s12d_inference_report.md` |
| INMP441 Standalone (`S12-P-02`) | Static RAM / Free heap | `58,408 B` / `287,680 B` | `inmp441_memory_performance.md` |
| OLED Standalone (`S12-P-01`) | Static RAM | `24,344 B` | `oled_test_report.md` |
| MAX98357A (`S12-P-03`) | Static RAM / Free heap | `23,864 B` / `333,788 B` | `max98357a_test_report.md` |
| Buttons (`S12-P-04`) | Static RAM | `22,920 B` | `button_diagnostic` build output |

*Note on heap metric differences:* `ESP.getFreeHeap()` (used in S12-PERIPHERAL-02/03) and `heap_caps_get_free_size(MALLOC_CAP_INTERNAL)` include all internal SRAM capabilities; static `.bss` allocations (like `tensor_arena[131072]` and `pcm_buf[16000]`) are deducted from the `327,680 B` DRAM ceiling at link time.

---

## 2. Integrated Internal RAM Budget (Estimates & Verified Allocations)

**Important constraint:** I2S GDMA buffers **must** reside in internal DMA-capable DRAM (`MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL`), not PSRAM. Keeping `tensor_arena` in internal DRAM is also strongly recommended to preserve the verified `309.28 ms` inference latency without OPI PSRAM cache-miss penalties.

| Allocation Item | Placement | Size (Bytes) | Basis |
| --- | --- | ---: | --- |
| Arduino + ESP-IDF + I2S + Wire + USB-CDC static/runtime | Internal DRAM | ~26,000 | Observed (`22.9–24.3 KB` + I2S TX/RX) |
| TFLM `tensor_arena` (`alignas(16)`) | Internal `.bss` | 131,072 | Verified (`72,092 B` used, `58,980 B` spare) |
| MicroFrontend state + internal buffers | Internal Heap | 11,672 | Verified (`S12C.1`) |
| Frontend buffers (`fe_u16[49][40]` + direct write to `in_t->data.int8`) | Internal `.bss` | 3,920 | Calculated (`49 × 40 × 2 B`) |
| INMP441 I2S0 RX DMA (`8 × 512 × 4 B`) + read chunk (`2,048 B`) | Internal DMA RAM | 18,432 | Verified (`inmp441_diagnostic.ino`) |
| MAX98357A I2S1 TX DMA (`8 × 256 × 4 B`) + write chunk (`1,024 B`) | Internal DMA RAM | 9,216 | Verified (`max98357a_diagnostic.ino`) |
| Audio capture / PCM snapshot buffer (1.0 s PCM16, `16,000 × 2 B`) | Internal `.bss` *(or PSRAM `ps_malloc`)* | 32,000 *(0 in DRAM if PSRAM)* | Verified (`inmp441_diagnostic.ino`; 32 KB moved to PSRAM saves 32 KB DRAM) |
| SSD1306 framebuffer (`128×64/8`) + `Wire` buffers | Internal Heap | ~2,000 | Calculated (`1,024 B` + I2C overhead) |
| Dedicated `audioCaptureTask` FreeRTOS stack | Internal Heap | 4,096 | Estimate (`1,024` words) |
| **Total Internal DRAM Committed (Estimated)** | **Internal SRAM** | **~238,408 B** | *(~206,408 B if 32 KB snapshot is moved to PSRAM)* |
| **Remaining Internal DRAM Headroom** *(of `327,680 B`)* | **Internal SRAM** | **~89,272 B** | *(~121,272 B if 32 KB snapshot is moved to PSRAM)* |

*Note: All figures above are link/heap estimates prior to S12-PERIPHERAL-05B runtime measurement and must be verified with `heap_caps_get_free_size(MALLOC_CAP_INTERNAL)`, `MALLOC_CAP_DMA`, and `ESP.getFreePsram()` during 05B execution.*

- **`model.h` (`g_kws_model_data`):** Stored in **Flash `.rodata`** (`~70 KB` binary out of `1,310,720 B` app partition), consuming **`0 B` of DRAM**.
- **Safety Margin Assessment:** `~89 KB` free internal DRAM (with snapshot in PSRAM, or `~57 KB` if all in internal DRAM) provides comfortable headroom for FreeRTOS, Serial, and TFLM stack frames without fragmentation if `FrontendState`, OLED, and audio buffers are allocated **once at startup**.

---

## 3. Processing & Real-Time Timing Budget

| Operation | Measured / Estimated Duration | Execution Context |
| --- | ---: | --- |
| I2S0 RX DMA chunk read (`512` samples) | `32.0 ms` period (blocks waiting for DMA) | Core 0 `audioCaptureTask` (high priority) |
| S7 MicroFrontend (`49 × 40`) | `~27.17 ms` | Core 1 `loopTask` |
| INT8 quantisation (`1,960` elements) | `< 1.0 ms` | Core 1 `loopTask` |
| TFLM `Invoke()` | `~309.28 ms` | Core 1 `loopTask` |
| SSD1306 `display.display()` (`1024 B` @ `100 kHz` / `400 kHz`) | `~92 ms` @ `100 kHz` (`~23 ms` @ `400 kHz`) | Core 1 `loopTask` |
| **Total Inference + Display Cycle** | **`~429 ms`** (`~360 ms` @ `400 kHz` I2C) | Core 1 `loopTask` |

- **Why single-threaded `loop()` would fail:** `I2S_NUM_0` DMA ring holds `8 × 512 = 4,096` samples (`256 ms`). A single-threaded `429 ms` inference+OLED cycle would overflow RX DMA every cycle. Decoupling `audioCaptureTask` onto Core 0 eliminates DMA drops completely.
