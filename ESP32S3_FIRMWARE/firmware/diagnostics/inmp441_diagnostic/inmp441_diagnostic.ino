#include <Arduino.h>
#include <math.h>
#include <Wire.h>
#include <driver/i2s_std.h>
#include <esp_timer.h>
#include <esp_heap_caps.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

// Verified INMP441 pins (L/R -> GND = Left channel)
constexpr gpio_num_t kMicBclk = GPIO_NUM_4;
constexpr gpio_num_t kMicWs   = GPIO_NUM_5;
constexpr gpio_num_t kMicDin  = GPIO_NUM_6;

// Verified SSD1306 OLED pins
constexpr int kOledSda = 8;
constexpr int kOledScl = 9;
constexpr uint8_t kOledAddr = 0x3C;

constexpr int kSampleRate = 16000;
constexpr int kNumSamples = 16000;
constexpr int kChunkSamples = 512;

Adafruit_SSD1306 display(128, 64, &Wire, -1);
bool oledOk = false;
i2s_chan_handle_t rx_chan = nullptr;

static int32_t dma_buf[kChunkSamples];
static int16_t pcm_buf[kNumSamples];

void updateOled(int winIdx, double rms, int16_t peakAbs, bool micOk) {
  if (!oledOk) return;
  display.clearDisplay();
  display.drawRect(0, 0, 128, 64, SSD1306_WHITE);
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(4, 4);
  display.printf("INMP441 TEST #%d", winIdx);
  display.drawFastHLine(2, 14, 124, SSD1306_WHITE);
  display.setCursor(4, 20);
  display.printf("RMS : %.1f", rms);
  display.setCursor(4, 32);
  display.printf("PEAK: %d", (int)peakAbs);
  display.setCursor(4, 46);
  display.println(micOk ? "MIC: PASS" : "MIC: CHECK");
  display.display();
}

void setup() {
  Serial.begin(115200);
  delay(2500);

  Serial.println("\n=== S12-PERIPHERAL-02: INMP441 I2S MICROPHONE DIAGNOSTIC ===");
  Serial.println("Driver: ESP-IDF driver/i2s_std.h (Arduino ESP32 3.3.12)");
  Serial.printf("Pins: BCLK=GPIO%d, WS=GPIO%d, DIN=GPIO%d, L/R=GND (Left slot)\n",
                (int)kMicBclk, (int)kMicWs, (int)kMicDin);

  Wire.begin(kOledSda, kOledScl);
  Wire.setClock(100000);
  if (display.begin(SSD1306_SWITCHCAPVCC, kOledAddr, false, false)) {
    oledOk = true;
    Serial.println("OLED (0x3C): OK");
  } else {
    Serial.println("OLED (0x3C): NOT FOUND");
  }

  i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
  chan_cfg.dma_desc_num = 8;
  chan_cfg.dma_frame_num = 512;
  esp_err_t err = i2s_new_channel(&chan_cfg, nullptr, &rx_chan);
  if (err != ESP_OK) {
    Serial.printf("ERROR: i2s_new_channel failed: %d\n", (int)err);
    return;
  }

  i2s_std_config_t std_cfg = {
      .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(kSampleRate),
      .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO),
      .gpio_cfg = {
          .mclk = I2S_GPIO_UNUSED,
          .bclk = kMicBclk,
          .ws = kMicWs,
          .dout = I2S_GPIO_UNUSED,
          .din = kMicDin,
          .invert_flags = { .mclk_inv = false, .bclk_inv = false, .ws_inv = false },
      },
  };
  std_cfg.slot_cfg.slot_mask = I2S_STD_SLOT_LEFT;

  err = i2s_channel_init_std_mode(rx_chan, &std_cfg);
  if (err != ESP_OK) {
    Serial.printf("ERROR: i2s_channel_init_std_mode failed: %d\n", (int)err);
    return;
  }
  err = i2s_channel_enable(rx_chan);
  if (err != ESP_OK) {
    Serial.printf("ERROR: i2s_channel_enable failed: %d\n", (int)err);
    return;
  }
  Serial.println("I2S_INIT: SUCCESS (16000 Hz, 32-bit slot -> >>16 signed PCM16, Left mono)");

  // Discard first 100 ms transient
  size_t bytes_read = 0;
  for (int k = 0; k < 4; ++k) {
    i2s_channel_read(rx_chan, dma_buf, sizeof(dma_buf), &bytes_read, 1000);
  }

  constexpr int kNumWindows = 30;
  for (int w = 0; w < kNumWindows; ++w) {
    int captured = 0;
    int i2s_errs = 0;
    int low8_nonzero = 0;
    int64_t t0 = esp_timer_get_time();

    while (captured < kNumSamples) {
      int need = kNumSamples - captured;
      if (need > kChunkSamples) need = kChunkSamples;
      size_t want_bytes = (size_t)need * sizeof(int32_t);
      size_t got_bytes = 0;
      esp_err_t rerr = i2s_channel_read(rx_chan, dma_buf, want_bytes, &got_bytes, 1000);
      if (rerr != ESP_OK) {
        i2s_errs++;
        break;
      }
      int got_samples = (int)(got_bytes / sizeof(int32_t));
      for (int i = 0; i < got_samples; ++i) {
        int32_t raw32 = dma_buf[i];
        if ((raw32 & 0xFF) != 0) low8_nonzero++;
        pcm_buf[captured + i] = (int16_t)(raw32 >> 16);
      }
      captured += got_samples;
    }
    int64_t dt_us = esp_timer_get_time() - t0;

    int16_t smin = 32767, smax = -32768;
    int64_t sum = 0;
    double sum_sq = 0.0;
    int zeros = 0, clipped = 0;
    int16_t peak_abs = 0;

    for (int i = 0; i < captured; ++i) {
      int16_t s = pcm_buf[i];
      if (s < smin) smin = s;
      if (s > smax) smax = s;
      int16_t a = (s < 0) ? (int16_t)(-s) : s;
      if (s == -32768) a = 32767;
      if (a > peak_abs) peak_abs = a;
      if (s == 0) zeros++;
      if (s == 32767 || s == -32768) clipped++;
      sum += s;
      sum_sq += (double)s * (double)s;
    }

    double mean = (captured > 0) ? (double)sum / captured : 0.0;
    double rms = (captured > 0) ? sqrt(sum_sq / captured) : 0.0;
    double zero_pct = (captured > 0) ? (100.0 * zeros / captured) : 100.0;
    double clip_pct = (captured > 0) ? (100.0 * clipped / captured) : 0.0;
    bool mic_ok = (captured == kNumSamples) && (i2s_errs == 0) && (zero_pct < 50.0) && (rms > 1.0);

    Serial.printf("WIN %02d n=%d sr=16000 min=%d max=%d mean=%.2f rms=%.2f peak=%d zero_pct=%.2f%% clip_pct=%.2f%% errs=%d dt_ms=%.1f heap=%u\n",
                  w, captured, (int)smin, (int)smax, mean, rms, (int)peak_abs,
                  zero_pct, clip_pct, i2s_errs, dt_us / 1000.0,
                  (unsigned)heap_caps_get_free_size(MALLOC_CAP_INTERNAL));

    updateOled(w + 1, rms, peak_abs, mic_ok);
  }

  // Dump final 1.0s PCM16 capture for WAV export & S7 frontend verification
  Serial.println("WAV_DUMP_START 16000");
  for (int i = 0; i < kNumSamples; i += 32) {
    for (int j = 0; j < 32; ++j) {
      Serial.printf("%d%s", (int)pcm_buf[i + j], (j < 31) ? "," : "\n");
    }
  }
  Serial.println("WAV_DUMP_END");
  Serial.println("=== S12-PERIPHERAL-02 COMPLETE ===");
}

void loop() {
  delay(1000);
}
