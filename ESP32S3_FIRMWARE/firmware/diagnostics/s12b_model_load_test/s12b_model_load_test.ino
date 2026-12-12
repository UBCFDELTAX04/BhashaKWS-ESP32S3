#include <Arduino.h>
#include <esp_heap_caps.h>
#include <tensorflow/lite/micro/micro_interpreter.h>
#include <tensorflow/lite/micro/micro_mutable_op_resolver.h>
#include <tensorflow/lite/schema/schema_generated.h>

#include "../../../model/model.h"

constexpr int kTensorArenaSize = 128 * 1024;
alignas(16) static uint8_t tensor_arena[kTensorArenaSize];

const char* kClassLabels[8] = {
    "_silence_", "_unknown_", "stop", "no", "go", "बंद", "नहीं", "शुरू"
};

void printTensorInfo(const char* tag, const TfLiteTensor* t) {
  Serial.printf("%s dims=(", tag);
  for (int i = 0; i < t->dims->size; ++i) {
    Serial.printf("%d%s", t->dims->data[i], (i + 1 < t->dims->size) ? "," : "");
  }
  Serial.printf(") type=%s (%d) bytes=%u scale=%.8f zero_point=%d\n",
                TfLiteTypeGetName(t->type), (int)t->type, (unsigned)t->bytes,
                t->params.scale, t->params.zero_point);
}

void setup() {
  Serial.begin(115200);
  delay(2500);  // Allow USB-Serial/JTAG CDC enumeration

  Serial.println("\n=== S12B: ESP32-S3 TFLM BARE-BOARD MODEL LOADING TEST ===");
  Serial.printf("Chip: %s rev %d | CPU: %d MHz\n", ESP.getChipModel(), ESP.getChipRevision(), ESP.getCpuFreqMHz());
  Serial.printf("Flash size: %u bytes | PSRAM size: %u bytes | Free PSRAM: %u bytes\n",
                ESP.getFlashChipSize(), ESP.getPsramSize(), ESP.getFreePsram());
  Serial.printf("Free heap before interpreter: %u bytes (internal free: %u bytes)\n",
                ESP.getFreeHeap(), heap_caps_get_free_size(MALLOC_CAP_INTERNAL));
  Serial.printf("Arena ptr: 0x%08X | in_internal_ram=%s | initial_size=%d bytes\n",
                (uint32_t)(uintptr_t)tensor_arena,
                esp_ptr_internal(tensor_arena) ? "true" : "false",
                kTensorArenaSize);

  const tflite::Model* model = tflite::GetModel(g_kws_model_data);
  if (model == nullptr) {
    Serial.println("ERROR: tflite::GetModel returned nullptr");
    return;
  }
  Serial.printf("Model schema version: %u (expected %u) | model_len=%u bytes\n",
                (unsigned)model->version(), (unsigned)TFLITE_SCHEMA_VERSION, g_kws_model_data_len);
  if (model->version() != TFLITE_SCHEMA_VERSION) {
    Serial.println("ERROR: Schema version mismatch!");
    return;
  }

  static tflite::MicroMutableOpResolver<5> resolver;
  if (resolver.AddConv2D() != kTfLiteOk ||
      resolver.AddDepthwiseConv2D() != kTfLiteOk ||
      resolver.AddMean() != kTfLiteOk ||
      resolver.AddFullyConnected() != kTfLiteOk ||
      resolver.AddSoftmax() != kTfLiteOk) {
    Serial.println("ERROR: Failed to register one or more operators!");
    return;
  }
  Serial.println("Operators registered: CONV_2D, DEPTHWISE_CONV_2D, MEAN, FULLY_CONNECTED, SOFTMAX (5/5 OK)");

  static tflite::MicroInterpreter interpreter(model, resolver, tensor_arena, kTensorArenaSize);
  TfLiteStatus alloc_status = interpreter.AllocateTensors();
  Serial.printf("AllocateTensors() status: %s (%d)\n",
                alloc_status == kTfLiteOk ? "kTfLiteOk" : "FAILED", (int)alloc_status);
  if (alloc_status != kTfLiteOk) {
    Serial.println("ERROR: AllocateTensors() failed!");
    return;
  }

  size_t used_bytes = interpreter.arena_used_bytes();
  Serial.printf("arena_used_bytes(): %u bytes (%.2f KB) / %d bytes\n",
                (unsigned)used_bytes, used_bytes / 1024.0f, kTensorArenaSize);
  Serial.printf("Free heap after AllocateTensors(): %u bytes (internal free: %u bytes)\n",
                ESP.getFreeHeap(), heap_caps_get_free_size(MALLOC_CAP_INTERNAL));

  printTensorInfo("Input[0]", interpreter.input(0));
  printTensorInfo("Output[0]", interpreter.output(0));

  Serial.println("Class labels [0..7]:");
  for (int i = 0; i < 8; ++i) {
    Serial.printf("  [%d] %s\n", i, kClassLabels[i]);
  }
  Serial.println("=== S12B TEST COMPLETE ===");
}

void loop() {
  delay(1000);
}
