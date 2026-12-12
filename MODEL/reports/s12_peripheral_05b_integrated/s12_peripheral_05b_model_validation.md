# S12-PERIPHERAL-05B — Integrated Model & Frontend Validation

**Firmware:** `D:\ESP_MODEL_TRAIN\firmware\s12_peripheral_05b_integrated\s12_peripheral_05b_integrated.ino`  
**TFLM Runtime:** `#include <Chirale_TensorFlowLite.h>` (`Chirale_TensorFLowLite 2.0.0`)  
**Model:** Unmodified S11 `model.h` (`arena_used = 72,092 / 131,072` B)

---

## 1. S12D Reference Vector Verification (`CP3_REF`, 10 / 10 Match)

All 10 accepted S12D reference INT8 tensors were executed inside the integrated firmware (with OLED, MicroFrontend, I2S0 RX, I2S1 TX, and button GPIOs initialized):

| Vector | Expected Class | Integrated Pred | Prob | Inference Latency (ms) | Status |
| --- | --- | --- | ---: | ---: | --- |
| `vec0_silence` | `_silence_` (0) | `_silence_` (0) | 0.9922 | 310.60 | PASS |
| `vec1_low_speech_like` | `no` (3) | `no` (3) | 0.5078 | 310.15 | PASS |
| `vec2_high_speech_like` | `नहीं` (6) | `नहीं` (6) | 0.9727 | 310.17 | PASS |
| `vec3_bg_noise` | `_silence_` (0) | `_silence_` (0) | 0.7891 | 310.26 | PASS |
| `vec4_hindi_shuru` | `शुरू` (7) | `शुरू` (7) | 0.8555 | 310.40 | PASS |
| `vec5_english_stop` | `stop` (2) | `stop` (2) | 0.9922 | 310.39 | PASS |
| `vec6_hindi_band` | `बंद` (5) | `बंद` (5) | 0.9961 | 310.54 | PASS |
| `vec7_hindi_nahi` | `नहीं` (6) | `नहीं` (6) | 0.9609 | 310.45 | PASS |
| `vec8_english_no` | `no` (3) | `no` (3) | 0.9219 | 310.57 | PASS |
| `vec9_english_go` | `go` (4) | `go` (4) | 0.8750 | 310.42 | PASS |

- **Argmax Agreement vs S12D:** **`10 / 10` (`100%`)**, with identical output probabilities to S12D.

---

## 2. Live S7 MicroFrontend + TFLM Pipeline (`CP3_LIVE`, `CP4`, `CP5`)

- **Frontend Latency (`fe_ms`):** `26.36 – 26.55 ms` per 1.0 s window (`49 × 40`).
- **Inference Latency (`inf_ms`):** `310.53 – 310.62 ms` per invoke.
- **Heap Stability Across Repeated Inferences:** `free_int = 107,680 B` at `CP3_DONE`, `CP4_DONE`, and `CP5_DONE` (`0 B` leak; `min_int = 107,500 B`).
