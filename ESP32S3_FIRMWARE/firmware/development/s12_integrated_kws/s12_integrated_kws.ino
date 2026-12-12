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
#include "confirmation_audio.h"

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

// ---------------- Audio, Window & ML Constants ----------------
constexpr int kSampleRate = 16000;
constexpr int kWindowSamples = 16000;  // 1.0 s exact S7 window
constexpr int kHopSamples = 8000;      // 500 ms sliding hop (50% overlap)
constexpr int kRxChunkSamples = 512;
constexpr int kTxChunkFrames = 256;
constexpr int kRingCapacity = 24000;   // 1.5 s bounded ring buffer

constexpr int kTensorArenaSize = 128 * 1024;
alignas(16) static uint8_t tensor_arena[kTensorArenaSize];

constexpr float kOutScaleFactor = 0.0390625f;
constexpr float kInScale = 0.10248162f;
constexpr int kInZp = -128;

// Configurable recognition parameters
static float g_detect_threshold = 0.65f;
static uint32_t g_lockout_ms = 1500;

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
static int16_t* snapshot_pcm = nullptr;  // PSRAM (32,000 B)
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

// ---------------- Application & Lockout State ----------------
enum VolLevel { VOL_MUTE = 0, VOL_LOW = 1, VOL_MED = 2, VOL_HIGH = 3 };
const char* kVolNames[4] = {"MUTE", "LOW", "MED", "HIGH"};
const int16_t kVolAmps[4] = {0, 600, 1000, 1400};

enum OpMode { MODE_CONT = 0, MODE_TRIG = 1 };
const char* kModeNames[2] = {"CONT", "TRIG"};

static VolLevel g_vol = VOL_LOW;
static OpMode g_mode = MODE_CONT;
static bool g_oled_enabled = true;
static bool g_trig_requested = false;
static bool g_live_running = true;

static int g_last_detected_cls = -1;
static unsigned long g_lockout_until_ms = 0;

struct BtnInfo {
  int pin;
  int lastRaw;
  int stable;
  unsigned long lastChangeMs;
  uint32_t pressCount;
};
static BtnInfo g_btns[3];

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

void logTelemetry(const char* tag, double fe_ms, double inf_ms, double oled_ms, double spk_ms) {
  uint32_t free_int = heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
  uint32_t min_int  = heap_caps_get_minimum_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
  uint32_t free_dma = heap_caps_get_free_size(MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL);
  uint32_t free_ps  = ESP.getFreePsram();
  Serial.printf("TELEM tag=%s t_ms=%lu free_int=%u min_int=%u free_dma=%u free_psram=%u rx_err=%lu tx_err=%lu ovf=%lu und=%lu drop=%lu cap=%llu fe_ms=%.2f inf_ms=%.2f oled_ms=%.2f spk_ms=%.2f rst=%s\n",
                tag, (unsigned long)millis(), free_int, min_int, free_dma, free_ps,
                (unsigned long)g_i2s_rx_err, (unsigned long)g_i2s_tx_err,
                (unsigned long)g_ring_overflows, (unsigned long)g_ring_underruns,
                (unsigned long)g_dropped_samples, (unsigned long long)g_captured_samples,
                fe_ms, inf_ms, oled_ms, spk_ms, resetReasonStr(esp_reset_reason()));
}

void resetRingBuffer() {
  portENTER_CRITICAL(&ring_mux);
  ring_write_idx = 0;
  ring_read_idx = 0;
  ring_count = 0;
  portEXIT_CRITICAL(&ring_mux);
}

bool playPcmConfirmation(const int16_t* samples, size_t n_samples, int16_t max_amp, double& spk_ms) {
  if (!tx_ok || !samples || n_samples == 0 || g_vol == VOL_MUTE) {
    spk_ms = 0.0;
    return true;
  }
  int64_t t0 = esp_timer_get_time();
  int dur_ms = (int)((n_samples * 1000ULL) / kSampleRate);
  g_mute_until_us = t0 + (int64_t)(dur_ms + 150) * 1000LL;
  float scale = (float)max_amp / 32767.0f;

  size_t sent = 0;
  while (sent < n_samples) {
    size_t n = n_samples - sent;
    if (n > kTxChunkFrames) n = kTxChunkFrames;
    for (size_t i = 0; i < n; ++i) {
      int16_t s = (int16_t)lroundf((float)samples[sent + i] * scale);
      tx_stereo_buf[2 * i] = s;
      tx_stereo_buf[2 * i + 1] = s;
    }
    size_t to_write = n * 2 * sizeof(int16_t);
    size_t written = 0;
    esp_err_t err = i2s_channel_write(tx_chan, tx_stereo_buf, to_write, &written, 1000);
    if (err != ESP_OK || written != to_write) {
      g_i2s_tx_err++;
      spk_ms = (double)(esp_timer_get_time() - t0) / 1000.0;
      return false;
    }
    sent += n;
  }
  delay(150);
  resetRingBuffer();
  spk_ms = (double)(esp_timer_get_time() - t0) / 1000.0;
  return true;
}

bool playTestToneMs(float freq_hz, int duration_ms, int16_t amplitude, double& spk_ms) {
  if (!tx_ok || amplitude <= 0) { spk_ms = 0.0; return false; }
  int64_t t0 = esp_timer_get_time();
  g_mute_until_us = t0 + (int64_t)(duration_ms + 150) * 1000LL;
  int total_frames = (kSampleRate * duration_ms) / 1000;
  int fade_frames = (kSampleRate * 20) / 1000;
  double phase = 0.0;
  const double phase_inc = 2.0 * M_PI * (double)freq_hz / (double)kSampleRate;
  int sent = 0;
  while (sent < total_frames) {
    int n = total_frames - sent;
    if (n > kTxChunkFrames) n = kTxChunkFrames;
    for (int i = 0; i < n; ++i) {
      int idx = sent + i;
      float env = 1.0f;
      if (idx < fade_frames) env = (float)idx / (float)fade_frames;
      else if (idx >= total_frames - fade_frames) env = (float)(total_frames - 1 - idx) / (float)fade_frames;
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
      spk_ms = (double)(esp_timer_get_time() - t0) / 1000.0;
      return false;
    }
    sent += n;
  }
  delay(150);
  resetRingBuffer();
  spk_ms = (double)(esp_timer_get_time() - t0) / 1000.0;
  return true;
}

void audioCaptureTask(void* arg) {
  while (g_capture_task_running) {
    size_t got = 0;
    esp_err_t err = i2s_channel_read(rx_chan, rx_dma_buf, sizeof(rx_dma_buf), &got, 200);
    if (err != ESP_OK || got == 0) {
      g_i2s_rx_err++;
      continue;
    }
    int ns = (int)(got / sizeof(int32_t));
    bool muted = (esp_timer_get_time() < g_mute_until_us);

    portENTER_CRITICAL(&ring_mux);
    for (int i = 0; i < ns; ++i) {
      int16_t s = muted ? 0 : (int16_t)(rx_dma_buf[i] >> 16);
      if (ring_count >= (uint32_t)kRingCapacity) {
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
  }
  vTaskDelete(nullptr);
}

// Reads exact 1.0 s (16,000 samples) and advances read pointer by kHopSamples (8,000 = 500 ms sliding window)
bool readSlidingWindowFromRing(int16_t* dst, uint32_t timeout_ms) {
  unsigned long t0 = millis();
  while (true) {
    portENTER_CRITICAL(&ring_mux);
    if (ring_count >= (uint32_t)kWindowSamples) {
      for (int i = 0; i < kWindowSamples; ++i) {
        uint32_t idx = (ring_read_idx + (uint32_t)i) % kRingCapacity;
        dst[i] = ring_buf[idx];
      }
      ring_read_idx = (ring_read_idx + (uint32_t)kHopSamples) % kRingCapacity;
      ring_count -= (uint32_t)kHopSamples;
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
      for (int c = 0; c < 40; ++c) fe_u16[frame_idx][c] = out.values[c];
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

void updateOled(const char* state_str, int pred_idx, float conf_pct, double& oled_ms) {
  if (!oled_ok || !g_oled_enabled) { oled_ms = 0.0; return; }
  int64_t t0 = esp_timer_get_time();
  bool has_err = (g_i2s_rx_err > 0 || g_i2s_tx_err > 0 || !rx_ok || !tx_ok || !model_ok);
  display.clearDisplay();
  display.drawRect(0, 0, 128, 64, SSD1306_WHITE);
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(4, 4);
  display.println("ESP32-S3 TINY MLFM");
  display.drawFastHLine(2, 14, 124, SSD1306_WHITE);
  display.setCursor(4, 18);
  display.printf("KW: %s", kClassLabelsOled[pred_idx]);
  display.setCursor(4, 30);
  display.printf("CONF:%.1f%% %s", conf_pct, state_str);
  display.setCursor(4, 42);
  display.printf("M:%s V:%s%s", kModeNames[g_mode], kVolNames[g_vol], has_err ? " ERR" : "");
  display.setCursor(4, 53);
  display.printf("SPK:%s B:%lu/%lu/%lu",
                 ENABLE_SPOKEN_CONFIRMATION ? "ON" : "OFF",
                 (unsigned long)g_btns[0].pressCount,
                 (unsigned long)g_btns[1].pressCount,
                 (unsigned long)g_btns[2].pressCount);
  display.display();
  oled_ms = (double)(esp_timer_get_time() - t0) / 1000.0;
}

void pollButtons() {
  unsigned long now = millis();
  for (int i = 0; i < 3; ++i) {
    int raw = digitalRead(g_btns[i].pin);
    if (raw != g_btns[i].lastRaw) {
      g_btns[i].lastRaw = raw;
      g_btns[i].lastChangeMs = now;
    }
    if ((now - g_btns[i].lastChangeMs) >= kDebounceMs && raw != g_btns[i].stable) {
      g_btns[i].stable = raw;
      if (raw == LOW) {
        g_btns[i].pressCount++;
        if (i == 0) {
          g_vol = (VolLevel)(((int)g_vol + 1) % 4);
          Serial.printf("BTN GPIO10 VOLUME -> %s (amp=%d)\n", kVolNames[g_vol], (int)kVolAmps[g_vol]);
        } else if (i == 1) {
          g_mode = (OpMode)(((int)g_mode + 1) % 2);
          if (g_mode == MODE_TRIG) g_trig_requested = true;
          Serial.printf("BTN GPIO11 MODE -> %s\n", kModeNames[g_mode]);
        } else if (i == 2) {
          g_oled_enabled = !g_oled_enabled;
          if (oled_ok) {
            display.ssd1306_command(g_oled_enabled ? SSD1306_DISPLAYON : SSD1306_DISPLAYOFF);
          }
          Serial.printf("BTN GPIO12 OLED -> %s\n", g_oled_enabled ? "ON" : "OFF");
        }
        double om = 0;
        updateOled("BTN", 0, 0.0f, om);
      }
    }
  }
}

void runRefCheck() {
  Serial.println("\n=== S12 INTEGRATED: MODEL REFERENCE CHECK ===");
  int pass = 0;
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
    Serial.printf("REF_VEC name=%s status=%s pred=%d(%s) prob=%.4f inf_ms=%.2f\n",
                  kVecNames[v], st == kTfLiteOk ? "OK" : "FAIL", best, kClassLabelsUtf8[best], prob, inf_ms);
    if (st == kTfLiteOk) pass++;
  }
  Serial.printf("REF_CHECK_DONE pass=%d/%d\n", pass, kNumTestVectors);
  resetRingBuffer();
}

void setup() {
  Serial.begin(115200);
  delay(2000);

  Serial.println("\n==================================================");
  Serial.println("S12: INTEGRATED BILINGUAL TINYML KWS (ESP32-S3)");
  Serial.printf("Spoken confirmation module: %s\n",
                ENABLE_SPOKEN_CONFIRMATION ? "ENABLED" : "DISABLED (awaiting 6 prerecorded samples)");
  logTelemetry("BOOT", 0, 0, 0, 0);

  snapshot_pcm = (int16_t*)ps_malloc(kWindowSamples * sizeof(int16_t));
  Serial.printf("PSRAM snapshot_pcm: %s\n", snapshot_pcm ? "OK" : "FAIL");

  unsigned long now = millis();
  for (int i = 0; i < 3; ++i) {
    pinMode(kBtnPins[i], INPUT_PULLUP);
    int v = digitalRead(kBtnPins[i]);
    g_btns[i] = {kBtnPins[i], v, v, now, 0};
  }

  Wire.begin(kOledSda, kOledScl);
  Wire.setClock(100000);
  oled_ok = display.begin(SSD1306_SWITCHCAPVCC, kOledAddr, false, false);
  Serial.printf("OLED_INIT: %s\n", oled_ok ? "OK" : "FAIL");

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
  Serial.printf("TFLM_INIT: %s | arena_used=%u/%d | model_len=%u\n",
                model_ok ? "OK" : "FAIL", (unsigned)interpreter_ptr->arena_used_bytes(),
                kTensorArenaSize, (unsigned)g_kws_model_data_len);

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
  rx_ok = (r1 == ESP_OK && i2s_channel_init_std_mode(rx_chan, &rx_std) == ESP_OK && i2s_channel_enable(rx_chan) == ESP_OK);
  Serial.printf("I2S0_RX_INIT: %s\n", rx_ok ? "OK" : "FAIL");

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
  tx_ok = (t1 == ESP_OK && i2s_channel_init_std_mode(tx_chan, &tx_std) == ESP_OK && i2s_channel_enable(tx_chan) == ESP_OK);
  Serial.printf("I2S1_TX_INIT: %s\n", tx_ok ? "OK" : "FAIL");

  runRefCheck();

  g_capture_task_running = true;
  xTaskCreatePinnedToCore(audioCaptureTask, "audioCaptureTask", 4096, nullptr, 3, &g_capture_task_handle, 0);

  logTelemetry("READY", 0, 0, 0, 0);
  double om = 0;
  updateOled("READY", 0, 0.0f, om);
  Serial.println("S12_INTEGRATED_READY (commands: REF, TEST_SPK, PAUSE, LIVE)");
}

void loop() {
  pollButtons();

  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();
    if (cmd.equalsIgnoreCase("REF")) runRefCheck();
    else if (cmd.equalsIgnoreCase("TEST_SPK")) {
      double sm = 0;
      bool ok = playTestToneMs(880.0f, 200, kVolAmps[g_vol > 0 ? g_vol : VOL_LOW], sm);
      Serial.printf("TEST_SPK ok=%s spk_ms=%.2f tx_err=%lu\n", ok ? "true" : "false", sm, (unsigned long)g_i2s_tx_err);
    }
    else if (cmd.equalsIgnoreCase("PAUSE")) { g_live_running = false; Serial.println("LIVE_PAUSED"); }
    else if (cmd.equalsIgnoreCase("LIVE")) { resetRingBuffer(); g_live_running = true; Serial.println("LIVE_RESUMED"); }
  }

  if (!g_live_running) { delay(20); return; }
  if (g_mode == MODE_TRIG && !g_trig_requested) { delay(20); return; }
  g_trig_requested = false;

  if (!readSlidingWindowFromRing(snapshot_pcm, 1500)) { delay(10); return; }

  double fe_ms = 0, inf_ms = 0, oled_ms = 0, spk_ms = 0;
  runFrontendAndQuantise(snapshot_pcm, in_tensor->data.int8, fe_ms);

  int64_t t0 = esp_timer_get_time();
  interpreter_ptr->Invoke();
  inf_ms = (double)(esp_timer_get_time() - t0) / 1000.0;

  int best = 0;
  int8_t bq = out_tensor->data.int8[0];
  for (int c = 1; c < 8; ++c) {
    if (out_tensor->data.int8[c] > bq) { bq = out_tensor->data.int8[c]; best = c; }
  }
  float prob = ((float)bq + 128.0f) * 0.00390625f;

  unsigned long now_ms = millis();
  bool above_thr = (best >= 2 && prob >= g_detect_threshold);
  bool locked_out = (now_ms < g_lockout_until_ms) || (above_thr && best == g_last_detected_cls && now_ms < g_lockout_until_ms + 1000);
  bool accepted = above_thr && !locked_out;

  if (accepted) {
    g_last_detected_cls = best;
    g_lockout_until_ms = now_ms + g_lockout_ms;
    ConfirmationClip clip = getConfirmationClip(best);
    if (ENABLE_SPOKEN_CONFIRMATION && clip.samples && g_vol != VOL_MUTE) {
      updateOled("PLAY", best, prob * 100.0f, oled_ms);
      playPcmConfirmation(clip.samples, clip.num_samples, kVolAmps[g_vol], spk_ms);
    } else {
      updateOled("DET", best, prob * 100.0f, oled_ms);
    }
  } else {
    if (!above_thr && now_ms >= g_lockout_until_ms) {
      g_last_detected_cls = -1;
    }
    updateOled("LISTN", best, prob * 100.0f, oled_ms);
  }

  Serial.printf("TRIAL pred=%d(%s) conf=%.4f accepted=%d lockout=%d mode=%s vol=%s oled=%s\n",
                best, kClassLabelsUtf8[best], prob, accepted ? 1 : 0, locked_out ? 1 : 0,
                kModeNames[g_mode], kVolNames[g_vol], g_oled_enabled ? "ON" : "OFF");
  logTelemetry("LIVE_WIN", fe_ms, inf_ms, oled_ms, spk_ms);
}
