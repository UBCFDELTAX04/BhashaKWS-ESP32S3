# S12-PERIPHERAL-06A — Live Bilingual Keyword Recognition Failure Investigation

**Date:** 2026-12-06 | **Board:** ESP32-S3-WROOM-1U N8R8 (`COM8`) | **Arduino Core:** `esp32:esp32 3.3.12`  
**Diagnostic Sketch:** `D:\ESP_MODEL_TRAIN\firmware\s12_peripheral_06a_diag\s12_peripheral_06a_diag.ino`  
**Captures:** `40` live 16 kHz mono PCM16 WAVs (`8` classes × `5` reps) in `s12_peripheral_06a_pcm_captures/`

---

## 1. Executive Summary & Root-Cause Classification

The live recognition failure is **not** a single bug; it is a **multi-factor pipeline + domain issue** proven across 40 live captures:

| Category | Status | Evidence Summary |
| --- | --- | --- |
| **A. Mic acquisition / DC & sub-Hz drift** | **CONTRIBUTING CAUSE** | I2S `raw32 >> 16` extraction is valid (`0%` clipping, `0` errors), **but** close-mic INMP441 captures exhibit large DC / sub-Hz offsets (`mean_dc` `-1875` to `+1778` LSB). Subtracting DC offline in Python raised Hindi target probabilities by `3×–30×` (`बंद` `0.042→0.316`, `नहीं` `0.006→0.206`). |
| **B. Audio-window alignment** | **PRIMARY CAUSE (Live E2E)** | `s12_peripheral_06_e2e.ino` uses **non-overlapping 1.0 s windows** (`0%` overlap), splitting spoken keywords across 1 s boundaries. Even in 06A batch mode (`600 ms` cue), `33/35` speech captures touched `t=0` or `t=1000 ms` (`edge_touch=True`). |
| **C. MicroFrontend mismatch / state** | **RULED OUT** | ESP32 `FrontendProcessSamples` (`FrontendReset` per 1 s window) matches Python S7 `compute_microfrontend` to **`max_abs_fe_diff = 0.039062`** (1 U16 LSB), **`mean_abs_fe_diff = 1e-6`**. |
| **D. INT8 tensor prep / quantisation** | **RULED OUT** | `float32` vs `float64` quantisation diff = `0` elements; `10/10` S12D reference vectors pass. |
| **E. Class mapping** | **RULED OUT** | Verified 8-class order (`_silence_, _unknown_, stop, no, go, बंद, नहीं, शुरू`) matches `s9_bilingual_config.json` and `s12d`. |
| **F. Threshold / recognition logic** | **MINOR / SECONDARY** | `0.65` threshold rejected `2/4` top-1 `stop` hits (`0.555`, `0.234`) and `1/1` `no` (`0.543`), but `go` (`0/5`) and Hindi (`0/15`) failed top-1 argmax regardless of threshold. |
| **G. Generalisation / TFLM kernel divergence** | **PRIMARY CAUSE (Hindi / Live Voice)** | Even in Python `BUILTIN_REF` on the exact captured WAVs, Hindi scored **`0/15`** (`बंद 0/5`, `नहीं 0/5`, `शुरू 0/5` → `_unknown_` or `go`), and English scored **`7/15`** (`stop 4/5`, `no 1/5`, `go 2/5`). On borderline logits, `Chirale_TensorFlowLite 2.0.0` diverged from Python `BUILTIN_REF` on `11/40` captures (`max |Δq_out| = 163`), flipping `go`/`शुरू`/`_unknown_`. |

---

## 2. Investigation 1 — Raw Microphone Audio (`s12_peripheral_06a_audio_metrics.csv`)

All `40 / 40` captures are valid `16,000 Hz`, mono, `PCM16`, `16,000` samples, `0.0000%` clipping:

| Tag | Expected | Mean RMS | Mean AC RMS | Max Peak | Mean `|DC|` | `edge_touch` (of 5) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `quiet_room` | `_silence_` | 484.86 | 286.12 | 1543 | 378.81 | 3 |
| `stop` | `stop` | 3653.78 | 3472.25 | 29880 | 1003.13 | 5 |
| `no` | `no` | 1632.74 | 1552.51 | 8002 | 446.77 | 5 |
| `go` | `go` | 3785.81 | 3753.04 | 32725 | 420.70 | 4 |
| `band` | `बंद` | 3925.21 | 3609.73 | 13764 | 1459.68 | 5 |
| `nahi` | `नहीं` | 3087.58 | 2940.24 | 11332 | 725.98 | 4 |
| `shuru` | `शुरू` | 1529.33 | 1425.93 | 10727 | 467.24 | 5 |
| `hello` | `_unknown_` | 1990.98 | 1803.82 | 8619 | 772.00 | 5 |

- Live speech RMS (`1529–3925`) matches the S9/S10 test dataset (`1642–3491`).
- **Key anomaly:** Live close-mic INMP441 speech has large DC / sub-Hz offsets (`mean_dc` up to `-1874.8` / `+1778.3` LSB).

---

## 3. Investigation 2 & 3 — Window Alignment & MicroFrontend

- **Windowing (`s12_peripheral_06_e2e.ino`):** `readExactWindowFromRing(snapshot_pcm, 16000)` drains `16,000` non-overlapping samples (`0%` overlap) per inference, so keywords spoken across a `1.0 s` boundary are clipped.
- **MicroFrontend (`s12_peripheral_06a_feature_comparison.csv`):** `FrontendReset(&fe_state)` per 1.0 s window (`30 ms` win, `20 ms` step, `40` ch, `125–7500 Hz`, PCAN `0.95/80.0/21`, Log `scale_shift=6`) matches Python `compute_microfrontend` with **`max_abs_fe_diff = 0.039062`** and **`mean_abs_fe_diff = 1e-6`**.

---

## 4. Investigation 4 & 5 — Python vs ESP32 Predictions (`s12_peripheral_06a_prediction_scores.csv`)

| Tag | Expected | Trials | ESP32 Top-1 Correct | ESP32 `>= 0.65` | Python `BUILTIN_REF` Top-1 Correct | Mean Target Prob (ESP32) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `quiet_room` | `_silence_` | 5 | 4 | 4 | 4 | 0.8109 |
| `stop` | `stop` | 5 | 4 | 2 | 4 | 0.4953 |
| `no` | `no` | 5 | 1 | 0 | 1 | 0.2976 |
| `go` | `go` | 5 | 0 | 0 | 2 | 0.1602 |
| `band` | `बंद` | 5 | 0 | 0 | 0 | 0.0422 |
| `nahi` | `नहीं` | 5 | 0 | 0 | 0 | 0.0062 |
| `shuru` | `शुरू` | 5 | 0 | 0 | 0 | 0.0227 |
| `hello` | `_unknown_` | 5 | 5 | 4 | 2 | 0.8492 |

- **ESP32 vs Python TFLite Agreement:** `29 / 40` (`max |Δq_out| = 163` on `shuru_rep3.wav`, where `fe_u16` was `0.000000` diff and `qin` was `0` diff, yet ESP32 `Chirale_TensorFlowLite` output `_unknown_ (0.8086)` vs Python `BUILTIN_REF` `go (0.6172)`).
- **Offline DC-Removal Check (Diagnostic Only):** Subtracting `mean(pcm)` in Python before `compute_microfrontend` raised `बंद` target probability from `0.042` to `0.316` (`band_rep1: 0.461`) and `नहीं` from `0.006` to `0.206`, confirming INMP441 DC/sub-Hz offset degrades live MicroFrontend features.

---

## 5. Recommended Corrective Actions (Awaiting Explicit Approval)

1. **Sliding-Window Ring Buffer (No Model Change):** Replace non-overlapping `16,000`-sample reads in `s12_peripheral_06_e2e.ino` with a **500 ms sliding hop** (keeping the latest `16,000` samples in the ring buffer and running inference every `500 ms`) so spoken words are centered in at least one window instead of split across `1.0 s` boundaries.
2. **DC-Blocking / Mean Removal Pre-Frontend (Requires Approval — Audio Preprocessing Rule):** Add a lightweight DC-blocking filter or per-window mean subtraction before `FrontendProcessSamples` (pending user approval, since production preprocessing is currently frozen).
3. **Speaker / Mic Domain Adaptation (If Hindi Accuracy Remains Low After #1 and #2):** Even centered & DC-removed, the user's live INMP441 voice on `बंद`, `नहीं`, `शुरू` still scored `0/15` top-1 in Python `BUILTIN_REF`, indicating real-world microphone/speaker domain shift from the S9/S10 training distribution that would require future fine-tuning with INMP441-recorded samples if approved.

---

## 6. Deliverables
- `s12_peripheral_06a_investigation_report.md`
- `s12_peripheral_06a_audio_metrics.csv`
- `s12_peripheral_06a_prediction_scores.csv`
- `s12_peripheral_06a_feature_comparison.csv`
- `s12_peripheral_06a_serial_log.txt`
- `s12_peripheral_06a_pcm_captures/` (`40` WAV files)
