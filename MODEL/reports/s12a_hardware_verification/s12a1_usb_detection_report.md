# S12A.1 — ESP32-S3 USB Detection & Board Verification Report

**Date:** 2026-12-06  
**Result:** **PASS — Physical ESP32-S3 N8R8 Detected & Verified on `COM8` (Read-Only)**

---

## 1. USB & Serial Port Detection

- **COM Port:** **`COM8`** (`USB Serial Device (COM8)`)
- **USB VID / PID:** `VID_303A` / `PID_1001` (Espressif native USB)
- **USB Interface Type:** `USB-Serial/JTAG` (`USB Composite Device` + `USB JTAG/serial debug unit`)
- **`arduino-cli board list`:** `COM8 | serial | Serial Port (USB) | ESP32 Family Device | esp32:esp32:esp32_family | esp32:esp32`
- **Installed Arduino Core:** `esp32:esp32` **`3.3.12`**

---

## 2. Read-Only Chip, Flash & PSRAM Verification (`esptool v5.3.1 --port COM8 flash-id`)

- **Chip Type:** `ESP32-S3 (QFN56) (revision v0.2)`
- **Clock / Crystal:** `240 MHz` Dual Core + LP Core, `40 MHz` crystal
- **Embedded PSRAM:** **`8 MB` (`Embedded PSRAM 8MB (AP_3v3)`)**
- **SPI Flash:** **`8 MB`** (`Manufacturer: 20`, `Device: 4017`, `quad (4 data lines)`, `3.3V`)
- **MAC Address:** `a4:cb:8f:e2:b8:84`
- **Hardware Identity Confirmed:** **ESP32-S3 N8R8** (8 MB Quad Flash + 8 MB PSRAM)

---

## 3. Unresolved Hardware Questions (Peripherals)

No peripheral GPIO pins were assigned or assumed. The following remain **UNVERIFIED** until user wiring confirmation (needed for S12C/S12E, not blocking S12B bare-board TFLM model loading):
1. INMP441 I2S microphone GPIOs (`SCK`/`BCLK`, `WS`/`LRCK`, `SD`/`DOUT`, `L/R`).
2. MAX98357A amplifier GPIOs (`BCLK`, `LRC`, `DIN`, `SD`/`GAIN`, `VIN` 3.3V/5V).
3. OLED controller (`SSD1306`/`SH1106`), bus (`I2C`/`SPI`), address (`0x3C`/`0x3D`), and GPIOs.
4. Push-button GPIOs and pull configuration.
