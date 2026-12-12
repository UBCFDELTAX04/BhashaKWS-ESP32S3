#include <Arduino.h>
#include <math.h>
#include <esp_heap_caps.h>
#include <esp_timer.h>
#include <Chirale_TensorFlowLite.h>
#include <tensorflow/lite/micro/micro_interpreter.h>
#include <tensorflow/lite/micro/micro_mutable_op_resolver.h>
#include <tensorflow/lite/schema/schema_generated.h>
#include <tensorflow/lite/experimental/microfrontend/lib/frontend.h>
#include <tensorflow/lite/experimental/microfrontend/lib/frontend_util.h>

#include "../../../model/model.h"
#include "test_vectors.h"

constexpr int kTensorArenaSize = 128 * 1024;
alignas(16) static uint8_t tensor_arena[kTensorArenaSize];

constexpr float kOutScaleFactor = 0.0390625f;
constexpr float kInScale = 0.10248162f;
constexpr int kInZp = -128;

static uint16_t fe_u16[49][40];
static int8_t fe_qin[49][40];

void setup() {
  Serial.begin(115200);
  delay(2500);

  Serial.println("\n=== S12C.1: ESP32-S3 MICROFRONTEND EQUIVALENCE TEST ===");

  // Preserve S12B model allocation baseline
  const tflite::Model* model = tflite::GetModel(g_kws_model_data);
  static tflite::MicroMutableOpResolver<5> resolver;
  resolver.AddConv2D();
  resolver.AddDepthwiseConv2D();
  resolver.AddMean();
  resolver.AddFullyConnected();
  resolver.AddSoftmax();
  static tflite::MicroInterpreter interpreter(model, resolver, tensor_arena, kTensorArenaSize);
  TfLiteStatus alloc_st = interpreter.AllocateTensors();
  Serial.printf("Model AllocateTensors: %s | arena_used=%u / %d bytes\n",
                alloc_st == kTfLiteOk ? "kTfLiteOk" : "FAIL",
                (unsigned)interpreter.arena_used_bytes(), kTensorArenaSize);

  uint32_t heap_before_fe = heap_caps_get_free_size(MALLOC_CAP_INTERNAL);

  struct FrontendConfig fe_cfg;
  FrontendFillConfigWithDefaults(&fe_cfg);
  fe_cfg.window.size_ms = 30;
  fe_cfg.window.step_size_ms = 20;
  fe_cfg.filterbank.num_channels = 40;
  fe_cfg.filterbank.lower_band_limit = 125.0f;
  fe_cfg.filterbank.upper_band_limit = 7500.0f;
  fe_cfg.noise_reduction.smoothing_bits = 10;
  fe_cfg.noise_reduction.even_smoothing = 0.025f;
  fe_cfg.noise_reduction.odd_smoothing = 0.06f;
  fe_cfg.noise_reduction.min_signal_remaining = 0.05f;
  fe_cfg.pcan_gain_control.enable_pcan = 1;
  fe_cfg.pcan_gain_control.strength = 0.95f;
  fe_cfg.pcan_gain_control.offset = 80.0f;
  fe_cfg.pcan_gain_control.gain_bits = 21;
  fe_cfg.log_scale.enable_log = 1;
  fe_cfg.log_scale.scale_shift = 6;

  struct FrontendState fe_state;
  int pop_ok = FrontendPopulateState(&fe_cfg, &fe_state, 16000);
  uint32_t heap_after_fe = heap_caps_get_free_size(MALLOC_CAP_INTERNAL);

  Serial.printf("FrontendPopulateState: %s | sizeof(FrontendState)=%u\n",
                pop_ok ? "OK" : "FAIL", (unsigned)sizeof(fe_state));
  Serial.printf("Internal heap before FE: %u B | after FE: %u B | FE alloc delta: %d B\n",
                heap_before_fe, heap_after_fe, (int)heap_before_fe - (int)heap_after_fe);

  if (!pop_ok) return;

  for (int v = 0; v < kNumTestVectors; ++v) {
    FrontendReset(&fe_state);
    const int16_t* pcm = kTestVectors[v];
    int64_t t0 = esp_timer_get_time();

    int pos = 0;
    int frame_idx = 0;
    while (pos < kNumSamples) {
      size_t num_read = 0;
      struct FrontendOutput out = FrontendProcessSamples(&fe_state, pcm + pos, kNumSamples - pos, &num_read);
      pos += (int)num_read;
      if (out.size > 0 && frame_idx < 49) {
        for (int c = 0; c < 40; ++c) {
          uint16_t u = out.values[c];
          fe_u16[frame_idx][c] = u;
          float f = (float)u * kOutScaleFactor;
          int q = (int)lroundf(f / kInScale) + kInZp;
          if (q < -128) q = -128;
          if (q > 127) q = 127;
          fe_qin[frame_idx][c] = (int8_t)q;
        }
        frame_idx++;
      }
      if (num_read == 0) break;
    }
    int64_t dt_us = esp_timer_get_time() - t0;

    Serial.printf("VEC_START %d %s frames=%d time_us=%lld\n", v, kVecNames[v], frame_idx, (long long)dt_us);
    for (int r = 0; r < frame_idx; ++r) {
      Serial.printf("U16 %d %d:", v, r);
      for (int c = 0; c < 40; ++c) {
        Serial.printf("%u%s", fe_u16[r][c], (c < 39) ? "," : "\n");
      }
      Serial.printf("QIN %d %d:", v, r);
      for (int c = 0; c < 40; ++c) {
        Serial.printf("%d%s", (int)fe_qin[r][c], (c < 39) ? "," : "\n");
      }
    }
    Serial.printf("VEC_END %d\n", v);
  }

  FrontendFreeStateContents(&fe_state);
  Serial.printf("Internal heap after FE free: %u B\n", heap_caps_get_free_size(MALLOC_CAP_INTERNAL));
  Serial.println("=== S12C.1 COMPLETE ===");
}

void loop() {
  delay(1000);
}
