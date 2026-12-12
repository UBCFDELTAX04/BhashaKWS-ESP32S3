# S9 — Model Architecture & TensorFlow Lite Micro Op Profile

- **Model name:** `s9_dscnn_bilingual_8class`
- **Total parameters:** `37,576`
- **Layers:**

| Layer | Output Shape | Params |
| --- | --- | ---: |
| `microfrontend` (InputLayer) | `(None, 49, 40, 1)` | 0 |
| `conv2d` (Conv2D) | `(None, 25, 20, 64)` | 576 |
| `batch_normalization` (BatchNormalization) | `(None, 25, 20, 64)` | 256 |
| `re_lu` (ReLU) | `(None, 25, 20, 64)` | 0 |
| `depthwise_conv2d` (DepthwiseConv2D) | `(None, 25, 20, 64)` | 576 |
| `batch_normalization_1` (BatchNormalization) | `(None, 25, 20, 64)` | 256 |
| `re_lu_1` (ReLU) | `(None, 25, 20, 64)` | 0 |
| `conv2d_1` (Conv2D) | `(None, 25, 20, 64)` | 4,096 |
| `batch_normalization_2` (BatchNormalization) | `(None, 25, 20, 64)` | 256 |
| `re_lu_2` (ReLU) | `(None, 25, 20, 64)` | 0 |
| `depthwise_conv2d_1` (DepthwiseConv2D) | `(None, 13, 10, 64)` | 576 |
| `batch_normalization_3` (BatchNormalization) | `(None, 13, 10, 64)` | 256 |
| `re_lu_3` (ReLU) | `(None, 13, 10, 64)` | 0 |
| `conv2d_2` (Conv2D) | `(None, 13, 10, 96)` | 6,144 |
| `batch_normalization_4` (BatchNormalization) | `(None, 13, 10, 96)` | 384 |
| `re_lu_4` (ReLU) | `(None, 13, 10, 96)` | 0 |
| `depthwise_conv2d_2` (DepthwiseConv2D) | `(None, 13, 10, 96)` | 864 |
| `batch_normalization_5` (BatchNormalization) | `(None, 13, 10, 96)` | 384 |
| `re_lu_5` (ReLU) | `(None, 13, 10, 96)` | 0 |
| `conv2d_3` (Conv2D) | `(None, 13, 10, 96)` | 9,216 |
| `batch_normalization_6` (BatchNormalization) | `(None, 13, 10, 96)` | 384 |
| `re_lu_6` (ReLU) | `(None, 13, 10, 96)` | 0 |
| `depthwise_conv2d_3` (DepthwiseConv2D) | `(None, 13, 10, 96)` | 864 |
| `batch_normalization_7` (BatchNormalization) | `(None, 13, 10, 96)` | 384 |
| `re_lu_7` (ReLU) | `(None, 13, 10, 96)` | 0 |
| `conv2d_4` (Conv2D) | `(None, 13, 10, 112)` | 10,752 |
| `batch_normalization_8` (BatchNormalization) | `(None, 13, 10, 112)` | 448 |
| `re_lu_8` (ReLU) | `(None, 13, 10, 112)` | 0 |
| `global_average_pooling2d` (GlobalAveragePooling2D) | `(None, 112)` | 0 |
| `dropout` (Dropout) | `(None, 112)` | 0 |
| `probs` (Dense) | `(None, 8)` | 904 |

- **Expected TFLite Micro Ops (`MicroMutableOpResolver`):** `CONV_2D`, `DEPTHWISE_CONV_2D`, `MEAN` (GlobalAveragePooling2D), `FULLY_CONNECTED`, `SOFTMAX`, `RESHAPE` (fused BatchNorm + ReLU).
