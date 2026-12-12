#include <Arduino.h>
#include <math.h>
#include <Wire.h>
#include <driver/i2s_std.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

constexpr gpio_num_t kMicBclk = GPIO_NUM_4;
constexpr gpio_num_t kMicWs   = GPIO_NUM_5;
constexpr gpio_num_t kMicDin  = GPIO_NUM_6;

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

void showOled(const char* title, const char* line2, const char* line3) {
  if (!oledOk) return;
  display.clearDisplay();
  display.drawRect(0, 0, 128, 64, SSD1306_WHITE);
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(4, 6);
  display.println(title);
  display.drawFastHLine(2, 16, 124, SSD1306_WHITE);
  display.setCursor(4, 24);
  display.println(line2);
  display.setCursor(4, 38);
  display.println(line3);
  display.display();
}

void captureAndReport(const char* condLabel, int numWins) {
  // Flush stale DMA
  size_t br = 0;
  for (int k = 0; k < 4; ++k) {
    i2s_channel_read(rx_chan, dma_buf, sizeof(dma_buf), &br, 1000);
  }

  for (int w = 0; w < numWins; ++w) {
    int captured = 0;
    int errs = 0;
    while (captured < kNumSamples) {
      int need = kNumSamples - captured;
      if (need > kChunkSamples) need = kChunkSamples;
      size_t got = 0;
      if (i2s_channel_read(rx_chan, dma_buf, (size_t)need * sizeof(int32_t), &got, 1000) != ESP_OK) {
        errs++;
        break;
      }
      int gs = (int)(got / sizeof(int32_t));
      for (int i = 0; i < gs; ++i) {
        pcm_buf[captured + i] = (int16_t)(dma_buf[i] >> 16);
      }
      captured += gs;
    }

    int16_t smin = 32767, smax = -32768, peak_abs = 0;
    int64_t sum = 0;
    double sum_sq = 0.0;
    int zeros = 0, clipped = 0;

    for (int i = 0; i < captured; ++i) {
      int16_t s = pcm_buf[i];
      if (s < smin) smin = s;
      if (s > smax) smax = s;
      int16_t a = (s == -32768) ? 32767 : (s < 0 ? (int16_t)(-s) : s);
      if (a > peak_abs) peak_abs = a;
      if (s == 0) zeros++;
      if (s == 32767 || s == -32768) clipped++;
      sum += s;
      sum_sq += (double)s * (double)s;
    }
    double mean = (double)sum / captured;
    double rms = sqrt(sum_sq / captured);
    double zero_pct = 100.0 * zeros / captured;
    double clip_pct = 100.0 * clipped / captured;

    Serial.printf("COND %s WIN=%d n=%d min=%d max=%d mean=%.2f rms=%.2f peak=%d zero_pct=%.2f clip_pct=%.2f errs=%d\n",
                  condLabel, w, captured, (int)smin, (int)smax, mean, rms, (int)peak_abs, zero_pct, clip_pct, errs);
  }

  // Dump the last captured 1.0s window for this condition
  Serial.printf("WAV_START %s %d\n", condLabel, kNumSamples);
  for (int i = 0; i < kNumSamples; i += 32) {
    for (int j = 0; j < 32; ++j) {
      Serial.printf("%d%s", (int)pcm_buf[i + j], (j < 31) ? "," : "\n");
    }
  }
  Serial.printf("WAV_END %s\n", condLabel);
}

void setup() {
  Serial.begin(115200);
  delay(2000);

  Wire.begin(kOledSda, kOledScl);
  Wire.setClock(100000);
  if (display.begin(SSD1306_SWITCHCAPVCC, kOledAddr, false, false)) {
    oledOk = true;
    showOled("S12-PERIPH-02A", "READY ON COM8", "Waiting CMD...");
  }

  i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
  chan_cfg.dma_desc_num = 8;
  chan_cfg.dma_frame_num = 512;
  i2s_new_channel(&chan_cfg, nullptr, &rx_chan);

  i2s_std_config_t std_cfg = {
      .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(kSampleRate),
      .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO),
      .gpio_cfg = {
          .mclk = I2S_GPIO_UNUSED,
          .bclk = kMicBclk,
          .ws = kMicWs,
          .dout = I2S_GPIO_UNUSED,
          .din = kMicDin,
          .invert_flags = { false, false, false },
      },
  };
  std_cfg.slot_cfg.slot_mask = I2S_STD_SLOT_LEFT;
  i2s_channel_init_std_mode(rx_chan, &std_cfg);
  i2s_channel_enable(rx_chan);

  Serial.println("READY_FOR_CONTROLLED_TEST");
}

void loop() {
  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();
    if (cmd.startsWith("CAP ")) {
      String label = cmd.substring(4);
      label.trim();
      showOled("CAPTURING...", label.c_str(), "Speak / Quiet now");
      captureAndReport(label.c_str(), 3);
      showOled("S12-PERIPH-02A", "DONE:", label.c_str());
    }
  }
  delay(20);
}
