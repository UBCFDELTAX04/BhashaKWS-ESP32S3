# Wiring Guide

Connect all modules to a common **GND** rail before powering on the ESP32-S3 via USB.

1. **INMP441 Microphone**
   - `VDD` → `3.3V` (**never 5V**)
   - `GND` → `GND`
   - `L/R` → `GND` (selects LEFT slot)
   - `SCK` → `GPIO 4`
   - `WS` → `GPIO 5`
   - `SD` → `GPIO 6`

2. **MAX98357A Amplifier + 8 Ω Speaker**
   - `VIN` → `5V`
   - `GND` → `GND`
   - `BCLK` → `GPIO 15`
   - `LRC` → `GPIO 16`
   - `DIN` → `GPIO 17`
   - Speaker terminals → `8 Ω` speaker (keep speaker physically separated from INMP441 to reduce acoustic feedback).

3. **SSD1306 OLED (`128×64`, I2C)**
   - `VCC` → `3.3V`
   - `GND` → `GND`
   - `SDA` → `GPIO 8`
   - `SCL` → `GPIO 9`

4. **Push Buttons (3× momentary tactile switches)**
   - Connect one side of each button to `GPIO 10`, `GPIO 11`, `GPIO 12` respectively.
   - Connect the other side of each button to `GND` (internal `INPUT_PULLUP` resistors are enabled in firmware).

## Pre-Power Checks
- Verify INMP441 `VDD` is **3.3V**, not 5V.
- Verify no shorts between `3.3V`, `5V`, and `GND`.
- Verify all `GND` pins are tied together.
- Run diagnostic sketches in `../firmware/diagnostics/` individually (`oled_diagnostic`, `inmp441_diagnostic`, `max98357a_diagnostic`, `button_diagnostic`) if bringing up new hardware for the first time.
