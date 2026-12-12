# S11 — Model Interface & MicroFrontend Contract

## 1. Input Tensor
- **Shape:** `(1, 49, 40, 1)` (`49` time frames × `40` MicroFrontend channels × `1`)
- **Dtype:** `int8` (`1,960` bytes)
- **Quantisation:** `scale = 0.10248162`, `zero_point = -128`

## 2. MicroFrontend-to-Model Quantisation Equation
- MicroFrontend outputs `uint16` filterbank values (`49 × 40`), scaled during training by `0.0390625` (`1 / 25.6`, i.e., `scale_shift=6` convention):
  $$x_{\text{float}} = u_{16} \times 0.0390625$$
- Quantise to INT8 model input:
  $$q_{\text{in}} = \text{clamp}\left(\text{round}\left(\frac{x_{\text{float}}}{0.10248162}\right) + (-128),\ -128,\ 127\right)$$
- Combined integer-to-float-to-int8 factor: `u16 * (0.0390625 / 0.10248162) + (-128)` = `u16 * 0.38116592 - 128`.

## 3. Output Tensor & Exact Class Order
- **Shape:** `(1, 8)`
- **Dtype:** `int8` (`8` bytes)
- **Quantisation:** `scale = 0.00390625`, `zero_point = -128`
- **Dequantisation:** $p_c = (q_{\text{out}, c} - (-128)) \times 0.00390625$

| Class Index | Label | Language |
| ---: | --- | --- |
| 0 | `_silence_` | Aux |
| 1 | `_unknown_` | Aux |
| 2 | `stop` | English |
| 3 | `no` | English |
| 4 | `go` | English |
| 5 | `बंद` | Hindi |
| 6 | `नहीं` | Hindi |
| 7 | `शुरू` | Hindi |
