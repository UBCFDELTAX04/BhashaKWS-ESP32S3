# S12A — Hardware Inventory

**Date:** 2026-12-06  
**Status:** **MCU BOARD VERIFIED (`COM8`, ESP32-S3 N8R8) / PERIPHERAL WIRING PENDING**

---

## 1. Host USB & Serial Port Inspection (Observed)

- **`Get-CimInstance Win32_SerialPort` / `arduino-cli board list` / `esptool v5.3.1`:**
  - **`COM8`**: `USB Serial Device (COM8)` (`USB\VID_303A&PID_1001`, `USB-Serial/JTAG`) — **ESP32-S3 (QFN56) rev v0.2**, `8 MB` Quad Flash (`3.3V`), **`8 MB` Embedded PSRAM**, `240 MHz`, `40 MHz` crystal, MAC `a4:cb:8f:e2:b8:84`.
  - `COM4` / `COM5`: Standard Serial over Bluetooth link.
- **Host Embedded Tooling Observed (Read-Only):**
  - `arduino-cli`: `C:\ArduinoCLI\arduino-cli.exe`
  - Installed ESP32 Arduino core: `esp32:esp32` **`3.3.12`** (plus `arduino:esp32` `2.0.18-arduino.5`)
  - `C:\Espressif`: Present (`True`)

---

## 2. Target Hardware Components (Expected vs. Verified)

| Component | Expected (Project Brief) | Current Verification Status | Missing / Unverified Details |
| --- | --- | --- | --- |
| **MCU Board** | ESP32-S3 N8R8 | **VERIFIED (`COM8`)** | `ESP32-S3 (QFN56) rev v0.2`, `8 MB` Quad Flash, `8 MB` Embedded PSRAM, `USB-Serial/JTAG` (`VID_303A&PID_1001`) |
| **Microphone** | INMP441 I2S MEMS | **Unverified** | `SCK`/`BCLK`, `WS`/`LRCK`, `SD`/`DOUT` GPIOs, `L/R` tie (GND=left / 3.3V=right), `VDD` (`3.3V` only) |
| **Amplifier + Speaker** | MAX98357A + 8-ohm speaker | **Unverified** | `BCLK`, `LRC`, `DIN` GPIOs, `SD`/`GAIN` wiring, `VIN` (`3.3V` vs `5V`) |
| **Display** | OLED display | **Unverified** | Controller (`SSD1306` vs `SH1106` vs other), bus (`I2C` vs `SPI`), I2C address (`0x3C` vs `0x3D`), `SDA`/`SCL` GPIOs, `VCC` (`3.3V` vs `5V`) |
| **Push Buttons** | Physical buttons | **Unverified** | Count, GPIO numbers, active-low/active-high, internal `INPUT_PULLUP` vs external resistor |
