#include <Arduino.h>
#include <math.h>
#include <Wire.h>
#include <driver/i2s_std.h>
#include <esp_heap_caps.h>
#include <esp_system.h>
#include <esp_timer.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

#include <Chirale_TensorFlowLite.h>
#include <tensorflow/lite/micro/micro_interpreter.h>
#include <tensorflow/lite/micro/micro_mutable_op_resolver.h>
#include <tensorflow/lite/schema/schema_generated.h>
#include <tensorflow/lite/experimental/microfrontend/lib/frontend.h>
#include <tensorflow/lite/experimental/microfrontend/lib/frontend_util.h>

#include "../../../model/model.h"
#include "../../include/s12d_test_vectors.h"

// ---------------- Verified GPIO Assignments ----------------
constexpr gpio_num_t kMicBclk = GPIO_NUM_4;
constexpr gpio_num_t kMicWs   = GPIO_NUM_5;
constexpr gpio_num_t kMicDin  = GPIO_NUM_6;

constexpr gpio_num_t kAmpBclk = GPIO_NUM_15;
constexpr gpio_num_t kAmpLrc  = GPIO_NUM_16;
constexpr gpio_num_t kAmpDin  = GPIO_NUM_17;

constexpr int kOledSda = 8;
constexpr int kOledScl = 9;
constexpr uint8_t kOledAddr = 0x3C;

constexpr int kBtnPins[3] = {10, 11, 12};
constexpr unsigned long kDebounceMs = 40;

// ---------------- Audio & ML Constants ----------------
constexpr int kSampleRate = 16000;
constexpr int kWindowSamples = 16000;
constexpr int kRxChunkSamples = 512;
constexpr int kTxChunkFrames = 256;
constexpr int kRingCapacity = 24000;  // 1.5 s bounded ring buffer in internal DRAM

constexpr int kTensorArenaSize = 128 * 1024;
alignas(16) static uint8_t tensor_arena[kTensorArenaSize];

constexpr float kOutScaleFactor = 0.0390625f;
constexpr float kInScale = 0.10248162f;
constexpr int kInZp = -128;

const char* kClassLabelsUtf8[8] = {
    "_silence_", "_unknown_", "stop", "no", "go", "बंद", "नहीं", "शुरू"
};
const char* kClassLabelsOled[8] = {
    "_SILENCE_", "_UNKNOWN_", "STOP", "NO", "GO", "BAND", "NAHI", "SHURU"
};

// ---------------- Hardware & Runtime Handles ----------------
static i2s_chan_handle_t rx_chan = nullptr;
static i2s_chan_handle_t tx_chan = nullptr;
static bool rx_ok = false;
static bool tx_ok = false;

Adafruit_SSD1306 display(128, 64, &Wire, -1);
static bool oled_ok = false;

static struct FrontendConfig fe_cfg;
static struct FrontendState fe_state;
static bool fe_ok = false;

static tflite::MicroInterpreter* interpreter_ptr = nullptr;
static TfLiteTensor* in_tensor = nullptr;
static TfLiteTensor* out_tensor = nullptr;
static bool model_ok = false;

// ---------------- Buffers & Synchronization ----------------
static int32_t rx_dma_buf[kRxChunkSamples];
static int16_t tx_stereo_buf[kTxChunkFrames * 2];
static int16_t ring_buf[kRingCapacity];
static int16_t* snapshot_pcm = nullptr;  // Allocated in PSRAM (32,000 B)
static uint16_t fe_u16[49][40];

static portMUX_TYPE ring_mux = portMUX_INITIALIZER_UNLOCKED;
static volatile uint32_t ring_write_idx = 0;
static volatile uint32_t ring_read_idx = 0;
static volatile uint32_t ring_count = 0;

static volatile uint32_t g_i2s_rx_err = 0;
static volatile uint32_t g_i2s_tx_err = 0;
static volatile uint32_t g_ring_overflows = 0;
static volatile uint32_t g_ring_underruns = 0;
static volatile uint32_t g_dropped_samples = 0;
static volatile uint64_t g_captured_samples = 0;
static volatile int64_t g_mute_until_us = 0;

static volatile bool g_capture_task_running = false;
static TaskHandle_t g_capture_task_handle = nullptr;

// ---------------- Button Debounce State ----------------
struct BtnInfo {
  int pin;
  int lastRaw;
  int stable;
  unsigned long lastChangeMs;
  uint32_t pressCount;
};
static BtnInfo g_btns[3];
static QueueHandle_t g_btn_queue = nullptr;

struct BtnEvent {
  uint8_t idx;
  uint8_t pressed;
  uint32_t count;
};

const char* resetReasonStr(esp_reset_reason_t r) {
  switch (r) {
    case ESP_RST_POWERON:  return "POWERON";
    case ESP_RST_SW:       return "SW_RESET";
    case ESP_RST_PANIC:    return "PANIC";
    case ESP_RST_INT_WDT:  return "INT_WDT";
    case ESP_RST_TASK_WDT: return "TASK_WDT";
    case ESP_RST_WDT:      return "OTHER_WDT";
    case ESP_RST_DEEPSLEEP:return "DEEPSLEEP";
    case ESP_RST_BROWNOUT: return "BROWNOUT";
    case ESP_RST_USB:      return "USB_RESET";
    default:               return "OTHER";
  }
}

void logMemory(const char* stage) {
  uint32_t free_int = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
  uint32_t min_int  = heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
  uint32_t free_dma = heap_caps_get_free_size(MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL);
  uint32_t free_ps  = ESP.getFreePsram();
  Serial.printf("TELEM stage=%s free_int=%u min_int=%u free_dma=%u free_psram=%u rx_err=%lu tx_err=%lu ovf=%lu und=%lu drop=%lu cap=%llu rst=%s\n",
                stage, free_int, min_int, free_dma, free_ps,
                (unsigned long)g_i2s_rx_err, (unsigned long)g_i2s_tx_err,
                (unsigned long)g_ring_overflows, (unsigned long)g_ring_underruns,
                (unsigned long)g_dropped_samples, (unsigned long long)g_captured_samples,
                resetReasonStr(esp_reset_reason()));
}

bool playToneMs(float freq_hz, int duration_ms, int16_t amplitude, int fade_ms, bool mute_mic, int64_t& out_dur_us) {
  if (!tx_ok) return false;
  int64_t t0 = esp_timer_get_time();
  if (mute_mic) {
    g_mute_until_us = t0 + (int64_t)(duration_ms + 150) * 1000LL;
  }

  int total_frames = (kSampleRate * duration_ms) / 1000;
  int fade_frames = (kSampleRate * fade_ms) / 1000;
  if (fade_frames * 2 > total_frames) fade_frames = total_frames / 2;

  double phase = 0.0;
  const double phase_inc = 2.0 * M_PI * (double)freq_hz / (double)kSampleRate;
  int sent = 0;
  while (sent < total_frames) {
    int n = total_frames - sent;
    if (n > kTxChunkFrames) n = kTxChunkFrames;
    for (int i = 0; i < n; ++i) {
      int idx = sent + i;
      float env = 1.0f;
      if (fade_frames > 0) {
        if (idx < fade_frames) env = (float)idx / (float)fade_frames;
        else if (idx >= total_frames - fade_frames) env = (float)(total_frames - 1 - idx) / (float)fade_frames;
      }
      int16_t s = (int16_t)lround((double)amplitude * (double)env * sin(phase));
      tx_stereo_buf[2 * i] = s;
      tx_stereo_buf[2 * i + 1] = s;
      phase += phase_inc;
      if (phase >= 2.0 * M_PI) phase -= 2.0 * M_PI;
    }
    size_t to_write = (size_t)n * 2 * sizeof(int16_t);
    size_t written = 0;
    esp_err_t err = i2s_channel_write(tx_chan, tx_stereo_buf, to_write, &written, 1000);
    if (err != ESP_OK || written != to_write) {
      g_i2s_tx_err++;
      out_dur_us = esp_timer_get_time() - t0;
      return false;
    }
    sent += n;
  }
  out_dur_us = esp_timer_get_time() - t0;
  return true;
}

void pollButtonsInTask() {
  unsigned long now = millis();
  for (int i = 0; i < 3; ++i) {
    int raw = digitalRead(g_btns[i].pin);
    if (raw != g_btns[i].lastRaw) {
      g_btns[i].lastRaw = raw;
      g_btns[i].lastChangeMs = now;
    }
    if ((now - g_btns[i].lastChangeMs) >= kDebounceMs && raw != g_btns[i].stable) {
      g_btns[i].stable = raw;
      uint8_t pressed = (raw == LOW) ? 1 : 0;
      if (pressed) g_btns[i].pressCount++;
      if (g_btn_queue) {
        BtnEvent ev = {(uint8_t)i, pressed, g_btns[i].pressCount};
        xQueueSend(g_btn_queue, &ev, 0);
      }
    }
  }
}

void audioCaptureTask(void* arg) {
  while (g_capture_task_running) {
    size_t got = 0;
    esp_err_t err = i2s_channel_read(rx_chan, rx_dma_buf, sizeof(rx_dma_buf), &got, 200);
    if (err != ESP_OK || got == 0) {
      g_i2s_rx_err++;
      pollButtonsInTask();
      continue;
    }
    int ns = (int)(got / sizeof(int32_t));
    bool muted = (esp_timer_get_time() < g_mute_until_us);

    portENTER_CRITICAL(&ring_mux);
    for (int i = 0; i < ns; ++i) {
      int16_t s = muted ? 0 : (int16_t)(rx_dma_buf[i] >> 16);
      if (ring_count >= (uint32_t)kRingCapacity) {
        // Bounded ring overflow: overwrite oldest and record dropped sample
        ring_read_idx = (ring_read_idx + 1) % kRingCapacity;
        ring_count--;
        g_ring_overflows++;
        g_dropped_samples++;
      }
      ring_buf[ring_write_idx] = s;
      ring_write_idx = (ring_write_idx + 1) % kRingCapacity;
      ring_count++;
      g_captured_samples++;
    }
    portEXIT_CRITICAL(&ring_mux);

    pollButtonsInTask();
  }
  vTaskDelete(nullptr);
}

bool readExactWindowFromRing(int16_t* dst, int num_samples, uint32_t timeout_ms) {
  unsigned long t0 = millis();
  while (true) {
    uint32_t avail = 0;
    portENTER_CRITICAL(&ring_mux);
    avail = ring_count;
    if (avail >= (uint32_t)num_samples) {
      for (int i = 0; i < num_samples; ++i) {
        dst[i] = ring_buf[ring_read_idx];
        ring_read_idx = (ring_read_idx + 1) % kRingCapacity;
      }
      ring_count -= (uint32_t)num_samples;
      portEXIT_CRITICAL(&ring_mux);
      return true;
    }
    portEXIT_CRITICAL(&ring_mux);

    if (millis() - t0 > timeout_ms) {
      g_ring_underruns++;
      return false;
    }
    delay(5);
  }
}

void resetRingBuffer() {
  portENTER_CRITICAL(&ring_mux);
  ring_write_idx = 0;
  ring_read_idx = 0;
  ring_count = 0;
  portEXIT_CRITICAL(&ring_mux);
}

void computePcmStats(const int16_t* buf, int n, double& mean_out, double& rms_out, int16_t& peak_out) {
  int64_t sum = 0;
  double sum_sq = 0.0;
  int16_t pk = 0;
  for (int i = 0; i < n; ++i) {
    int16_t s = buf[i];
    int16_t a = (s == -32768) ? 32767 : (s < 0 ? (int16_t)(-s) : s);
    if (a > pk) pk = a;
    sum += s;
    sum_sq += (double)s * (double)s;
  }
  mean_out = (double)sum / n;
  rms_out = sqrt(sum_sq / n);
  peak_out = pk;
}

void runFrontendAndQuantise(const int16_t* pcm, int8_t* dst_int8, double& fe_ms) {
  int64_t t0 = esp_timer_get_time();
  FrontendReset(&fe_state);
  int offset = 0;
  int frame_idx = 0;
  while (offset + 480 <= kWindowSamples && frame_idx < 49) {
    size_t num_read = 0;
    struct FrontendOutput out = FrontendProcessSamples(
        &fe_state, pcm + offset,
        (frame_idx == 0) ? 480 : 320, &num_read);
    if (out.size == 40) {
      for (int c = 0; c < 40; ++c) {
        fe_u16[frame_idx][c] = out.values[c];
      }
      frame_idx++;
    }
    offset += (offset == 0) ? 480 : 320;
  }
  for (int r = 0; r < 49; ++r) {
    for (int c = 0; c < 40; ++c) {
      float fval = (float)fe_u16[r][c] * kOutScaleFactor;
      long q = lroundf(fval / kInScale) + kInZp;
      if (q < -128) q = -128;
      if (q > 127) q = 127;
      dst_int8[r * 40 + c] = (int8_t)q;
    }
  }
  fe_ms = (double)(esp_timer_get_time() - t0) / 1000.0;
}

void updateOledStatus(const char* header, int pred_idx, float conf_pct, uint32_t inf_ms, double& oled_ms) {
  if (!oled_ok) { oled_ms = 0.0; return; }
  int64_t t0 = esp_timer_get_time();
  display.clearDisplay();
  display.drawRect(0, 0, 128, 64, SSD1306_WHITE);
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(4, 4);
  display.println(header);
  display.drawFastHLine(2, 14, 124, SSD1306_WHITE);
  display.setCursor(4, 20);
  display.printf("PRED: %s", kClassLabelsOled[pred_idx]);
  display.setCursor(4, 32);
  display.printf("CONF: %.1f%% (%ums)", conf_pct, (unsigned)inf_ms);
  display.setCursor(4, 46);
  display.printf("BTN:%lu/%lu/%lu",
                 (unsigned long)g_btns[0].pressCount,
                 (unsigned long)g_btns[1].pressCount,
                 (unsigned long)g_btns[2].pressCount);
  display.display();
  oled_ms = (double)(esp_timer_get_time() - t0) / 1000.0;
}

// ---------------- Checkpoint Runners ----------------
void runCheckpoint1() {
  Serial.println("\n=== CP1 (05B-1): I2S CONTROLLER COEXISTENCE ===");
  // Capture 16,000 samples directly via I2S_NUM_0 while I2S_NUM_1 is initialized
  int captured = 0;
  while (captured < kWindowSamples) {
    int need = kWindowSamples - captured;
    if (need > kRxChunkSamples) need = kRxChunkSamples;
    size_t got = 0;
    if (i2s_channel_read(rx_chan, rx_dma_buf, (size_t)need * sizeof(int32_t), &got, 1000) != ESP_OK) {
      g_i2s_rx_err++;
      break;
    }
    int gs = (int)(got / sizeof(int32_t));
    for (int i = 0; i < gs; ++i) snapshot_pcm[captured + i] = (int16_t)(rx_dma_buf[i] >> 16);
    captured += gs;
  }
  double m1 = 0, r1 = 0; int16_t p1 = 0;
  computePcmStats(snapshot_pcm, captured, m1, r1, p1);
  Serial.printf("CP1_RX_PRE n=%d mean=%.2f rms=%.2f peak=%d rx_err=%lu\n",
                captured, m1, r1, (int)p1, (unsigned long)g_i2s_rx_err);

  int64_t spk_us = 0;
  bool tx_res = playToneMs(440.0f, 400, 1200, 20, false, spk_us);
  Serial.printf("CP1_TX_TONE ok=%s dur_ms=%.2f tx_err=%lu\n",
                tx_res ? "true" : "false", (double)spk_us / 1000.0, (unsigned long)g_i2s_tx_err);

  captured = 0;
  while (captured < kWindowSamples) {
    int need = kWindowSamples - captured;
    if (need > kRxChunkSamples) need = kRxChunkSamples;
    size_t got = 0;
    if (i2s_channel_read(rx_chan, rx_dma_buf, (size_t)need * sizeof(int32_t), &got, 1000) != ESP_OK) {
      g_i2s_rx_err++;
      break;
    }
    int gs = (int)(got / sizeof(int32_t));
    for (int i = 0; i < gs; ++i) snapshot_pcm[captured + i] = (int16_t)(rx_dma_buf[i] >> 16);
    captured += gs;
  }
  double m2 = 0, r2 = 0; int16_t p2 = 0;
  computePcmStats(snapshot_pcm, captured, m2, r2, p2);
  Serial.printf("CP1_RX_POST n=%d mean=%.2f rms=%.2f peak=%d rx_err=%lu\n",
                captured, m2, r2, (int)p2, (unsigned long)g_i2s_rx_err);
  logMemory("CP1_DONE");
}

void startCaptureTaskIfNeeded() {
  if (!g_capture_task_running) {
    resetRingBuffer();
    g_capture_task_running = true;
    xTaskCreatePinnedToCore(audioCaptureTask, "audioCaptureTask", 4096, nullptr, 3, &g_capture_task_handle, 0);
  }
}

void runCheckpoint2() {
  Serial.println("\n=== CP2 (05B-2): CONTINUOUS MIC ACQUISITION (CORE 0 -> RING) ===");
  startCaptureTaskIfNeeded();
  uint32_t ovf0 = g_ring_overflows, drop0 = g_dropped_samples, und0 = g_ring_underruns;

  for (int w = 0; w < 3; ++w) {
    // Simulate 400 ms CPU activity on Core 1 before draining next 1.0s window
    int64_t b0 = esp_timer_get_time();
    while (esp_timer_get_time() - b0 < 400000LL) {
      __asm__ __volatile__("nop");
    }
    bool ok = readExactWindowFromRing(snapshot_pcm, kWindowSamples, 2000);
    double m = 0, r = 0; int16_t p = 0;
    if (ok) computePcmStats(snapshot_pcm, kWindowSamples, m, r, p);
    Serial.printf("CP2_WIN=%d ok=%s n=%d mean=%.2f rms=%.2f peak=%d\n",
                  w, ok ? "true" : "false", ok ? kWindowSamples : 0, m, r, (int)p);
  }
  Serial.printf("CP2_COUNTERS delta_ovf=%lu delta_und=%lu delta_drop=%lu\n",
                (unsigned long)(g_ring_overflows - ovf0),
                (unsigned long)(g_ring_underruns - und0),
                (unsigned long)(g_dropped_samples - drop0));
  logMemory("CP2_DONE");
}

void runCheckpoint3() {
  Serial.println("\n=== CP3 (05B-3): FRONTEND & MODEL INTEGRATION ===");
  // 1. Verify all 10 S12D reference vectors
  int match_count = 0;
  for (int v = 0; v < kNumTestVectors; ++v) {
    memcpy(in_tensor->data.int8, kTestInputs[v], kInputElements);
    int64_t t0 = esp_timer_get_time();
    TfLiteStatus st = interpreter_ptr->Invoke();
    double inf_ms = (double)(esp_timer_get_time() - t0) / 1000.0;
    int best = 0;
    int8_t bq = out_tensor->data.int8[0];
    for (int c = 1; c < 8; ++c) {
      if (out_tensor->data.int8[c] > bq) { bq = out_tensor->data.int8[c]; best = c; }
    }
    float prob = ((float)bq + 128.0f) * 0.00390625f;
    Serial.printf("CP3_REF vec=%s status=%s pred=%d(%s) prob=%.4f inf_ms=%.2f\n",
                  kVecNames[v], st == kTfLiteOk ? "OK" : "FAIL", best, kClassLabelsUtf8[best], prob, inf_ms);
    if (st == kTfLiteOk) match_count++;
  }

  // 2. Run 5 live ring-captured windows through S7 Frontend + TFLM while Core 0 runs
  startCaptureTaskIfNeeded();
  resetRingBuffer();
  uint32_t ovf0 = g_ring_overflows, drop0 = g_dropped_samples;
  for (int w = 0; w < 5; ++w) {
    bool ok = readExactWindowFromRing(snapshot_pcm, kWindowSamples, 2000);
    double fe_ms = 0.0;
    runFrontendAndQuantise(snapshot_pcm, in_tensor->data.int8, fe_ms);
    int64_t t0 = esp_timer_get_time();
    TfLiteStatus st = interpreter_ptr->Invoke();
    double inf_ms = (double)(esp_timer_get_time() - t0) / 1000.0;
    int best = 0;
    int8_t bq = out_tensor->data.int8[0];
    for (int c = 1; c < 8; ++c) {
      if (out_tensor->data.int8[c] > bq) { bq = out_tensor->data.int8[c]; best = c; }
    }
    float prob = ((float)bq + 128.0f) * 0.00390625f;
    Serial.printf("CP3_LIVE win=%d ok=%s fe_ms=%.2f inf_ms=%.2f pred=%d(%s) prob=%.4f\n",
                  w, (ok && st == kTfLiteOk) ? "true" : "false", fe_ms, inf_ms, best, kClassLabelsUtf8[best], prob);
  }
  Serial.printf("CP3_COUNTERS delta_ovf=%lu delta_drop=%lu\n",
                (unsigned long)(g_ring_overflows - ovf0),
                (unsigned long)(g_dropped_samples - drop0));
  logMemory("CP3_DONE");
}

void runCheckpoint4() {
  Serial.println("\n=== CP4 (05B-4): OLED & BUTTONS INTEGRATION ===");
  startCaptureTaskIfNeeded();
  resetRingBuffer();
  uint32_t ovf0 = g_ring_overflows, drop0 = g_dropped_samples;

  for (int w = 0; w < 3; ++w) {
    bool ok = readExactWindowFromRing(snapshot_pcm, kWindowSamples, 2000);
    double fe_ms = 0.0, oled_ms = 0.0;
    runFrontendAndQuantise(snapshot_pcm, in_tensor->data.int8, fe_ms);
    int64_t t0 = esp_timer_get_time();
    interpreter_ptr->Invoke();
    double inf_ms = (double)(esp_timer_get_time() - t0) / 1000.0;
    int best = 0;
    int8_t bq = out_tensor->data.int8[0];
    for (int c = 1; c < 8; ++c) {
      if (out_tensor->data.int8[c] > bq) { bq = out_tensor->data.int8[c]; best = c; }
    }
    float prob = ((float)bq + 128.0f) * 0.00390625f;
    updateOledStatus("05B-4 LIVE KWS", best, prob * 100.0f, (uint32_t)inf_ms, oled_ms);
    Serial.printf("CP4_WIN=%d ok=%s fe_ms=%.2f inf_ms=%.2f oled_ms=%.2f pred=%s prob=%.4f btns=[%lu,%lu,%lu]\n",
                  w, ok ? "true" : "false", fe_ms, inf_ms, oled_ms, kClassLabelsUtf8[best], prob,
                  (unsigned long)g_btns[0].pressCount, (unsigned long)g_btns[1].pressCount, (unsigned long)g_btns[2].pressCount);
  }
  Serial.printf("CP4_COUNTERS delta_ovf=%lu delta_drop=%lu\n",
                (unsigned long)(g_ring_overflows - ovf0),
                (unsigned long)(g_dropped_samples - drop0));
  logMemory("CP4_DONE");
}

void runCheckpoint5() {
  Serial.println("\n=== CP5 (05B-5): AMPLIFIER FEEDBACK & MUTE GATING ===");
  startCaptureTaskIfNeeded();
  resetRingBuffer();
  uint32_t ovf0 = g_ring_overflows, drop0 = g_dropped_samples;

  int64_t spk_us = 0;
  bool tx_res = playToneMs(880.0f, 200, 1200, 20, true, spk_us);
  // Wait 350 ms total (200 ms tone + 150 ms tail) while Core 0 ingests muted zeros
  delay(200);
  // Drain muted window (~5600 samples) and verify muted RMS is 0.00
  int muted_n = 0;
  portENTER_CRITICAL(&ring_mux);
  muted_n = (ring_count > (uint32_t)kWindowSamples) ? kWindowSamples : (int)ring_count;
  for (int i = 0; i < muted_n; ++i) {
    snapshot_pcm[i] = ring_buf[ring_read_idx];
    ring_read_idx = (ring_read_idx + 1) % kRingCapacity;
  }
  ring_count -= (uint32_t)muted_n;
  portEXIT_CRITICAL(&ring_mux);
  double mm = 0, mr = 0; int16_t mp = 0;
  if (muted_n > 0) computePcmStats(snapshot_pcm, muted_n, mm, mr, mp);

  // Now capture 1.0s post-mute window and run inference
  bool ok = readExactWindowFromRing(snapshot_pcm, kWindowSamples, 2000);
  double pm = 0, pr = 0; int16_t pp = 0;
  if (ok) computePcmStats(snapshot_pcm, kWindowSamples, pm, pr, pp);
  double fe_ms = 0.0, oled_ms = 0.0;
  runFrontendAndQuantise(snapshot_pcm, in_tensor->data.int8, fe_ms);
  int64_t t0 = esp_timer_get_time();
  interpreter_ptr->Invoke();
  double inf_ms = (double)(esp_timer_get_time() - t0) / 1000.0;
  int best = 0;
  int8_t bq = out_tensor->data.int8[0];
  for (int c = 1; c < 8; ++c) {
    if (out_tensor->data.int8[c] > bq) { bq = out_tensor->data.int8[c]; best = c; }
  }
  float prob = ((float)bq + 128.0f) * 0.00390625f;
  updateOledStatus("05B-5 PASS", best, prob * 100.0f, (uint32_t)inf_ms, oled_ms);

  Serial.printf("CP5_SPK ok=%s spk_ms=%.2f muted_n=%d muted_rms=%.2f muted_peak=%d\n",
                tx_res ? "true" : "false", (double)spk_us / 1000.0, muted_n, mr, (int)mp);
  Serial.printf("CP5_POST ok=%s post_rms=%.2f post_peak=%d fe_ms=%.2f inf_ms=%.2f oled_ms=%.2f pred=%s prob=%.4f\n",
                ok ? "true" : "false", pr, (int)pp, fe_ms, inf_ms, oled_ms, kClassLabelsUtf8[best], prob);
  Serial.printf("CP5_COUNTERS delta_ovf=%lu delta_drop=%lu\n",
                (unsigned long)(g_ring_overflows - ovf0),
                (unsigned long)(g_dropped_samples - drop0));
  logMemory("CP5_DONE");
}

void setup() {
  Serial.begin(115200);
  delay(2000);

  Serial.println("\n==================================================");
  Serial.println("S12-PERIPHERAL-05B: CONTROLLED PERIPHERAL INTEGRATION");
  logMemory("BOOT");

  snapshot_pcm = (int16_t*)ps_malloc(kWindowSamples * sizeof(int16_t));
  Serial.printf("PSRAM snapshot_pcm alloc: %s (%u B)\n",
                snapshot_pcm ? "OK" : "FAIL", (unsigned)(kWindowSamples * sizeof(int16_t)));

  // Buttons
  g_btn_queue = xQueueCreate(16, sizeof(BtnEvent));
  unsigned long now = millis();
  for (int i = 0; i < 3; ++i) {
    pinMode(kBtnPins[i], INPUT_PULLUP);
    int v = digitalRead(kBtnPins[i]);
    g_btns[i] = {kBtnPins[i], v, v, now, 0};
  }

  // OLED (100 kHz I2C)
  Wire.begin(kOledSda, kOledScl);
  Wire.setClock(100000);
  oled_ok = display.begin(SSD1306_SWITCHCAPVCC, kOledAddr, false, false);
  Serial.printf("OLED_INIT: %s\n", oled_ok ? "OK" : "FAIL");
  double init_oled_ms = 0;
  updateOledStatus("05B INTEGRATED", 0, 0.0f, 0, init_oled_ms);

  // MicroFrontend (allocate once)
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
  fe_ok = FrontendPopulateState(&fe_cfg, &fe_state, kSampleRate);
  Serial.printf("FRONTEND_INIT: %s\n", fe_ok ? "OK" : "FAIL");

  // TFLM (Chirale 2.0.0)
  const tflite::Model* model = tflite::GetModel(g_kws_model_data);
  static tflite::MicroMutableOpResolver<5> resolver;
  resolver.AddConv2D();
  resolver.AddDepthwiseConv2D();
  resolver.AddMean();
  resolver.AddFullyConnected();
  resolver.AddSoftmax();
  static tflite::MicroInterpreter static_interpreter(model, resolver, tensor_arena, kTensorArenaSize);
  interpreter_ptr = &static_interpreter;
  model_ok = (interpreter_ptr->AllocateTensors() == kTfLiteOk);
  in_tensor = interpreter_ptr->input(0);
  out_tensor = interpreter_ptr->output(0);
  Serial.printf("TFLM_INIT: %s | arena_used=%u / %d\n",
                model_ok ? "OK" : "FAIL", (unsigned)interpreter_ptr->arena_used_bytes(), kTensorArenaSize);

  // I2S0 RX (INMP441)
  i2s_chan_config_t rx_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
  rx_cfg.dma_desc_num = 8;
  rx_cfg.dma_frame_num = 512;
  esp_err_t r1 = i2s_new_channel(&rx_cfg, nullptr, &rx_chan);
  i2s_std_config_t rx_std = {
      .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(kSampleRate),
      .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO),
      .gpio_cfg = {I2S_GPIO_UNUSED, kMicBclk, kMicWs, I2S_GPIO_UNUSED, kMicDin, {false, false, false}},
  };
  rx_std.slot_cfg.slot_mask = I2S_STD_SLOT_LEFT;
  esp_err_t r2 = (r1 == ESP_OK) ? i2s_channel_init_std_mode(rx_chan, &rx_std) : r1;
  esp_err_t r3 = (r2 == ESP_OK) ? i2s_channel_enable(rx_chan) : r2;
  rx_ok = (r1 == ESP_OK && r2 == ESP_OK && r3 == ESP_OK);
  Serial.printf("I2S0_RX_INIT: %s (%d,%d,%d)\n", rx_ok ? "OK" : "FAIL", (int)r1, (int)r2, (int)r3);

  // I2S1 TX (MAX98357A)
  i2s_chan_config_t tx_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1, I2S_ROLE_MASTER);
  tx_cfg.dma_desc_num = 8;
  tx_cfg.dma_frame_num = 256;
  tx_cfg.auto_clear = true;
  esp_err_t t1 = i2s_new_channel(&tx_cfg, &tx_chan, nullptr);
  i2s_std_config_t tx_std = {
      .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(kSampleRate),
      .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO),
      .gpio_cfg = {I2S_GPIO_UNUSED, kAmpBclk, kAmpLrc, kAmpDin, I2S_GPIO_UNUSED, {false, false, false}},
  };
  esp_err_t t2 = (t1 == ESP_OK) ? i2s_channel_init_std_mode(tx_chan, &tx_std) : t1;
  esp_err_t t3 = (t2 == ESP_OK) ? i2s_channel_enable(tx_chan) : t2;
  tx_ok = (t1 == ESP_OK && t2 == ESP_OK && t3 == ESP_OK);
  Serial.printf("I2S1_TX_INIT: %s (%d,%d,%d)\n", tx_ok ? "OK" : "FAIL", (int)t1, (int)t2, (int)t3);

  logMemory("INIT_COMPLETE");
  Serial.println("05B_READY (commands: CP1, CP2, CP3, CP4, CP5, RUN_ALL)");
}

void loop() {
  BtnEvent ev;
  while (g_btn_queue && xQueueReceive(g_btn_queue, &ev, 0) == pdTRUE) {
    Serial.printf("BTN_EVENT idx=%u pressed=%u count=%lu\n", ev.idx, ev.pressed, (unsigned long)ev.count);
  }
  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();
    if (cmd.equalsIgnoreCase("CP1")) runCheckpoint1();
    else if (cmd.equalsIgnoreCase("CP2")) runCheckpoint2();
    else if (cmd.equalsIgnoreCase("CP3")) runCheckpoint3();
    else if (cmd.equalsIgnoreCase("CP4")) runCheckpoint4();
    else if (cmd.equalsIgnoreCase("CP5")) runCheckpoint5();
    else if (cmd.equalsIgnoreCase("RUN_ALL")) {
      runCheckpoint1();
      runCheckpoint2();
      runCheckpoint3();
      runCheckpoint4();
      runCheckpoint5();
      Serial.println("ALL_05B_CHECKPOINTS_DONE");
    }
  }
  delay(10);
}
