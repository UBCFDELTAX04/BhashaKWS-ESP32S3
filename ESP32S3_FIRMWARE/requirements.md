# Firmware Toolchain & Library Requirements

Verified from `testing/dependencies_and_libraries.md` (Arduino IDE / `arduino-cli` project — **not** PlatformIO or standalone ESP-IDF).

## Board & Core
- **Board:** ESP32-S3-WROOM-1U N8R8 (8 MB Flash, 8 MB Octal PSRAM)
- **Arduino Core:** `esp32:esp32` version **`3.3.12`**
- **FQBN:** `esp32:esp32:esp32s3:PSRAM=opi,FlashSize=8M,USBMode=hwcdc,CDCOnBoot=cdc`
- **Serial Baud Rate:** `115200`
- **Official Core Repo:** https://github.com/espressif/arduino-esp32

## Required Libraries (Verified Versions)

| Library | Verified Version | Purpose | Official Source / Note |
| --- | --- | --- | --- |
| `Chirale_TensorFLowLite` | `2.0.0` | TFLite Micro runtime + bundled S7 MicroFrontend (`frontend.h`, `frontend_util.h`) | Arduino Library Manager / https://github.com/spaziochirale/Chirale_TensorFlowLite |
| `Adafruit SSD1306` | `2.5.17` | `128×64` I2C OLED driver (`0x3C`) | https://github.com/adafruit/Adafruit_SSD1306 |
| `Adafruit GFX Library` | `1.13.0` | Graphics primitives & text | https://github.com/adafruit/Adafruit-GFX-Library |
| `Adafruit BusIO` | `1.17.4` | I2C bus abstraction (dependency of Adafruit SSD1306/GFX) | https://github.com/adafruit/Adafruit_BusIO |
| `Wire` / `driver/i2s_std.h` | `3.3.12` | Built into `esp32:esp32` core | Bundled with Arduino core |

> **Library Conflict Note:** If `Adafruit TensorFlow Lite` is also installed, keep `#include <Chirale_TensorFlowLite.h>` **before** all `<tensorflow/lite/...>` headers (already done in the firmware sketches) so `arduino-cli` / Arduino IDE resolves `Chirale_TensorFLowLite 2.0.0`.
