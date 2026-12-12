# S12 — Integrated Firmware Dependencies & Library Documentation

**Project:** `ESP_32s3_TINY_MLFM`  
**Board FQBN:** `esp32:esp32:esp32s3:PSRAM=opi,FlashSize=8M,USBMode=hwcdc,CDCOnBoot=cdc`  
**Arduino Core:** `esp32:esp32 3.3.12` | **Port:** `COM8`

## Verified Libraries & Versions

| Component | Library / Header | Installed Version | Purpose |
| --- | --- | --- | --- |
| TFLM Runtime | `Chirale_TensorFLowLite` (`#include <Chirale_TensorFlowLite.h>`) | `2.0.0` | INT8 model interpreter (`arena_used = 72,092 / 131,072 B`) |
| S7 MicroFrontend | Bundled in `Chirale_TensorFLowLite` (`frontend.h`, `frontend_util.h`) | `2.0.0` | Exact `16 kHz`, `30/20 ms`, `40 ch`, `125–7500 Hz`, PCAN, Log |
| SSD1306 OLED | `Adafruit SSD1306` | `2.5.17` | `128×64` I2C display (`0x3C`, `SDA=8`, `SCL=9`) |
| Graphics Core | `Adafruit GFX Library` | `1.13.0` | Text and UI primitives |
| I2C / Bus | `Adafruit BusIO` + ESP32 `Wire` | `1.17.4` / `3.3.12` | `100 kHz` I2C bus |
| I2S Audio | ESP-IDF `driver/i2s_std.h` | `3.3.12` | `I2S_NUM_0` RX (INMP441) + `I2S_NUM_1` TX (MAX98357A) |

*Note: `Adafruit TensorFlow Lite 1.2.5` is also present in the Arduino libraries folder; `#include <Chirale_TensorFlowLite.h>` is placed before all TFLM sub-headers so `arduino-cli` explicitly resolves `Chirale_TensorFLowLite 2.0.0`.*
