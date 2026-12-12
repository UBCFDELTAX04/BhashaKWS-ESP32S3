# S12B — TFLM Runtime Compatibility Report

**Date:** 2026-12-06  
**Target:** `ESP32-S3 (QFN56) rev v0.2` (`COM8`)

---

## 1. Firmware Environment & Dependencies

- **Arduino ESP32 Core:** `esp32:esp32` **`3.3.12`**
- **FQBN:** `esp32:esp32:esp32s3:FlashSize=8M,PSRAM=opi,USBMode=hwcdc,CDCOnBoot=cdc`
- **Compiler Toolchain:** `xtensa-esp32s3-elf-g++` (package `esp-x32\2601`)
- **TFLite Micro Library:** `Chirale_TensorFLowLite` **`2.0.0`** (`C:\Users\adity\OneDrive\Documents\Arduino\libraries\Chirale_TensorFLowLite`)
- **ESP-NN Acceleration:** Not bundled in `Chirale_TensorFLowLite 2.0.0` (uses portable TFLM C++ kernels; compatible with both internal SRAM and PSRAM).
- **Header Discovery Note:** `library.properties` declares `includes=Chirale_TensorFlowLite.h` (lowercase `l`), while the file on disk is `Chirale_TensorFLowLite.h` (uppercase `L`); including `<tensorflow/lite/micro/micro_interpreter.h>` directly with `--libraries "C:\Users\adity\OneDrive\Documents\Arduino\libraries"` compiles cleanly.

---

## 2. Operator Registration (`MicroMutableOpResolver<5>`)

All five required operators in `s10_bilingual_8class_int8.tflite` / `model.h` are present and verified in `micro_mutable_op_resolver.h`:
- `AddConv2D()` — **OK**
- `AddDepthwiseConv2D()` — **OK**
- `AddMean()` — **OK**
- `AddFullyConnected()` — **OK**
- `AddSoftmax()` — **OK**
