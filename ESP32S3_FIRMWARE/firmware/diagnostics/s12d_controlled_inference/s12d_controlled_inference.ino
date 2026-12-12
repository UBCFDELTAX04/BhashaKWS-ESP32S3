#include <Arduino.h>
#include <esp_heap_caps.h>
#include <esp_timer.h>
#include <Chirale_TensorFlowLite.h>
#include <tensorflow/lite/micro/micro_interpreter.h>
#include <tensorflow/lite/micro/micro_mutable_op_resolver.h>
#include <tensorflow/lite/schema/schema_generated.h>

#include "../../../model/model.h"
#include "s12d_test_vectors.h"

constexpr int kTensorArenaSize = 128 * 1024;
alignas(16) static uint8_t tensor_arena[kTensorArenaSize];

const char* kClassLabels[8] = {
    "_silence_", "_unknown_", "stop", "no", "go", "बंद", "नहीं", "शुरू"
};

void setup() {
  Serial.begin(115200);
  delay(2500);

  Serial.println("\n=== S12D: ESP32-S3 CONTROLLED INT8 INFERENCE TEST ===");
  uint32_t heap_before = heap_caps_get_free_size(MALLOC_CAP_INTERNAL);
  Serial.printf("Internal heap before model: %u B | Free PSRAM: %u B\n",
                heap_before, ESP.getFreePsram());

  const tflite::Model* model = tflite::GetModel(g_kws_model_data);
  if (!model || model->version() != TFLITE_SCHEMA_VERSION) {
    Serial.println("ERROR: Invalid model or schema");
    return;
  }

  static tflite::MicroMutableOpResolver<5> resolver;
  resolver.AddConv2D();
  resolver.AddDepthwiseConv2D();
  resolver.AddMean();
  resolver.AddFullyConnected();
  resolver.AddSoftmax();

  static tflite::MicroInterpreter interpreter(model, resolver, tensor_arena, kTensorArenaSize);
  TfLiteStatus alloc_st = interpreter.AllocateTensors();
  Serial.printf("AllocateTensors: %s | arena_used=%u / %d bytes\n",
                alloc_st == kTfLiteOk ? "kTfLiteOk" : "FAIL",
                (unsigned)interpreter.arena_used_bytes(), kTensorArenaSize);
  if (alloc_st != kTfLiteOk) return;

  uint32_t heap_after_alloc = heap_caps_get_free_size(MALLOC_CAP_INTERNAL);
  Serial.printf("Internal heap after AllocateTensors: %u B | delta: %d B\n",
                heap_after_alloc, (int)heap_before - (int)heap_after_alloc);

  TfLiteTensor* in_t = interpreter.input(0);
  TfLiteTensor* out_t = interpreter.output(0);
  Serial.printf("Input: dims=(%d,%d,%d,%d) type=%s scale=%.8f zp=%d\n",
                in_t->dims->data[0], in_t->dims->data[1], in_t->dims->data[2], in_t->dims->data[3],
                TfLiteTypeGetName(in_t->type), in_t->params.scale, in_t->params.zero_point);
  Serial.printf("Output: dims=(%d,%d) type=%s scale=%.8f zp=%d\n",
                out_t->dims->data[0], out_t->dims->data[1],
                TfLiteTypeGetName(out_t->type), out_t->params.scale, out_t->params.zero_point);

  // 1. Run all 10 controlled test vectors
  int8_t ref_vec5_out[8] = {0};
  for (int v = 0; v < kNumTestVectors; ++v) {
    memcpy(in_t->data.int8, kTestInputs[v], kInputElements);
    int64_t t0 = esp_timer_get_time();
    TfLiteStatus inv_st = interpreter.Invoke();
    int64_t dt_us = esp_timer_get_time() - t0;

    if (inv_st != kTfLiteOk) {
      Serial.printf("ERROR: Invoke failed on vec %d\n", v);
      return;
    }

    int best_idx = 0;
    int8_t best_q = out_t->data.int8[0];
    for (int c = 1; c < 8; ++c) {
      if (out_t->data.int8[c] > best_q) {
        best_q = out_t->data.int8[c];
        best_idx = c;
      }
    }
    if (v == 5) {
      memcpy(ref_vec5_out, out_t->data.int8, 8);
    }

    float conf = ((float)best_q - (float)out_t->params.zero_point) * out_t->params.scale;
    Serial.printf("OUT %d %s time_us=%lld argmax=%d conf=%.4f q=%d,%d,%d,%d,%d,%d,%d,%d\n",
                  v, kVecNames[v], (long long)dt_us, best_idx, conf,
                  (int)out_t->data.int8[0], (int)out_t->data.int8[1],
                  (int)out_t->data.int8[2], (int)out_t->data.int8[3],
                  (int)out_t->data.int8[4], (int)out_t->data.int8[5],
                  (int)out_t->data.int8[6], (int)out_t->data.int8[7]);
  }

  // 2. Repeated inference stability test (100 iterations on vec5_english_stop)
  constexpr int kRepeats = 100;
  int64_t min_us = 999999999LL, max_us = 0, sum_us = 0;
  int mismatches = 0;
  for (int r = 0; r < kRepeats; ++r) {
    memcpy(in_t->data.int8, kTestInputs[5], kInputElements);
    int64_t t0 = esp_timer_get_time();
    TfLiteStatus st = interpreter.Invoke();
    int64_t dt = esp_timer_get_time() - t0;
    if (st != kTfLiteOk) {
      Serial.printf("ERROR: Repeat %d failed!\n", r);
      return;
    }
    if (dt < min_us) min_us = dt;
    if (dt > max_us) max_us = dt;
    sum_us += dt;
    for (int c = 0; c < 8; ++c) {
      if (out_t->data.int8[c] != ref_vec5_out[c]) {
        mismatches++;
        break;
      }
    }
  }

  uint32_t heap_after_100 = heap_caps_get_free_size(MALLOC_CAP_INTERNAL);
  UBaseType_t stack_hwm = uxTaskGetStackHighWaterMark(NULL);
  Serial.printf("STABILITY_100: repeats=%d mismatches=%d min_us=%lld mean_us=%.1f max_us=%lld\n",
                kRepeats, mismatches, (long long)min_us, (double)sum_us / kRepeats, (long long)max_us);
  Serial.printf("MEMORY_AFTER_100: internal_free=%u B | free_psram=%u B | stack_hwm_words=%u\n",
                heap_after_100, ESP.getFreePsram(), (unsigned)stack_hwm);
  Serial.println("=== S12D COMPLETE ===");
}

void loop() {
  delay(1000);
}
