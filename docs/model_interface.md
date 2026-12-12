# Model Interface Specification

Verified from `MODEL/reports/s11_model_export/model_interface_documentation.md` and `MODEL/reports/s11_model_export/model_integrity_report.md`.

## Model Artifact Integrity
- **TFLite Binary:** `s10_bilingual_8class_int8.tflite` (`67,056` bytes / `65.48 KB`)
- **TFLite SHA-256:** `1e238c24cbb02a0099fd870b019f619693b049698218acb46b3d536e64e6d7e9`
- **C Header Array:** `g_kws_model_data[]`, `g_kws_model_data_len = 67056u` (16-byte aligned)
- **Header File SHA-256:** `7e4a5676b41a41d1412a49462fbbd33da09098b0b959583b0d1f5541af6da4b4`
- **Reconstructed Payload SHA-256:** `1e238c24cbb02a0099fd870b019f619693b049698218acb46b3d536e64e6d7e9` (exact match)

## Input Tensor
- **Shape:** `(1, 49, 40, 1)` (`1,960` bytes)
- **Dtype:** `int8`
- **Quantization:** `scale = 0.10248162`, `zero_point = -128`
- **Formula from MicroFrontend `uint16` output `u16`:**
  $$x_{\text{float}} = u_{16} \times 0.0390625$$
  $$q_{\text{in}} = \text{clamp}\!\left(\text{round}\!\left(\frac{x_{\text{float}}}{0.10248162}\right) - 128,\ -128,\ 127\right)$$

## Output Tensor & Class Order
- **Shape:** `(1, 8)` (`8` bytes)
- **Dtype:** `int8`
- **Quantization:** `scale = 0.00390625`, `zero_point = -128`
- **Dequantization:** $p_c = (q_{\text{out},c} + 128) \times 0.00390625$

| Index | Label | OLED Label | Language |
| ---: | --- | --- | --- |
| 0 | `_silence_` | `_SILENCE_` | Auxiliary |
| 1 | `_unknown_` | `_UNKNOWN_` | Auxiliary |
| 2 | `stop` | `STOP` | English |
| 3 | `no` | `NO` | English |
| 4 | `go` | `GO` | English |
| 5 | `बंद` | `BAND` | Hindi |
| 6 | `नहीं` | `NAHI` | Hindi |
| 7 | `शुरू` | `SHURU` | Hindi |

## Required TFLM Operators (`MicroMutableOpResolver<5>`)
1. `CONV_2D` (`AddConv2D()`)
2. `DEPTHWISE_CONV_2D` (`AddDepthwiseConv2D()`)
3. `FULLY_CONNECTED` (`AddFullyConnected()`)
4. `MEAN` (`AddMean()`)
5. `SOFTMAX` (`AddSoftmax()`)
