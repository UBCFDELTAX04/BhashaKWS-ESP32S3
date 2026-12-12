# S8 — Hindi-Only 5-Class Baseline Report

## 1. Training Configuration & Model Size
- **Model:** `s8_dscnn_hindi_5class` (FP32 `.keras`, `7,493` parameters, `194.7 KB` on disk)
- **Frontend:** Identical TFLite Micro `audio_microfrontend_op` (`49x40`, `float32`)
- **Seed:** `59185` | **Epochs run:** `25` (best epoch `20`)
- **Total runtime:** `82.1 s`
- **Gentle class weights:** `{'_silence_': 1.2596999406814575, '_unknown_': 0.7967000007629395, 'बंद': 1.4149999618530273, 'नहीं': 0.6504999995231628, 'शुरू': 0.8781999945640564}`

## 2. Loss & Accuracy Summary
- **Best epoch train loss / acc:** `0.7983` / `0.6344`
- **Best epoch val loss / acc:** `0.5719` / `0.8047`
- **Test loss / acc (`1,839` clips):** `0.5259` / **`0.8358`**

## 3. Test Per-Class Metrics

| Class | Precision | Recall | F1 | Support |
| --- | ---: | ---: | ---: | ---: |
| `_silence_` | 1.0000 | 1.0000 | 1.0000 | 80 |
| `_unknown_` | 0.6200 | 0.3100 | 0.4133 | 200 |
| `बंद` | 0.4324 | 0.3810 | 0.4051 | 84 |
| `नहीं` | 0.8728 | 0.9524 | 0.9109 | 1282 |
| `शुरू` | 0.7634 | 0.7358 | 0.7493 | 193 |
| `macro avg` | 0.7377 | 0.6758 | 0.6957 | 1839 |
| `weighted avg` | 0.8192 | 0.8358 | 0.8206 | 1839 |

## 4. False Activations & Per-Speaker Summary
- **False activations on `_silence_` (`80` test clips):** `0` (`0.00%`)
- **False activations on `_unknown_` (`200` test clips):** `138` (`69.00%`)
- **Total non-target false activations:** `138 / 280` (`49.29%`)
- **Test speaker accuracy (`15` speakers):** min `0.7073`, median `0.8389`, max `1.0000`

*Note: This is a Hindi-only FP32 pipeline baseline, not deployment-ready (no English classes, no INT8 quantisation, no continuous-stream false-alarms/hr).* 
