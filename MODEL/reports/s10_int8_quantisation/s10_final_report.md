# S10 — INT8 Quantisation & Host Verification Report

- **FP32 Accuracy / Macro F1:** `0.8668` / `0.8559`
- **INT8 Accuracy / Macro F1:** **`0.8648`** / **`0.8544`**
- **Accuracy Delta (INT8 - FP32):** `-0.0021`
- **Macro F1 Delta (INT8 - FP32):** `-0.0016`
- **Argmax Prediction Agreement (FP32 vs INT8):** `0.9899`
- **Mean / Max Probability Diff (`|p_fp32 - p_int8|`):** `0.00355` / `0.14556`
- **INT8 Model Size:** `65.48 KB` (vs FP32 `.keras` `564.86 KB`)
- **Required TFLM Ops:** `['CONV_2D', 'DEPTHWISE_CONV_2D', 'FULLY_CONNECTED', 'MEAN', 'SOFTMAX']` (Unsupported: `[]`)

## Per-Class Recall & F1 Comparison

| Class | FP32 Recall | INT8 Recall | Recall Δ | FP32 F1 | INT8 F1 | F1 Δ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `_silence_` | 1.0000 | 1.0000 | +0.0000 | 0.9756 | 0.9756 | +0.0000 |
| `_unknown_` | 0.7200 | 0.7280 | +0.0080 | 0.7287 | 0.7273 | -0.0015 |
| `stop` | 0.9586 | 0.9611 | +0.0024 | 0.9528 | 0.9530 | +0.0001 |
| `no` | 0.7654 | 0.7358 | -0.0296 | 0.8062 | 0.7957 | -0.0105 |
| `go` | 0.7910 | 0.8085 | +0.0174 | 0.7536 | 0.7567 | +0.0031 |
| `बंद` | 0.7500 | 0.7500 | +0.0000 | 0.7730 | 0.7730 | +0.0000 |
| `नहीं` | 0.9353 | 0.9298 | -0.0055 | 0.9389 | 0.9375 | -0.0014 |
| `शुरू` | 0.9637 | 0.9637 | +0.0000 | 0.9185 | 0.9163 | -0.0023 |
| `macro avg` | 0.8605 | 0.8596 | -0.0009 | 0.8559 | 0.8544 | -0.0016 |
| `weighted avg` | 0.8668 | 0.8648 | -0.0021 | 0.8667 | 0.8649 | -0.0018 |
