#include <Arduino.h>

constexpr int kBtnPins[3] = {10, 11, 12};
constexpr const char* kBtnNames[3] = {"BTN1_GPIO10", "BTN2_GPIO11", "BTN3_GPIO12"};
constexpr unsigned long kDebounceMs = 40;  // 30-50 ms stable-state interval

struct ButtonState {
  int pin;
  const char* name;
  int lastRaw;
  int stableState;
  unsigned long lastChangeMs;
  unsigned long pressStartMs;
  uint32_t pressCount;
  uint32_t releaseCount;
  uint32_t rawGlitches;
};

ButtonState buttons[3];
bool wiringCompatible = true;
unsigned long lastHeartbeatMs = 0;

void printAllStates(const char* prefix) {
  Serial.printf("%s | GPIO10=%s(%d) GPIO11=%s(%d) GPIO12=%s(%d)\n",
                prefix,
                buttons[0].stableState == LOW ? "PRESSED" : "IDLE", buttons[0].stableState,
                buttons[1].stableState == LOW ? "PRESSED" : "IDLE", buttons[1].stableState,
                buttons[2].stableState == LOW ? "PRESSED" : "IDLE", buttons[2].stableState);
}

void checkElectricalWiring() {
  Serial.println("=== ELECTRICAL WIRING CHECK ===");
  for (int i = 0; i < 3; ++i) {
    pinMode(kBtnPins[i], INPUT_PULLDOWN);
    delay(10);
    int pdHigh = 0;
    for (int s = 0; s < 20; ++s) {
      if (digitalRead(kBtnPins[i]) == HIGH) pdHigh++;
      delay(1);
    }

    pinMode(kBtnPins[i], INPUT_PULLUP);
    delay(10);
    int puHigh = 0;
    for (int s = 0; s < 50; ++s) {
      if (digitalRead(kBtnPins[i]) == HIGH) puHigh++;
      delay(1);
    }

    bool ok = (puHigh == 50) && (pdHigh == 0);
    if (!ok) wiringCompatible = false;
    Serial.printf("WIRING_CHECK %s: INPUT_PULLDOWN_HIGH=%d/20 INPUT_PULLUP_HIGH=%d/50 -> %s\n",
                  kBtnNames[i], pdHigh, puHigh, ok ? "ACTIVE_LOW_OK" : "CHECK_WIRING");
  }
}

void setup() {
  Serial.begin(115200);
  delay(2000);

  Serial.println("==========================================");
  Serial.println("S12-PERIPHERAL-04: THREE-BUTTON DIAGNOSTIC");
  Serial.printf("Pins: GPIO10, GPIO11, GPIO12 | Debounce: %lu ms | Mode: INPUT_PULLUP (active-low)\n",
                kDebounceMs);

  checkElectricalWiring();

  unsigned long now = millis();
  for (int i = 0; i < 3; ++i) {
    pinMode(kBtnPins[i], INPUT_PULLUP);
    int initVal = digitalRead(kBtnPins[i]);
    buttons[i] = {kBtnPins[i], kBtnNames[i], initVal, initVal, now, 0, 0, 0, 0};
  }

  printAllStates("INIT_STATE");
  if (!wiringCompatible) {
    Serial.println("WARNING: Electrical check did not match clean unpressed active-low wiring!");
  } else {
    Serial.println("BUTTON_DIAG_READY");
  }
  lastHeartbeatMs = millis();
}

void loop() {
  unsigned long now = millis();

  for (int i = 0; i < 3; ++i) {
    int raw = digitalRead(buttons[i].pin);
    if (raw != buttons[i].lastRaw) {
      buttons[i].lastRaw = raw;
      buttons[i].lastChangeMs = now;
      if (raw == buttons[i].stableState) {
        // Bounced back before reaching kDebounceMs
        buttons[i].rawGlitches++;
      }
    }

    if ((now - buttons[i].lastChangeMs) >= kDebounceMs && raw != buttons[i].stableState) {
      buttons[i].stableState = raw;
      if (raw == LOW) {
        buttons[i].pressCount++;
        buttons[i].pressStartMs = now;
        Serial.printf("EVENT %s PRESS (count=%lu) | t=%lu ms | ",
                      buttons[i].name, (unsigned long)buttons[i].pressCount, now);
      } else {
        buttons[i].releaseCount++;
        unsigned long held = now - buttons[i].pressStartMs;
        Serial.printf("EVENT %s RELEASE (count=%lu, held=%lu ms) | t=%lu ms | ",
                      buttons[i].name, (unsigned long)buttons[i].releaseCount, held, now);
      }
      // Print simultaneous state snapshot
      int pressedCount = 0;
      for (int j = 0; j < 3; ++j) {
        if (buttons[j].stableState == LOW) pressedCount++;
      }
      Serial.printf("mask=[G10:%d G11:%d G12:%d] sim=%d\n",
                    buttons[0].stableState == LOW ? 1 : 0,
                    buttons[1].stableState == LOW ? 1 : 0,
                    buttons[2].stableState == LOW ? 1 : 0,
                    pressedCount);
    }
  }

  if (now - lastHeartbeatMs >= 5000) {
    lastHeartbeatMs = now;
    Serial.printf("STATUS t=%lu ms | G10(p=%lu,r=%lu,g=%lu,s=%d) G11(p=%lu,r=%lu,g=%lu,s=%d) G12(p=%lu,r=%lu,g=%lu,s=%d)\n",
                  now,
                  (unsigned long)buttons[0].pressCount, (unsigned long)buttons[0].releaseCount, (unsigned long)buttons[0].rawGlitches, buttons[0].stableState,
                  (unsigned long)buttons[1].pressCount, (unsigned long)buttons[1].releaseCount, (unsigned long)buttons[1].rawGlitches, buttons[1].stableState,
                  (unsigned long)buttons[2].pressCount, (unsigned long)buttons[2].releaseCount, (unsigned long)buttons[2].rawGlitches, buttons[2].stableState);
  }

  delay(2);
}
