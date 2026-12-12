#include <Arduino.h>
#include <math.h>
#include <driver/i2s_std.h>
#include <esp_system.h>
#include "../../integrated/s12_peripheral_06_spk_fix/keyword_identified_audio.h"

constexpr gpio_num_t kAmpBclk = GPIO_NUM_15;
constexpr gpio_num_t kAmpLrc  = GPIO_NUM_16;
constexpr gpio_num_t kAmpDin  = GPIO_NUM_17;

constexpr int kSampleRate = 16000;
constexpr int kChunkFrames = 256;

static i2s_chan_handle_t tx_chan = nullptr;
static int16_t stereo_buf[kChunkFrames * 2];
static bool i2s_ok = false;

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

void runSilenceTest(int duration_ms) {
  uint32_t h0 = ESP.getFreeHeap();
  int total_frames = (kSampleRate * duration_ms) / 1000;
  memset(stereo_buf, 0, sizeof(stereo_buf));
  int sent = 0, errs = 0;
  while (sent < total_frames) {
    int n = total_frames - sent;
    if (n > kChunkFrames) n = kChunkFrames;
    size_t to_write = (size_t)n * 2 * sizeof(int16_t);
    size_t written = 0;
    if (i2s_channel_write(tx_chan, stereo_buf, to_write, &written, 1000) != ESP_OK || written != to_write) {
      errs++;
      break;
    }
    sent += n;
  }
  uint32_t h1 = ESP.getFreeHeap();
  Serial.printf("TEST SILENCE dur_ms=%d frames=%d samples_LR=%d err=%d heap_before=%u heap_after=%u rst=%s\n",
                duration_ms, sent, sent * 2, errs, h0, h1, resetReasonStr(esp_reset_reason()));
}

void runToneTest(const char* name, float freq_hz, int duration_ms, int16_t amp) {
  uint32_t h0 = ESP.getFreeHeap();
  int total_frames = (kSampleRate * duration_ms) / 1000;
  int fade_frames = (kSampleRate * 20) / 1000;
  double phase = 0.0;
  const double phase_inc = 2.0 * M_PI * (double)freq_hz / (double)kSampleRate;
  int sent = 0, errs = 0;
  int16_t max_sample = 0;

  while (sent < total_frames) {
    int n = total_frames - sent;
    if (n > kChunkFrames) n = kChunkFrames;
    for (int i = 0; i < n; ++i) {
      int idx = sent + i;
      float env = 1.0f;
      if (idx < fade_frames) env = (float)idx / (float)fade_frames;
      else if (idx >= total_frames - fade_frames) env = (float)(total_frames - 1 - idx) / (float)fade_frames;
      int16_t s = (int16_t)lround((double)amp * (double)env * sin(phase));
      if (abs(s) > max_sample) max_sample = abs(s);
      stereo_buf[2 * i] = s;      // Left slot
      stereo_buf[2 * i + 1] = s;  // Right slot
      phase += phase_inc;
      if (phase >= 2.0 * M_PI) phase -= 2.0 * M_PI;
    }
    size_t to_write = (size_t)n * 2 * sizeof(int16_t);
    size_t written = 0;
    if (i2s_channel_write(tx_chan, stereo_buf, to_write, &written, 1000) != ESP_OK || written != to_write) {
      errs++;
      break;
    }
    sent += n;
  }
  uint32_t h1 = ESP.getFreeHeap();
  Serial.printf("TEST %s freq=%.0fHz amp=%d max_out=%d frames=%d samples_LR=%d err=%d heap_before=%u heap_after=%u rst=%s\n",
                name, freq_hz, (int)amp, (int)max_sample, sent, sent * 2, errs, h0, h1, resetReasonStr(esp_reset_reason()));
}

void runClipTest(int16_t target_peak) {
  uint32_t h0 = ESP.getFreeHeap();
  float scale = (float)target_peak / 29000.0f;
  size_t sent = 0;
  int errs = 0;
  while (sent < kKeywordIdentifiedLen) {
    size_t n = kKeywordIdentifiedLen - sent;
    if (n > kChunkFrames) n = kChunkFrames;
    for (size_t i = 0; i < n; ++i) {
      int16_t s = (int16_t)lroundf((float)kKeywordIdentifiedPcm[sent + i] * scale);
      stereo_buf[2 * i] = s;
      stereo_buf[2 * i + 1] = s;
    }
    size_t to_write = n * 2 * sizeof(int16_t);
    size_t written = 0;
    if (i2s_channel_write(tx_chan, stereo_buf, to_write, &written, 1000) != ESP_OK || written != to_write) {
      errs++;
      break;
    }
    sent += n;
  }
  uint32_t h1 = ESP.getFreeHeap();
  Serial.printf("TEST AUDIO_CLIP target_peak=%d frames=%u samples_LR=%u err=%d heap_before=%u heap_after=%u rst=%s\n",
                (int)target_peak, (unsigned)sent, (unsigned)(sent * 2), errs, h0, h1, resetReasonStr(esp_reset_reason()));
}

void runAllTests() {
  if (!i2s_ok) {
    Serial.println("ERROR: I2S TX not initialized");
    return;
  }
  Serial.println("\n=== MAX98357A RERUN SEQUENCE START ===");
  runSilenceTest(300);
  runToneTest("TONE_440_LOW", 440.0f, 1000, 2500);
  runSilenceTest(400);
  runToneTest("TONE_880_LOW", 880.0f, 1000, 2500);
  runSilenceTest(400);
  runToneTest("TONE_1000_LOW", 1000.0f, 1000, 2500);
  runSilenceTest(400);
  runToneTest("TONE_440_MED", 440.0f, 1000, 5000);
  runSilenceTest(400);
  runClipTest(5000);
  runSilenceTest(400);
  Serial.printf("=== MAX98357A RERUN SEQUENCE DONE | min_free_heap=%u ===\n", ESP.getMinFreeHeap());
}

void setup() {
  Serial.begin(115200);
#if ARDUINO_USB_CDC_ON_BOOT
  Serial.setTxTimeoutMs(0);
#endif
  delay(1500);

  Serial.println("\n==========================================");
  Serial.println("S12-PERIPHERAL-03R: MAX98357A RE-DIAGNOSTIC");
  Serial.printf("Pins: BCLK=GPIO%d LRC=GPIO%d DIN=GPIO%d | 16kHz 16-bit Stereo Philips\n",
                (int)kAmpBclk, (int)kAmpLrc, (int)kAmpDin);

  i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1, I2S_ROLE_MASTER);
  chan_cfg.dma_desc_num = 8;
  chan_cfg.dma_frame_num = 256;
  chan_cfg.auto_clear = true;

  esp_err_t e1 = i2s_new_channel(&chan_cfg, &tx_chan, nullptr);
  i2s_std_config_t std_cfg = {
      .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(kSampleRate),
      .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO),
      .gpio_cfg = {
          .mclk = I2S_GPIO_UNUSED,
          .bclk = kAmpBclk,
          .ws   = kAmpLrc,
          .dout = kAmpDin,
          .din  = I2S_GPIO_UNUSED,
          .invert_flags = { false, false, false },
      },
  };
  esp_err_t e2 = (e1 == ESP_OK) ? i2s_channel_init_std_mode(tx_chan, &std_cfg) : e1;
  esp_err_t e3 = (e2 == ESP_OK) ? i2s_channel_enable(tx_chan) : e2;
  i2s_ok = (e1 == ESP_OK && e2 == ESP_OK && e3 == ESP_OK);

  i2s_chan_info_t info = {};
  if (i2s_ok) i2s_channel_get_info(tx_chan, &info);
  Serial.printf("I2S_INIT status=%s (e1=%d e2=%d e3=%d) | sclk=%lu bclk=%lu dma_bytes=%lu\n",
                i2s_ok ? "PASS" : "FAIL", (int)e1, (int)e2, (int)e3,
                (unsigned long)info.sclk_hz, (unsigned long)info.bclk_hz, (unsigned long)info.total_dma_buf_size);

  runAllTests();
  Serial.println("RERUN_READY (send RUN to replay)");
}

void loop() {
  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();
    if (cmd.equalsIgnoreCase("RUN")) runAllTests();
  }
  delay(20);
}
