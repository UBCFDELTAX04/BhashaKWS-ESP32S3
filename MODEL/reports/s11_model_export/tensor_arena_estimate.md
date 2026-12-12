# S11 — Tensor Arena Memory Estimate (Analytical, Pre-Hardware)

> [!IMPORTANT]
> Exact TFLite Micro tensor arena usage **cannot** be measured on host `tf.lite.Interpreter`; it depends on TFLM's `GreedyMemoryPlanner`, `TfLiteTensor`/`NodeAndRegistration` metadata, and ESP-NN scratch buffers. Exact measurement will be performed on the ESP32-S3 in S12 via `interpreter.arena_used_bytes()`.

## Tensor Dimensions & Largest Buffers
- **Input tensor:** `shape=(1, 49, 40, 1)`, `dtype=int8` = **`1960` bytes**
- **Output tensor:** `shape=(1, 8)`, `dtype=int8` = **`8` bytes**
- **Largest feature-map / weight tensors:**

| Tensor Index | Shape | Dtype | Size (bytes) |
| ---: | --- | --- | ---: |
| 22 | `(1, 25, 20, 64)` | `int8` | 32,000 |
| 23 | `(1, 25, 20, 64)` | `int8` | 32,000 |
| 24 | `(1, 25, 20, 64)` | `int8` | 32,000 |
| 30 | `(1, 13, 10, 112)` | `int8` | 14,560 |
| 26 | `(1, 13, 10, 96)` | `int8` | 12,480 |
| 27 | `(1, 13, 10, 96)` | `int8` | 12,480 |
| 28 | `(1, 13, 10, 96)` | `int8` | 12,480 |
| 29 | `(1, 13, 10, 96)` | `int8` | 12,480 |
| 5 | `(112, 1, 1, 96)` | `int8` | 10,752 |
| 9 | `(96, 1, 1, 96)` | `int8` | 9,216 |

## Analytical Arena Estimate
- **Peak concurrent dual-activation buffers:** `32,000 B + 32,000 B = 64,000 B` (`62.5 KB`, from `(1, 25, 20, 64)` `int8` feature maps).
- **Estimated minimum TFLM tensor arena (activations + metadata + conv/depthwise scratch):** `~85–105 KB` (analytical estimate, unmeasured).
- **Recommended initial allocation on ESP32-S3 (with safety margin):** **`128 KB` (`131,072` bytes)**, 16-byte aligned (`alignas(16) uint8_t tensor_arena[128 * 1024]`).
- **S12 Measurement Procedure:** Allocate `128 KB` on ESP32-S3, call `interpreter.AllocateTensors()`, and log `interpreter.arena_used_bytes()` to lock the exact tight arena size.
