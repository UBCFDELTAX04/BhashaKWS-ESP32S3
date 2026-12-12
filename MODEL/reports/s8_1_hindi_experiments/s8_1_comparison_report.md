# S8.1 — Hindi Baseline Improvement Experiment Report

**Date:** 2026-12-06  
**Workspace:** `D:\ESP_MODEL_TRAIN`  
**Original S8 Baseline Preserved:** `models/fp32/s8_hindi_baseline.keras` (`7,493` params, Test Acc `0.8358`, Macro F1 `0.6957`).

---

## 1. Architecture & Experimental Setup

- **Architecture (`s8_1_dscnn_45k`):** `Conv2D(64, 3x3, s=2)` -> `4x [DepthwiseConv2D(3x3) + Conv2D(1x1)]` (`64, 96(s=2), 96, 112`) -> `GlobalAveragePooling2D` -> `Dropout(0.30)` -> `Dense(5, softmax)` = **`37,237` parameters**.
- **Frontend & Augmentation:** Identical TFLite Micro `49x40` `float32` MicroFrontend; train-only augmentation (`±100 ms` shift, `5–15 dB` noise, `±6 dB` gain, SpecAugment); `35` epochs, seed `59185`.
- **Selection rule:** Validation-only selection (`val_macro_f1`). Final test evaluation performed **only** on the winning configuration (`exp4`).

---

## 2. Validation Comparison Across All 4 Experiments

| Experiment | Balancing | `_unknown_` Pool | Params | Time (s) | Val Loss | Val Acc | Val Macro F1 | Val `बंद` Recall | Val `_unknown_` Recall |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `exp1_cap48k_s8weights_hiunk` | S8 weights | Hindi only | 37,237 | 168.9 | 0.2483 | 0.9150 | 0.8702 | 0.6667 | 0.6733 |
| `exp2_cap48k_balanced_hiunk` | Balanced batch | Hindi only | 37,237 | 169.4 | **0.2286** | **0.9150** | 0.8810 | 0.8000 | 0.7733 |
| `exp3_cap48k_bal_modw_hiunk` | Balanced + mod weights | Hindi only | 37,237 | 183.2 | 0.2803 | 0.8897 | 0.8670 | 0.8000 | 0.7867 |
| **`exp4_cap48k_bal_modw_enhiunk`** | Balanced + mod weights | **Hindi + EN non-target** | 37,237 | 183.8 | 0.2732 | 0.9025 | **0.8892** | **0.9333** | **0.8033** |

---

## 3. Final Test Evaluation (Selected Best: `exp4_cap48k_bal_modw_enhiunk`)

- **Test Accuracy:** **`0.8985`** (`+6.27%` vs S8 baseline `0.8358`)
- **Test Macro F1:** **`0.8740`** (`+0.1783` vs S8 baseline `0.6957`)

| Class | Precision | Recall | F1 | Support | S8 Baseline Recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| `_silence_` | 0.9756 | **1.0000** | 0.9877 | 80 | 1.0000 |
| `_unknown_` | 0.7876 | **0.8250** | 0.8059 | 400 | 0.3100 |
| `बंद` | 0.6261 | **0.8571** | 0.7236 | 84 | 0.3810 |
| `नहीं` | 0.9529 | **0.9150** | 0.9335 | 1,282 | 0.9524 |
| `शुरू` | 0.9219 | **0.9171** | 0.9195 | 193 | 0.7358 |
| **macro avg** | **0.8528** | **0.9028** | **0.8740** | **2,039** | — |

- **Per-speaker test accuracy (`15` Hindi speakers):** `0.7308` min / `0.8882` median / `1.0000` max (up from `0.7073` min / `0.8389` median).
- **Non-target false activations on `_unknown_` (`400` test clips):** `68 / 400` (`17.0%`, down from `69.0%` in S8).

---

## 4. Recommendation for S9 Unified 8-Class Training

- **Adopt the `exp4` recipe** for S9:
  1. DS-CNN (`~37k–50k` params, `64/96/112` filters)
  2. **Balanced batch sampling** + **moderate minority weighting** (`बंद`: `1.35`)
  3. **Enriched `_unknown_` pool** (Kathbath non-target Hindi + Speech Commands non-target English, strictly excluding `stop`, `no`, `go`)
  4. **Train-only augmentation** (`±100 ms`, `5–15 dB` noise, `±6 dB` gain, SpecAugment)
