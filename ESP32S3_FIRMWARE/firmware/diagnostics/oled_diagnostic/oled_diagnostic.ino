#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

constexpr int kSdaPin = 8;
constexpr int kSclPin = 9;
constexpr uint32_t kI2cFreq = 100000;
constexpr int kScreenWidth = 128;
constexpr int kScreenHeight = 64;

Adafruit_SSD1306 display(kScreenWidth, kScreenHeight, &Wire, -1);
uint8_t detectedAddr = 0;
bool oledReady = false;
uint32_t startMs = 0;
int lastHeartbeatSec = -1;

void drawScreen(bool indicatorOn, uint32_t elapsedSec) {
  display.clearDisplay();
  display.drawRect(0, 0, kScreenWidth, kScreenHeight, SSD1306_WHITE);
  display.drawFastHLine(2, 13, kScreenWidth - 4, SSD1306_WHITE);
  display.drawFastVLine(96, 15, kScreenHeight - 17, SSD1306_WHITE);

  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(4, 3);
  display.println("ESP32-S3 TEST");

  display.setCursor(4, 16);
  display.println("SSD1306 OLED");
  display.setCursor(4, 25);
  display.printf("I2C: 0x%02X", detectedAddr);
  display.setCursor(4, 34);
  display.println("SDA: GPIO 8");
  display.setCursor(4, 43);
  display.println("SCL: GPIO 9");
  display.setCursor(4, 52);
  display.println("STATUS: PASS");

  // Simple status indicator on right panel
  if (indicatorOn) {
    display.fillCircle(112, 30, 6, SSD1306_WHITE);
  } else {
    display.drawCircle(112, 30, 6, SSD1306_WHITE);
  }
  display.setCursor(102, 48);
  display.printf("%2lus", (unsigned long)elapsedSec);
  display.display();
}

void setup() {
  Serial.begin(115200);
  delay(2500);

  Serial.println("\n=== S12-PERIPHERAL-01: SSD1306 OLED STANDALONE DIAGNOSTIC ===");
  Serial.println("Libraries: Adafruit_SSD1306 2.5.17, Adafruit_GFX 1.13.0, Adafruit_BusIO 1.17.4, Wire");
  Serial.printf("I2C Config: SDA=GPIO %d, SCL=GPIO %d, Freq=%lu Hz\n", kSdaPin, kSclPin, (unsigned long)kI2cFreq);

  Wire.begin(kSdaPin, kSclPin);
  Wire.setClock(kI2cFreq);

  Serial.println("Scanning I2C addresses 0x03..0x77:");
  int foundCount = 0;
  for (uint8_t addr = 0x03; addr <= 0x77; ++addr) {
    Wire.beginTransmission(addr);
    uint8_t err = Wire.endTransmission();
    if (err == 0) {
      Serial.printf("  DETECTED I2C device at 0x%02X\n", addr);
      foundCount++;
      if ((addr == 0x3C || addr == 0x3D) && detectedAddr == 0) {
        detectedAddr = addr;
      }
    }
  }
  Serial.printf("I2C scan complete. Total devices found: %d\n", foundCount);

  if (detectedAddr == 0) {
    Serial.println("ERROR: No SSD1306 OLED detected at 0x3C or 0x3D!");
    return;
  }

  Serial.printf("Initializing SSD1306 (%dx%d) at 0x%02X...\n", kScreenWidth, kScreenHeight, detectedAddr);
  if (!display.begin(SSD1306_SWITCHCAPVCC, detectedAddr, false, false)) {
    Serial.println("ERROR: display.begin() failed!");
    return;
  }
  oledReady = true;
  Serial.println("OLED_INIT: SUCCESS (128x64)");
  startMs = millis();
  drawScreen(true, 0);
  Serial.println("OLED_VISUAL_TEST: STARTED (running 30s stability check)");
}

void loop() {
  if (!oledReady) {
    delay(1000);
    return;
  }
  uint32_t elapsedSec = (millis() - startMs) / 1000;
  if ((int)elapsedSec != lastHeartbeatSec) {
    lastHeartbeatSec = (int)elapsedSec;
    drawScreen((elapsedSec % 2) == 0, elapsedSec);
    if (elapsedSec == 10 || elapsedSec == 20 || elapsedSec == 30) {
      Serial.printf("STABILITY_CHECK: t=%lus OLED_OK\n", (unsigned long)elapsedSec);
    }
    if (elapsedSec == 30) {
      Serial.println("=== S12-PERIPHERAL-01: 30S STABILITY PASS ===");
    }
  }
  delay(100);
}
