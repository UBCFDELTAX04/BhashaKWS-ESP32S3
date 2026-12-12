# S12D — Tensor Arena & Memory Reconciliation Report

## 1. Resolution of S12B (`123,404 B`) vs S12C.1 / S12D (`72,092 B`) Arena Discrepancy
- **Root cause identified:** Both `Adafruit TensorFlow Lite 1.2.5` and `Chirale_TensorFLowLite 2.0.0` are installed in `OneDrive\Documents\Arduino\libraries`.
- In **S12B**, `s12b_model_load_test.ino` did not `#include <Chirale_TensorFlowLite.h>` (only `<tensorflow/lite/micro/micro_interpreter.h>`), so `arduino-cli` resolved `Adafruit TensorFlow Lite 1.2.5` (alphabetically first), whose older TFLM memory planner used **`123,404` bytes**.
- In **S12C.1 and S12D**, `#include <Chirale_TensorFlowLite.h>` explicitly resolved `Chirale_TensorFLowLite 2.0.0`, whose newer TFLM `GreedyMemoryPlanner` uses **`72,092` bytes (`70.40 KB`)** for the identical `model.h`, `MicroMutableOpResolver<5>`, and `128 KB` arena.

## 2. S12D On-Device Memory Measurements (`COM8`)
- **Arena used (`arena_used_bytes()`):** **`72,092 / 131,072` bytes (`70.40 KB`)** (`58,980` bytes spare inside `128 KB` static internal RAM arena).
- **Internal heap before model:** `211,596` B
- **Internal heap after `AllocateTensors()`:** `211,380` B (`-216` B)
- **Internal heap after 100 repeated inferences:** `211,116` B (no progressive leak).
- **Free PSRAM:** `8,386,096` B (`8 MB`).
- **Task stack high-water mark (`uxTaskGetStackHighWaterMark`):** `5,876` words (`23,504` B free).
- **Headroom assessment:** With `Chirale_TensorFlowLite 2.0.0`, `128 KB` internal arena (`72 KB` used) + `~211 KB` free internal heap + `11.4 KB` MicroFrontend state leaves ample margin for I2S DMA buffers and OLED in S12C.2/S12E.
