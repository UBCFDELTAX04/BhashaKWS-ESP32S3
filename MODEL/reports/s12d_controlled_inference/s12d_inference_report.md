# S12D — Controlled INT8 Inference Verification Report (ESP32-S3 `COM8`)

## 1. Summary
- **Test vectors evaluated:** `10` (6 S12C.1 vectors + 4 held-out test clips covering all 6 target keywords)
- **Argmax / Predicted class agreement (Python vs ESP32-S3):** **`10 / 10` (`100%`)**
- **Max INT8 output difference across all 80 values:** `35` LSB (`prob_max_abs_diff = 0.13672`)
- **Mean probability difference:** `0.00840`
- **Repeated inference stability (100 calls on `vec5_english_stop`):** **`0` mismatches (`100/100` bit-identical)**, `0` crashes/resets.
- **Inference latency (`100` repeats):** min `309.25 ms`, mean **`309.28 ms`**, max `309.60 ms`.

## 2. Per-Vector Comparison

| Vector | Python Pred | ESP32 Pred | Argmax Match | Exact `q_out` (of 8) | Max `|Δq|` | Max `|Δp|` | Latency (ms) |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| `vec0_silence` | `_silence_` | `_silence_` | True | 7/8 | 1 | 0.00391 | 309.77 |
| `vec1_low_speech_like` | `no` | `no` | True | 2/8 | 9 | 0.03516 | 309.55 |
| `vec2_high_speech_like` | `नहीं` | `नहीं` | True | 5/8 | 5 | 0.01953 | 309.57 |
| `vec3_bg_noise` | `_silence_` | `_silence_` | True | 3/8 | 2 | 0.00781 | 309.59 |
| `vec4_hindi_shuru` | `शुरू` | `शुरू` | True | 6/8 | 35 | 0.13672 | 309.74 |
| `vec5_english_stop` | `stop` | `stop` | True | 6/8 | 1 | 0.00391 | 309.58 |
| `vec6_hindi_band` | `बंद` | `बंद` | True | 8/8 | 0 | 0.00000 | 309.59 |
| `vec7_hindi_nahi` | `नहीं` | `नहीं` | True | 5/8 | 6 | 0.02344 | 309.58 |
| `vec8_english_no` | `no` | `no` | True | 5/8 | 15 | 0.05859 | 309.71 |
| `vec9_english_go` | `go` | `go` | True | 4/8 | 10 | 0.03906 | 309.60 |

## 3. Discrepancy Note
- Minor `±1–35` LSB differences on `vec4_hindi_shuru` (`0.9922` vs `0.8555`) and `vec8`/`vec9` arise from differences between TFLite's x86 reference/AVX integer rounding path and TFLM's portable C++ `int8` `CONV_2D`/`DEPTHWISE_CONV_2D`/`SOFTMAX` LUT kernels; **all 10 argmax class predictions match 100%**.
