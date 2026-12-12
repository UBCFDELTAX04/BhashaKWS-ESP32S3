#include <Arduino.h>
#include <math.h>
#include <Wire.h>
#include <driver/i2s_std.h>
#include <esp_heap_caps.h>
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

constexpr gpio_num_t kMicBclk = GPIO_NUM_4;
constexpr gpio_num_t kMicWs   = GPIO_NUM_5;
constexpr gpio_num_t kMicDin  = GPIO_NUM_6;
constexpr int kOledSda = 8;
constexpr int kOledScl = 9;
constexpr uint8_t kOledAddr = 0x3C;

constexpr int kSampleRate = 16000;
constexpr int kWindowSamples = 16000;
constexpr int kRxChunkSamples = 512;
constexpr int kTensorArenaSize = 128 * 1024;
alignas(16) static uint8_t tensor_arena[kTensorArenaSize];

constexpr float kOutScaleFactor = 0.0390625f;
constexpr float kInScale = 0.10248162f;
constexpr int kInZp = -128;

const char* kClassLabelsUtf8[8] = {
    "_silence_", "_unknown_", "stop", "no", "go", "बंद", "नहीं", "शुरू"
};

static i2s_chan_handle_t rx_chan = nullptr;
Adafruit_SSD1306 display(128, 64, &Wire, -1);
static bool oled_ok = false;

static struct FrontendConfig fe_cfg;
static struct FrontendState fe_state;
static tflite::MicroInterpreter* interpreter_ptr = nullptr;
static TfLiteTensor* in_tensor = nullptr;
static TfLiteTensor* out_tensor = nullptr;

static int32_t rx_dma_buf[kRxChunkSamples];
static int16_t* pcm_buf = nullptr;
static uint16_t fe_u16[49][40];

void showOled(const char* l1, const char* l2, const char* l3) {
  if (!oled_ok) return;
  display.clearDisplay();
  display.drawRect(0, 0, 128, 64, SSD1306_WHITE);
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(4, 6);
  display.println(l1);
  display.drawFastHLine(2, 16, 124, SSD1306_WHITE);
  display.setCursor(4, 24);
  display.println(l2);
  display.setCursor(4, 40);
  display.println(l3);
  display.display();
}

void flushI2s() {
  size_t got = 0;
  for (int i = 0; i < 8; ++i) {
    i2s_channel_read(rx_chan, rx_dma_buf, sizeof(rx_dma_buf), &got, 100);
  }
}

void capture1s(int16_t* dst) {
  int captured = 0;
  while (captured < kWindowSamples) {
    int need = kWindowSamples - captured;
    if (need > kRxChunkSamples) need = kRxChunkSamples;
    size_t got = 0;
    if (i2s_channel_read(rx_chan, rx_dma_buf, (size_t)need * sizeof(int32_t), &got, 1000) != ESP_OK) {
      break;
    }
    int gs = (int)(got / sizeof(int32_t));
    for (int i = 0; i < gs; ++i) {
      dst[captured + i] = (int16_t)(rx_dma_buf[i] >> 16);
    }
    captured += gs;
  }
}

void runE2EFrontendAndDump(const char* tag, int rep, const int16_t* pcm) {
  // 1. Audio stats (float64)
  int16_t smin = 32767, smax = -32768, peak = 0;
  int zeros = 0, clipped = 0;
  int64_t sum = 0;
  double sum_sq = 0.0;
  for (int i = 0; i < kWindowSamples; ++i) {
    int16_t s = pcm[i];
    if (s < smin) smin = s;
    if (s > smax) smax = s;
    int16_t a = (s == -32768) ? 32767 : (s < 0 ? (int16_t)(-s) : s);
    if (a > peak) peak = a;
    if (s == 0) zeros++;
    if (s == 32767 || s == -32768) clipped++;
    sum += s;
    sum_sq += (double)s * (double)s;
  }
  double mean = (double)sum / kWindowSamples;
  double rms = sqrt(sum_sq / kWindowSamples);
  double ac_sum_sq = 0.0;
  for (int i = 0; i < kWindowSamples; ++i) {
    double d = (double)pcm[i] - mean;
    ac_sum_sq += d * d;
  }
  double ac_rms = sqrt(ac_sum_sq / kWindowSamples);

  // 2. Exact E2E Frontend (same call pattern as s12_peripheral_06_e2e.ino)
  int64_t t_fe0 = esp_timer_get_time();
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
      in_tensor->data.int8[r * 40 + c] = (int8_t)q;
    }
  }
  double fe_ms = (double)(esp_timer_get_time() - t_fe0) / 1000.0;

  // 3. Model Inference
  int64_t t_inf0 = esp_timer_get_time();
  interpreter_ptr->Invoke();
  double inf_ms = (double)(esp_timer_get_time() - t_inf0) / 1000.0;

  int8_t q[8];
  float p[8];
  int top1 = 0, top2 = 1;
  for (int c = 0; c < 8; ++c) {
    q[c] = out_tensor->data.int8[c];
    p[c] = ((float)q[c] + 128.0f) * 0.00390625f;
  }
  if (q[1] > q[0]) { top1 = 1; top2 = 0; }
  for (int c = 2; c < 8; ++c) {
    if (q[c] > q[top1]) { top2 = top1; top1 = c; }
    else if (q[c] > q[top2]) { top2 = c; }
  }
  float margin = p[top1] - p[top2];

  Serial.printf("SAMPLE_START tag=%s rep=%d\n", tag, rep);
  Serial.printf("AUDIO_STATS n=%d min=%d max=%d mean=%.4f rms=%.4f ac_rms=%.4f peak=%d zero_pct=%.4f clip_pct=%.4f\n",
                kWindowSamples, (int)smin, (int)smax, mean, rms, ac_rms, (int)peak,
                100.0 * zeros / kWindowSamples, 100.0 * clipped / kWindowSamples);
  Serial.printf("SCORES q=[%d,%d,%d,%d,%d,%d,%d,%d] p=[%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f,%.4f] top1=%d(%s) top2=%d(%s) margin=%.4f fe_ms=%.2f inf_ms=%.2f\n",
                (int)q[0], (int)q[1], (int)q[2], (int)q[3], (int)q[4], (int)q[5], (int)q[6], (int)q[7],
                p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7],
                top1, kClassLabelsUtf8[top1], top2, kClassLabelsUtf8[top2], margin, fe_ms, inf_ms);

  Serial.println("FE_U16_START");
  for (int r = 0; r < 49; ++r) {
    for (int c = 0; c < 40; ++c) {
      Serial.printf("%u%s", (unsigned)fe_u16[r][c], (c < 39) ? "," : "\n");
    }
  }
  Serial.println("FE_U16_END");

  Serial.println("WAV_START");
  for (int i = 0; i < kWindowSamples; i += 32) {
    for (int j = 0; j < 32; ++j) {
      Serial.printf("%d%s", (int)pcm[i + j], (j < 31) ? "," : "\n");
    }
  }
  Serial.println("WAV_END");
  Serial.printf("SAMPLE_END tag=%s rep=%d\n", tag, rep);
}

void setup() {
  Serial.begin(115200);
  delay(2000);

  pcm_buf = (int16_t*)ps_malloc(kWindowSamples * sizeof(int16_t));

  Wire.begin(kOledSda, kOledScl);
  Wire.setClock(100000);
  oled_ok = display.begin(SSD1306_SWITCHCAPVCC, kOledAddr, false, false);
  showOled("06A DIAG READY", "Waiting command", "on COM8...");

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
  FrontendPopulateState(&fe_cfg, &fe_state, kSampleRate);

  const tflite::Model* model = tflite::GetModel(g_kws_model_data);
  static tflite::MicroMutableOpResolver<5> resolver;
  resolver.AddConv2D();
  resolver.AddDepthwiseConv2D();
  resolver.AddMean();
  resolver.AddFullyConnected();
  resolver.AddSoftmax();
  static tflite::MicroInterpreter static_interpreter(model, resolver, tensor_arena, kTensorArenaSize);
  interpreter_ptr = &static_interpreter;
  interpreter_ptr->AllocateTensors();
  in_tensor = interpreter_ptr->input(0);
  out_tensor = interpreter_ptr->output(0);

  i2s_chan_config_t rx_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
  rx_cfg.dma_desc_num = 8;
  rx_cfg.dma_frame_num = 512;
  i2s_new_channel(&rx_cfg, nullptr, &rx_chan);
  i2s_std_config_t rx_std = {
      .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(kSampleRate),
      .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO),
      .gpio_cfg = {I2S_GPIO_UNUSED, kMicBclk, kMicWs, I2S_GPIO_UNUSED, kMicDin, {false, false, false}},
  };
  rx_std.slot_cfg.slot_mask = I2S_STD_SLOT_LEFT;
  i2s_channel_init_std_mode(rx_chan, &rx_std);
  i2s_channel_enable(rx_chan);

  Serial.println("06A_DIAG_READY (BATCH <tag> <n> | CAP <tag>)");
}

void loop() {
  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();
    if (cmd.startsWith("BATCH ")) {
      int sp = cmd.indexOf(' ', 6);
      String tag = (sp > 6) ? cmd.substring(6, sp) : cmd.substring(6);
      int n = (sp > 6) ? cmd.substring(sp + 1).toInt() : 5;
      tag.trim();
      if (n < 1) n = 1;
      for (int r = 1; r <= n; ++r) {
        char l2[32], l3[32];
        snprintf(l2, sizeof(l2), "SAY: %s (%d/%d)", tag.c_str(), r, n);
        snprintf(l3, sizeof(l3), "Get ready...");
        showOled("06A CAPTURE", l2, l3);
        delay(600);
        showOled("06A CAPTURE", l2, "RECORDING (1.0s)!");
        flushI2s();
        capture1s(pcm_buf);
        showOled("06A CAPTURE", l2, "Dumping data...");
        runE2EFrontendAndDump(tag.c_str(), r, pcm_buf);
      }
      showOled("06A DIAG READY", "Batch done:", tag.c_str());
      Serial.printf("BATCH_DONE tag=%s n=%d\n", tag.c_str(), n);
    } else if (cmd.startsWith("CAP ")) {
      String tag = cmd.substring(4);
      tag.trim();
      showOled("06A CAPTURE", tag.c_str(), "RECORDING (1.0s)!");
      flushI2s();
      capture1s(pcm_buf);
      runE2EFrontendAndDump(tag.c_str(), 1, pcm_buf);
      showOled("06A DIAG READY", "Captured:", tag.c_str());
    }
  }
  delay(10);
}
