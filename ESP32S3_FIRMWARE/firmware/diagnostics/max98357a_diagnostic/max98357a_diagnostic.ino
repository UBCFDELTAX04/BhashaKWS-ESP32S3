#include <Arduino.h>
#include <math.h>
#include <driver/i2s_std.h>
#include <esp_system.h>

constexpr gpio_num_t kAmpBclk = GPIO_NUM_15;
constexpr gpio_num_t kAmpLrc  = GPIO_NUM_16;
constexpr gpio_num_t kAmpDin  = GPIO_NUM_17;

constexpr int kSampleRate = 16000;
constexpr int kChunkFrames = 256;  // 256 stereo frames = 512 int16 samples = 1024 bytes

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

bool playSilenceMs(int duration_ms, int& dma_errors) {
  int total_frames = (kSampleRate * duration_ms) / 1000;
  memset(stereo_buf, 0, sizeof(stereo_buf));
  int sent = 0;
  while (sent < total_frames) {
    int n = total_frames - sent;
    if (n > kChunkFrames) n = kChunkFrames;
    size_t to_write = (size_t)n * 2 * sizeof(int16_t);
    size_t written = 0;
    esp_err_t err = i2s_channel_write(tx_chan, stereo_buf, to_write, &written, 1000);
    if (err != ESP_OK || written != to_write) {
      dma_errors++;
      return false;
    }
    sent += n;
  }
  return true;
}

bool playToneMs(float freq_hz, int duration_ms, int16_t amplitude, int fade_ms, int& dma_errors) {
  int total_frames = (kSampleRate * duration_ms) / 1000;
  int fade_frames = (kSampleRate * fade_ms) / 1000;
  if (fade_frames * 2 > total_frames) fade_frames = total_frames / 2;

  double phase = 0.0;
  const double phase_inc = 2.0 * M_PI * (double)freq_hz / (double)kSampleRate;

  int sent = 0;
  while (sent < total_frames) {
    int n = total_frames - sent;
    if (n > kChunkFrames) n = kChunkFrames;
    for (int i = 0; i < n; ++i) {
      int idx = sent + i;
      float env = 1.0f;
      if (fade_frames > 0) {
        if (idx < fade_frames) {
          env = (float)idx / (float)fade_frames;
        } else if (idx >= total_frames - fade_frames) {
          env = (float)(total_frames - 1 - idx) / (float)fade_frames;
        }
      }
      int16_t s = (int16_t)lround((double)amplitude * (double)env * sin(phase));
      stereo_buf[2 * i]     = s;  // Left
      stereo_buf[2 * i + 1] = s;  // Right
      phase += phase_inc;
      if (phase >= 2.0 * M_PI) phase -= 2.0 * M_PI;
    }

    size_t to_write = (size_t)n * 2 * sizeof(int16_t);
    size_t written = 0;
    esp_err_t err = i2s_channel_write(tx_chan, stereo_buf, to_write, &written, 1000);
    if (err != ESP_OK || written != to_write) {
      dma_errors++;
      return false;
    }
    sent += n;
  }
  return true;
}

void runDiagnosticSequence() {
  if (!i2s_ok) {
    Serial.println("ERROR: I2S TX not initialized");
    return;
  }

  uint32_t heap_before = ESP.getFreeHeap();
  uint32_t min_heap_before = ESP.getMinFreeHeap();
  int dma_errors = 0;

  Serial.printf("SEQ_START heap_before=%u min_heap_before=%u\n", heap_before, min_heap_before);
  playSilenceMs(100, dma_errors);

  Serial.println("STEP 1: 440 Hz sine, 1000 ms, amp=1500 (~4.6% FS)");
  playToneMs(440.0f, 1000, 1500, 20, dma_errors);
  Serial.println("STEP 2: Silence, 500 ms");
  playSilenceMs(500, dma_errors);

  Serial.println("STEP 3: 880 Hz sine, 1000 ms, amp=1500 (~4.6% FS)");
  playToneMs(880.0f, 1000, 1500, 20, dma_errors);
  Serial.println("STEP 4: Silence, 500 ms");
  playSilenceMs(500, dma_errors);

  Serial.println("STEP 5: 1000 Hz sine, 1000 ms, amp=1500 (~4.6% FS)");
  playToneMs(1000.0f, 1000, 1500, 20, dma_errors);
  Serial.println("STEP 6: Silence, 500 ms");
  playSilenceMs(500, dma_errors);

  Serial.println("STEP 7A: 440 Hz sine, 800 ms, amp=800 (~2.4% FS)");
  playToneMs(440.0f, 800, 800, 20, dma_errors);
  playSilenceMs(400, dma_errors);

  Serial.println("STEP 7B: 440 Hz sine, 800 ms, amp=1600 (~4.9% FS)");
  playToneMs(440.0f, 800, 1600, 20, dma_errors);
  playSilenceMs(400, dma_errors);

  Serial.println("STEP 7C: 440 Hz sine, 800 ms, amp=2800 (~8.5% FS)");
  playToneMs(440.0f, 800, 2800, 20, dma_errors);
  playSilenceMs(500, dma_errors);

  uint32_t heap_after = ESP.getFreeHeap();
  uint32_t min_heap_after = ESP.getMinFreeHeap();
  Serial.printf("SEQ_DONE dma_errors=%d heap_before=%u heap_after=%u min_heap_after=%u reset_reason=%s\n",
                dma_errors, heap_before, heap_after, min_heap_after, resetReasonStr(esp_reset_reason()));
}

void setup() {
  Serial.begin(115200);
  delay(2000);

  Serial.println("==========================================");
  Serial.println("S12-PERIPHERAL-03: MAX98357A I2S DIAGNOSTIC");
  Serial.printf("reset_reason=%s free_heap_boot=%u\n",
                resetReasonStr(esp_reset_reason()), ESP.getFreeHeap());
  Serial.printf("pins: BCLK=%d LRC=%d DIN=%d | rate=%d Hz | 16-bit Stereo (L+R)\n",
                (int)kAmpBclk, (int)kAmpLrc, (int)kAmpDin, kSampleRate);

  i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1, I2S_ROLE_MASTER);
  chan_cfg.dma_desc_num = 8;
  chan_cfg.dma_frame_num = 256;
  chan_cfg.auto_clear = true;

  esp_err_t err1 = i2s_new_channel(&chan_cfg, &tx_chan, nullptr);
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
  esp_err_t err2 = (err1 == ESP_OK) ? i2s_channel_init_std_mode(tx_chan, &std_cfg) : err1;
  esp_err_t err3 = (err2 == ESP_OK) ? i2s_channel_enable(tx_chan) : err2;

  i2s_ok = (err1 == ESP_OK && err2 == ESP_OK && err3 == ESP_OK);
  Serial.printf("I2S_INIT new=%d std_init=%d enable=%d status=%s free_heap_post_init=%u\n",
                (int)err1, (int)err2, (int)err3, i2s_ok ? "PASS" : "FAIL", ESP.getFreeHeap());
  Serial.println("MAX98357A_DIAG_READY (auto-running once in 1s; send RUN to replay)");
  delay(1000);
  runDiagnosticSequence();
}

void loop() {
  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();
    if (cmd.equalsIgnoreCase("RUN")) {
      runDiagnosticSequence();
    }
  }
  delay(20);
}
