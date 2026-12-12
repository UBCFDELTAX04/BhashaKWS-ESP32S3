# S12-PERIPHERAL-05A — Integrated Software Architecture Proposal

**Project:** ESP_32s3_TINY_MLFM  
**Target:** ESP32-S3-WROOM-1U N8R8 (`esp32:esp32 3.3.12`)  
**TFLM Runtime:** `#include <Chirale_TensorFlowLite.h>` (`Chirale_TensorFLowLite 2.0.0`)

---

## 1. Preserved ML & Frontend Contract (Unchanged)

- **Model Header:** `D:\ESP_MODEL_TRAIN\models\export\s11\model.h` (`g_kws_model_data`, unmodified)
- **Interpreter & Ops:** `tflite::MicroMutableOpResolver<5>` (`Conv2D`, `DepthwiseConv2D`, `Mean`, `FullyConnected`, `Softmax`), `tensor_arena` `131,072 B` (`72,092 B` used)
- **Input Tensor:** `(1, 49, 40, 1)`, `int8`, `scale = 0.10248162`, `zero_point = -128`
- **Output Tensor:** `(1, 8)`, `int8`, `scale = 0.00390625`, `zero_point = -128`
- **Class Order:** `0: _silence_`, `1: _unknown_`, `2: stop`, `3: no`, `4: go`, `5: बंद`, `6: नहीं`, `7: शुरू`
- **S7 MicroFrontend:** `16,000 Hz`, mono PCM16, `30 ms` window, `20 ms` step, `40` channels, `125–7500 Hz`, PCAN (`strength=0.95`, `offset=80.0`, `gain_bits=21`), Log enabled, `scale_shift=6`, `output_scale_factor=0.0390625`, output `(49, 40)`.

---

## 2. Dual-Core FreeRTOS Scheduling Strategy

Because `Frontend (27.17 ms) + Invoke (309.28 ms) + OLED (23–92 ms)` takes **`~360–429 ms`**, which exceeds the `256 ms` I2S0 RX DMA ring capacity (`8 × 512` samples at `16 kHz`), **microphone capture must be decoupled from inference and display**.

### Core 0 — `audioCaptureTask` (High Priority, e.g. Priority 3)
1. Blocks on `i2s_channel_read(rx_chan, dma_buf, 512 * sizeof(int32_t), &got, portMAX_DELAY)` every `32 ms`.
2. Extracts signed PCM16 via `(int16_t)(dma_buf[i] >> 16)`.
3. Checks atomic `playback_mute_until_ms`:
   - If speaker feedback is active (or within `150 ms` acoustic tail), overwrites/zeros or skips advancing trigger state so speaker audio cannot self-trigger KWS.
   - Otherwise writes the `512` PCM16 samples into the `16,000`-sample circular ring buffer under a short `portMUX_TYPE` spinlock / mutex (`< 20 µs` copy).
4. Polls/debounces `GPIO 10, 11, 12` (`INPUT_PULLUP`, `40 ms` debounce) or services button event flags and posts events to a FreeRTOS queue (`btnQueue`).

### Core 1 — `loopTask` / Inference & UI Task (Normal Priority, Priority 1)
Executes the main pipeline on a deterministic hop schedule (e.g., every `500 ms`, or on button-triggered listen mode):
1. **Button Event Handling:** Drain `btnQueue` (e.g., mode toggle, manual listen trigger, mute/chime toggle).
2. **Snapshot 1.0 s Audio:** Copy latest `16,000` PCM16 samples from the ring buffer into the linear `snapshot_pcm[16000]` buffer (`< 1 ms`).
3. **Exact S7 MicroFrontend (`~27.17 ms`):** Call `FrontendReset(&fe_state)` once per 1.0 s window (persistent `FrontendState` allocated once in `setup()`), feed `snapshot_pcm` in `step_size` chunks via `FrontendProcessSamples()`, producing `fe_u16[49][40]`.
4. **INT8 Input Preparation (`< 1 ms`):** Convert each `u16` feature directly into `in_t->data.int8[idx]` using `(u16 * 0.0390625f) / 0.10248162f - 128.0f` with `lroundf` and clamp `[-128, 127]` (exact S12C.1/S12D formula).
5. **TFLM Inference (`~309.28 ms`):** Call `interpreter.Invoke()`.
6. **Eight-Class Interpretation:** Read all 8 `int8` outputs, dequantise `p_c = (q_out + 128) * 0.00390625f`, apply confidence threshold / consecutive-hit or cooldown debounce, and identify winning class.
7. **SSD1306 OLED Update (`~23–92 ms`):** Update `128×64` display (state, top class, confidence %, button mode). Using `Wire.setClock(400000)` (if verified stable) cuts I2C transfer from `~92 ms` to `~23 ms`.
8. **Optional MAX98357A Audio Feedback (`I2S_NUM_1`):** On valid keyword detection (when unmuted), set `playback_mute_until_ms = millis() + tone_ms + 150`, play a short low-amplitude confirmation chime (`amp <= 1600`, `20 ms` fade-in/out) on `I2S_NUM_1`, then resume normal capture.

---

## 3. Startup Sequence (`setup()`)

1. `Serial.begin(115200)` + log `esp_reset_reason()` & initial free heap.
2. Configure `GPIO 10, 11, 12` as `INPUT_PULLUP`.
3. Initialize `Wire` (`SDA=8, SCL=9`) and `Adafruit_SSD1306` (`0x3C`); show `"BOOTING..."`.
4. Initialize `MicroFrontend` (`FrontendPopulateState`) **once** and keep persistent.
5. Initialize TFLM (`Chirale_TensorFlowLite.h`, `MicroMutableOpResolver<5>`, `AllocateTensors()`).
6. Initialize `I2S_NUM_0` RX (INMP441, `GPIO 4/5/6`) and `I2S_NUM_1` TX (MAX98357A, `GPIO 15/16/17`).
7. Launch `audioCaptureTask` pinned to Core 0 (`4,096 B` stack).
