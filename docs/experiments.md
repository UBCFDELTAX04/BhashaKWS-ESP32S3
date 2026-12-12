# Experiments Summary

All figures below are copied directly from verified stage reports in `MODEL/reports/` and `results/selected_results/`.

## S9 → S10 Final Bilingual 8-Class Model (`n = 3,357` test clips)

| Class | Support | FP32 Recall | INT8 Recall | FP32 F1 | INT8 F1 | F1 Δ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `_silence_` | 80 | 1.0000 | 1.0000 | 0.9756 | 0.9756 | +0.0000 |
| `_unknown_` | 500 | 0.7200 | 0.7280 | 0.7287 | 0.7273 | -0.0015 |
| `stop` | 411 | 0.9586 | 0.9611 | 0.9528 | 0.9530 | +0.0001 |
| `no` | 405 | 0.7654 | 0.7358 | 0.8062 | 0.7957 | -0.0105 |
| `go` | 402 | 0.7910 | 0.8085 | 0.7536 | 0.7567 | +0.0031 |
| `बंद` | 84 | 0.7500 | 0.7500 | 0.7730 | 0.7730 | +0.0000 |
| `नहीं` | 1,282 | 0.9353 | 0.9298 | 0.9389 | 0.9375 | -0.0014 |
| `शुरू` | 193 | 0.9637 | 0.9637 | 0.9185 | 0.9163 | -0.0023 |
| **Macro avg** | **3,357** | **0.8605** | **0.8596** | **0.8559** | **0.8544** | **-0.0016** |
| **Weighted avg** | **3,357** | **0.8668** | **0.8648** | **0.8667** | **0.8649** | **-0.0018** |

- **S9 Hindi test speaker accuracy (15 unseen speakers):** min `0.8077`, median `0.9118`, max `1.0000`.
- **S9 Silence false activations (`n = 80`):** `0` (`0.00%`).
- **S9 `_unknown_` false activations (`n = 500`):** `139` (`27.80%`).
- **S10 FP32 vs INT8 argmax agreement:** `0.9899`.

## Detailed Stage Reports
- S8 Hindi Baseline: `MODEL/reports/s8_hindi_baseline/`
- S8.1 Hindi Balancing Experiments: `MODEL/reports/s8_1_hindi_experiments/`
- S9 Bilingual Training: `MODEL/reports/s9_bilingual_training/`
- S10 INT8 Quantization: `MODEL/reports/s10_int8_quantisation/`
- S11 Model Export & Arena Estimate: `MODEL/reports/s11_model_export/`
- S12 Hardware & Live Recognition Reports: `MODEL/reports/s12_*`
