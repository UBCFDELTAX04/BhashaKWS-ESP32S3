# S9 — Unified Bilingual 8-Class Evaluation Report

- **Model:** `s9_dscnn_bilingual_8class` (`37,576` params, `564.9 KB` FP32 `.keras`)
- **Best epoch:** `38` / `45` | **Training time:** `288.8 s`
- **Val loss / acc:** `0.3838` / `0.8635`
- **Test loss / acc (`3,357` clips):** `0.3553` / **`0.8668`**
- **Test Macro F1:** **`0.8559`** | **Weighted F1:** `0.8667`
- **English target accuracy (`stop/no/go`, `n=1218`):** `0.8391`
- **Hindi target accuracy (`बंद/नहीं/शुरू`, `n=1559`):** `0.9288`
- **Silence false activations (`n=80`):** `0` (`0.00%`)
- **`_unknown_` false activations (`n=500`):** `139` (`27.80%`)
- **Hindi test speaker accuracy (`15` speakers):** min `0.8077`, median `0.9118`, max `1.0000`
