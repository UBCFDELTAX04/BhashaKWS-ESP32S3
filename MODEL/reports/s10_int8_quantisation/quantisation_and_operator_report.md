# S10 — INT8 Quantisation Metadata & Operator Compatibility Report

- **FP32 model size:** `564.86 KB`
- **INT8 `.tflite` size:** **`65.48 KB`**
- **Input tensor:** `shape=(np.int32(1), np.int32(49), np.int32(40), np.int32(1))`, `dtype=int8`, `scale=0.10248162`, `zero_point=-128`
- **Output tensor:** `shape=(np.int32(1), np.int32(8))`, `dtype=int8`, `scale=0.00390625`, `zero_point=-128`
- **All tensor dtypes:** `{'int8': 24, 'int32': 14}`
- **Total operator nodes:** `12`
- **Unique operators (`MicroMutableOpResolver` list):** `['CONV_2D', 'DEPTHWISE_CONV_2D', 'FULLY_CONNECTED', 'MEAN', 'SOFTMAX']`
- **Unsupported / Flex / Float-fallback ops:** `[]` (none; verified with `BUILTIN_WITHOUT_DEFAULT_DELEGATES`)

## MicroFrontend -> INT8 Model Interface
1. Compute S7 MicroFrontend (`49 x 40` `uint16` * `0.0390625` -> `float32`).
2. Quantise to INT8 input: `q = round(x_float / 0.10248162) + (-128)`, clamped to `[-128, 127]` (`int8`).
3. Dequantise INT8 output: `p = (q_out - (-128)) * 0.00390625`.
