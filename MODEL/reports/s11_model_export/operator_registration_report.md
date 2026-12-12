# S11 — Operator Registration & TFLite Micro Compatibility Report

## Operators Found in `s10_bilingual_8class_int8.tflite`

| Node Index | Operator | Inputs | Outputs |
| ---: | --- | --- | --- |
| 0 | `CONV_2D` | `[0, 21, 20]` | `[22]` |
| 1 | `DEPTHWISE_CONV_2D` | `[22, 19, 18]` | `[23]` |
| 2 | `CONV_2D` | `[23, 17, 16]` | `[24]` |
| 3 | `DEPTHWISE_CONV_2D` | `[24, 15, 14]` | `[25]` |
| 4 | `CONV_2D` | `[25, 13, 12]` | `[26]` |
| 5 | `DEPTHWISE_CONV_2D` | `[26, 11, 10]` | `[27]` |
| 6 | `CONV_2D` | `[27, 9, 8]` | `[28]` |
| 7 | `DEPTHWISE_CONV_2D` | `[28, 7, 6]` | `[29]` |
| 8 | `CONV_2D` | `[29, 5, 4]` | `[30]` |
| 9 | `MEAN` | `[30, 1]` | `[31]` |
| 10 | `FULLY_CONNECTED` | `[31, 3, 2]` | `[32]` |
| 11 | `SOFTMAX` | `[32]` | `[33]` |

## Recommended `MicroMutableOpResolver` Registration (ESP32-S3)

```cpp
static tflite::MicroMutableOpResolver<5> micro_op_resolver;
micro_op_resolver.AddConv2D();
micro_op_resolver.AddDepthwiseConv2D();
micro_op_resolver.AddMean();
micro_op_resolver.AddFullyConnected();
micro_op_resolver.AddSoftmax();
```

## TFLite Analyzer Output (Operator Versions & Subgraphs)

```text
=== D:\ESP_MODEL_TRAIN\models\int8\s10\s10_bilingual_8class_int8.tflite ===

Your TFLite model has '1' subgraph(s). In the subgraph description below,
T# represents the Tensor numbers. For example, in Subgraph#0, the CONV_2D op takes
tensor #0 and tensor #21 and tensor #20 as input and produces tensor #22 as output.

Subgraph#0 main(T#0) -> [T#33]
  Op#0 CONV_2D(T#0, T#21, T#20[-33344, -32947, -20557, 37910, -20197, ...]) -> [T#22]
  Op#1 DEPTHWISE_CONV_2D(T#22, T#19, T#18[5372, -3208, -1988, -970, 7760, ...]) -> [T#23]
  Op#2 CONV_2D(T#23, T#17, T#16[-3514, 1805, -4848, 10245, -4325, ...]) -> [T#24]
  Op#3 DEPTHWISE_CONV_2D(T#24, T#15, T#14[6819, -6740, -6131, -7907, 2672, ...]) -> [T#25]
  Op#4 CONV_2D(T#25, T#13, T#12[9031, 1548, 12860, -7818, -4993, ...]) -> [T#26]
  Op#5 DEPTHWISE_CONV_2D(T#26, T#11, T#10[3849, -2586, 295, -1161, 2606, ...]) -> [T#27]
  Op#6 CONV_2D(T#27, T#9, T#8[-6343, 5118, -5439, -3459, 2846, ...]) -> [T#28]
  Op#7 DEPTHWISE_CONV_2D(T#28, T#7, T#6[-4322, 7942, 773, 572, 3529, ...]) -> [T#29]
  Op#8 CONV_2D(T#29, T#5, T#4[-2223, -2322, -1524, -3893, -1401, ...]) -> [T#30]
  Op#9 MEAN(T#30, T#1[1, 2]) -> [T#31]
  Op#10 FULLY_CONNECTED(T#31, T#3, T#2[709, 215, -786, 470, 2571, ...]) -> [T#32]
  Op#11 SOFTMAX(T#32) -> [T#33]

Tensors of Subgraph#0
  T#0(serving_default_microfrontend:0) shape_signature:[-1, 49, 40, 1], type:INT8
  T#1(s9_dscnn_bilingual_8class/global_average_pooling2d/Mean/reduction_indices) shape:[2], type:INT32 RO 8 bytes, buffer: 2, data:[1, 2]
  T#2(s9_dscnn_bilingual_8class/probs/BiasAdd) shape:[8], type:INT32 RO 32 bytes, buffer: 3, data:[709, 215, -786, 470, 2571, ...]
  T#3(s9_dscnn_bilingual_8class/probs/MatMul) shape:[8, 112], type:INT8 RO 896 bytes, buffer: 4, data:[., ., ., ., ., ...]
  T#4(s9_dscnn_bilingual_8class/re_lu_8/Relu;s9_dscnn_bilingual_8class/batch_normalization_8/batchnorm/add_1;s9_dscnn_bilingual_8class/conv2d_4/convolution;s9_dscnn_bilingual_8class/batch_normalization_8/batchnorm/sub) shape:[112], type:INT32 RO 448 bytes, buffer: 5, data:[-2223, -2322, -1524, -3893, -1401, ...]
  T#5(s9_dscnn_bilingual_8class/conv2d_4/convolution) shape:[112, 1, 1, 96], type:INT8 RO 10752 bytes, buffer: 6, data:[., P, ., ., ., ...]
  T#6(s9_dscnn_bilingual_8class/re_lu_7/Relu;s9_dscnn_bilingual_8class/batch_normalization_7/batchnorm/add_1;s9_dscnn_bilingual_8class/batch_normalization_7/batchnorm/mul_1;s9_dscnn_bilingual_8class/depthwise_conv2d_3/depthwise;s9_dscnn_bilingual_8class/batch_normalization_7/batchnorm/mul;s9_dscnn_bilingual_8class/batch_normalization_7/batchnorm/sub) shape:[96], type:INT32 RO 384 bytes, buffer: 7, data:[-4322, 7942, 773, 572, 3529, ...]
  T#7(s9_dscnn_bilingual_8class/batch_normalization_7/batchnorm/mul_1;s9_dscnn_bilingual_8class/depthwise_conv2d_3/depthwise;s9_dscnn_bilingual_8class/batch_normalization_7/batchnorm/mul) shape:[1, 3, 3, 96], type:INT8 RO 864 bytes, buffer: 8, data:[1, ., ., ., ., ...]
  T#8(s9_dscnn_bilingual_8class/re_lu_6/Relu;s9_dscnn_bilingual_8class/batch_normalization_6/batchnorm/add_1;s9_dscnn_bilingual_8class/conv2d_3/convolution;s9_dscnn_bilingual_8class/batch_normalization_6/batchnorm/sub) shape:[96], type:INT32 RO 384 bytes, buffer: 9, data:[-6343, 5118, -5439, -3459, 2846, ...]
  T#9(s9_dscnn_bilingual_8class/conv2d_3/convolution) shape:[96, 1, 1, 96], type:INT8 RO 9216 bytes, buffer: 10, data:[., ., ., ., j, ...]
  T#10(s9_dscnn_bilingual_8class/re_lu_5/Relu;s9_dscnn_bilingual_8class/batch_normalization_5/batchnorm/add_1;s9_dscnn_bilingual_8class/batch_normalization_5/batchnorm/mul_1;s9_dscnn_bilingual_8class/depthwise_conv2d_2/depthwise;s9_dscnn_bilingual_8class/batch_normalization_5/batchnorm/mul;s9_dscnn_bilingual_8class/batch_normalization_5/batchnorm/sub) shape:[96], type:INT32 RO 384 bytes, buffer: 11, data:[3849, -2586, 295, -1161, 2606, ...]
  T#11(s9_dscnn_bilingual_8class/batch_normalization_5/batchnorm/mul_1;s9_dscnn_bilingual_8class/depthwise_conv2d_2/depthwise;s9_dscnn_bilingual_8class/batch_normalization_5/batchnorm/mul) shape:[1, 3, 3, 96], type:INT8 RO 864 bytes, buffer: 12, data:[., c, ., ., ., ...]
  T#12(s9_dscnn_bilingual_8class/re_lu_4/Relu;s9_dscnn_bilingual_8class/batch_normalization_4/batchnorm/add_1;s9_dscnn_bilingual_8class/conv2d_2/convolution;s9_dscnn_bilingual_8class/batch_normalization_4/batchnorm/sub) shape:[96], type:INT32 RO 384 bytes, buffer: 13, data:[9031, 1548, 12860, -7818, -4993, ...]
  T#13(s9_dscnn_bilingual_8class/conv2d_2/convolution) shape:[96, 1, 1, 64], type:INT8 RO 6144 bytes, buffer: 14, data:[., ., ., ., ., ...]
  T#14(s9_dscnn_bilingual_8class/re_lu_3/Relu;s9_dscnn_bilingual_8class/batch_normalization_3/batchnorm/add_1;s9_dscnn_bilingual_8class/batch_normalization_3/batchnorm/mul_1;s9_dscnn_bilingual_8class/depthwise_conv2d_1/depthwise;s9_dscnn_bilingual_8class/batch_normalization_3/batchnorm/mul;s9_dscnn_bilingual_8class/batch_normalization_3/batchnorm/sub) shape:[64], type:INT32 RO 256 bytes, buffer: 15, data:[6819, -6740, -6131, -7907, 2672, ...]
  T#15(s9_dscnn_bilingual_8class/batch_normalization_3/batchnorm/mul_1;s9_dscnn_bilingual_8class/depthwise_conv2d_1/depthwise;s9_dscnn_bilingual_8class/batch_normalization_3/batchnorm/mul) shape:[1, 3, 3, 64], type:INT8 RO 576 bytes, buffer: 16, data:[., q, x, ., ., ...]
  T#16(s9_dscnn_bilingual_8class/re_lu_2/Relu;s9_dscnn_bilingual_8class/batch_normalization_2/batchnorm/add_1;s9_dscnn_bilingual_8class/conv2d_1/convolution;s9_dscnn_bilingual_8class/batch_normalization_2/batchnorm/sub) shape:[64], type:INT32 RO 256 bytes, buffer: 17, data:[-3514, 1805, -4848, 10245, -4325, ...]
  T#17(s9_dscnn_bilingual_8class/conv2d_1/convolution) shape:[64, 1, 1, 64], type:INT8 RO 4096 bytes, buffer: 18, data:[., ", ., K, ., ...]
  T#18(s9_dscnn_bilingual_8class/re_lu_1/Relu;s9_dscnn_bilingual_8class/batch_normalization_1/batchnorm/add_1;s9_dscnn_bilingual_8class/batch_normalization_1/batchnorm/mul_1;s9_dscnn_bilingual_8class/depthwise_conv2d/depthwise;s9_dscnn_bilingual_8class/batch_normalization_1/batchnorm/mul;s9_dscnn_bilingual_8class/batch_normalization_1/batchnorm/sub) shape:[64], type:INT32 RO 256 bytes, buffer: 19, data:[5372, -3208, -1988, -970, 7760, ...]
  T#19(s9_dscnn_bilingual_8class/batch_normalization_1/batchnorm/mul_1;s9_dscnn_bilingual_8class/depthwise_conv2d/depthwise;s9_dscnn_bilingual_8class/batch_normalization_1/batchnorm/mul) shape:[1, 3, 3, 64], type:INT8 RO 576 bytes, buffer: 20, data:[., ., >, P, >, ...]
  T#20(s9_dscnn_bilingual_8class/re_lu/Relu;s9_dscnn_bilingual_8class/batch_normalization/batchnorm/add_1;s9_dscnn_bilingual_8class/conv2d/convolution;s9_dscnn_bilingual_8class/batch_normalization/batchnorm/sub) shape:[64], type:INT32 RO 256 bytes, buffer: 21, data:[-33344, -32947, -20557, 37910, -20197, ...]
  T#21(s9_dscnn_bilingual_8class/conv2d/convolution) shape:[64, 3, 3, 1], type:INT8 RO 576 bytes, buffer: 22, data:[., 3, ., !, ., ...]
  T#22(s9_dscnn_bilingual_8class/re_lu/Relu;s9_dscnn_bilingual_8class/batch_normalization/batchnorm/add_1;s9_dscnn_bilingual_8class/conv2d/convolution;s9_dscnn_bilingual_8class/batch_normalization/batchnorm/sub1) shape_signature:[-1, 25, 20, 64], type:INT8
  T#23(s9_dscnn_bilingual_8class/re_lu_1/Relu;s9_dscnn_bilingual_8class/batch_normalization_1/batchnorm/add_1;s9_dscnn_bilingual_8class/batch_normalization_1/batchnorm/mul_1;s9_dscnn_bilingual_8class/depthwise_conv2d/depthwise;s9_dscnn_bilingual_8class/batch_normalization_1/batchnorm/mul;s9_dscnn_bilingual_8class/batch_normalization_1/batchnorm/sub1) shape_signature:[-1, 25, 20, 64], type:INT8
  T#24(s9_dscnn_bilingual_8class/re_lu_2/Relu;s9_dscnn_bilingual_8class/batch_normalization_2/batchnorm/add_1;s9_dscnn_bilingual_8class/conv2d_1/convolution;s9_dscnn_bilingual_8class/batch_normalization_2/batchnorm/sub1) shape_signature:[-1, 25, 20, 64], type:INT8
  T#25(s9_dscnn_bilingual_8class/re_lu_3/Relu;s9_dscnn_bilingual_8class/batch_normalization_3/batchnorm/add_1;s9_dscnn_bilingual_8class/batch_normalization_3/batchnorm/mul_1;s9_dscnn_bilingual_8class/depthwise_conv2d_1/depthwise;s9_dscnn_bilingual_8class/batch_normalization_3/batchnorm/mul;s9_dscnn_bilingual_8class/batch_normalization_3/batchnorm/sub1) shape_signature:[-1, 13, 10, 64], type:INT8
  T#26(s9_dscnn_bilingual_8class/re_lu_4/Relu;s9_dscnn_bilingual_8class/batch_normalization_4/batchnorm/add_1;s9_dscnn_bilingual_8class/conv2d_2/convolution;s9_dscnn_bilingual_8class/batch_normalization_4/batchnorm/sub1) shape_signature:[-1, 13, 10, 96], type:INT8
  T#27(s9_dscnn_bilingual_8class/re_lu_5/Relu;s9_dscnn_bilingual_8class/batch_normalization_5/batchnorm/add_1;s9_dscnn_bilingual_8class/batch_normalization_5/batchnorm/mul_1;s9_dscnn_bilingual_8class/depthwise_conv2d_2/depthwise;s9_dscnn_bilingual_8class/batch_normalization_5/batchnorm/mul;s9_dscnn_bilingual_8class/batch_normalization_5/batchnorm/sub1) shape_signature:[-1, 13, 10, 96], type:INT8
  T#28(s9_dscnn_bilingual_8class/re_lu_6/Relu;s9_dscnn_bilingual_8class/batch_normalization_6/batchnorm/add_1;s9_dscnn_bilingual_8class/conv2d_3/convolution;s9_dscnn_bilingual_8class/batch_normalization_6/batchnorm/sub1) shape_signature:[-1, 13, 10, 96], type:INT8
  T#29(s9_dscnn_bilingual_8class/re_lu_7/Relu;s9_dscnn_bilingual_8class/batch_normalization_7/batchnorm/add_1;s9_dscnn_bilingual_8class/batch_normalization_7/batchnorm/mul_1;s9_dscnn_bilingual_8class/depthwise_conv2d_3/depthwise;s9_dscnn_bilingual_8class/batch_normalization_7/batchnorm/mul;s9_dscnn_bilingual_8class/batch_normalization_7/batchnorm/sub1) shape_signature:[-1, 13, 10, 96], type:INT8
  T#30(s9_dscnn_bilingual_8class/re_lu_8/Relu;s9_dscnn_bilingual_8class/batch_normalization_8/batchnorm/add_1;s9_dscnn_bilingual_8class/conv2d_4/convolution;s9_dscnn_bilingual_8class/batch_normalization_8/batchnorm/sub1) shape_signature:[-1, 13, 10, 112], type:INT8
  T#31(s9_dscnn_bilingual_8class/global_average_pooling2d/Mean) shape_signature:[-1, 112], type:INT8
  T#32(s9_dscnn_bilingual_8class/probs/MatMul;s9_dscnn_bilingual_8class/probs/BiasAdd) shape_signature:[-1, 8], type:INT8
  T#33(StatefulPartitionedCall_1:0) shape_signature:[-1, 8], type:INT8

---------------------------------------------------------------
Your TFLite model has '1' signature_def(s).

Signature#0 key: 'serving_default'
- Subgraph: Subgraph#0
- Inputs: 
    'microfrontend' : T#0
- Outputs: 
    'output_0' : T#33

---------------------------------------------------------------
              Model size:      67056 bytes
    Non-data buffer size:      29336 bytes (43.75 %)
  Total data buffer size:      37720 bytes (56.25 %)
    (Zero value buffers):          0 bytes (00.00 %)

* Buffers of TFLite model are mostly used for constant tensors.
  And zero value buffers are buffers filled with zeros.
  Non-data buffers area are used to store operators, subgraphs and etc.
  You can find more details from https://github.com/tensorflow/tensorflow/blob/master/tensorflow/lite/schema/schema.fbs
```
