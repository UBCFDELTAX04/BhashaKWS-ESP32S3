# S12A — Verification Report

**Date:** 2026-12-06  
**Result:** **INCOMPLETE / AWAITING PHYSICAL BOARD CONNECTION & WIRING DETAILS**

---

## 1. Observed Host Checks

- `arduino-cli board list` returned only `COM4` and `COM5` (`Standard Serial over Bluetooth link`).
- `Get-PnpDevice` found no Espressif (`VID_303A`), `CP210x`, `CH340`, or `CH343` USB device.
- `arduino-cli core list` confirmed `esp32:esp32` **`3.3.12`** is already installed on the host.

---

## 2. Gaps Blocking S12A Completion

1. **ESP32-S3 board not connected over USB:** Cannot query chip ID, Flash size (`8 MB`), PSRAM (`8 MB OPI`), or COM port.
2. **Pin map & peripheral specs unverified:** INMP441 I2S pins (`BCLK`, `WS`, `SD`, `L/R`), MAX98357A pins + `VIN`, OLED controller/bus/address/pins, and button GPIOs are not yet known.

---

## 3. Actions Needed From User Before S12B

1. Connect the ESP32-S3 N8R8 board via USB (specify if using the `USB`/`OTG` port or `UART` port) so we can detect the COM port and verify Flash/PSRAM (`esptool` / `arduino-cli`).
2. Provide your confirmed GPIO pin mapping for the INMP441, MAX98357A, OLED (controller + I2C/SPI pins), and push buttons (or confirm if you only want S12B TFLM model-loading on the bare ESP32-S3 board first without peripherals wired yet).
