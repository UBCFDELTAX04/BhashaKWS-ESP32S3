# S12A — Pin Mapping & Electrical Constraints

**Status:** **ALL PINS UNVERIFIED** — No GPIO mapping is assumed. Please fill in or confirm your actual physical wiring below before S12B/S12C.

---

## 1. INMP441 I2S MEMS Microphone (3.3V Logic & Supply ONLY)

| Signal | ESP32-S3 GPIO | Notes / Constraints |
| --- | --- | --- |
| `VDD` | `3.3V` | **Do NOT connect to 5V** (INMP441 max `3.6V`) |
| `GND` | `GND` | Common ground |
| `SCK` (BCLK) | *UNVERIFIED* | I2S bit clock (`16 kHz × 32/64`) |
| `WS` (LRCK) | *UNVERIFIED* | I2S word select (`16 kHz`) |
| `SD` (DOUT) | *UNVERIFIED* | I2S data into ESP32-S3 |
| `L/R` | *UNVERIFIED* | `GND` = Left channel, `3.3V` = Right channel |

---

## 2. MAX98357A I2S Amplifier + 8-Ohm Speaker

| Signal | ESP32-S3 GPIO | Notes / Constraints |
| --- | --- | --- |
| `VIN` | *UNVERIFIED* (`3.3V` or `5V`) | Supports `2.7V–5.5V`; `5V` gives higher output power |
| `GND` | `GND` | Common ground |
| `BCLK` | *UNVERIFIED* | I2S bit clock |
| `LRC` | *UNVERIFIED* | I2S word select |
| `DIN` | *UNVERIFIED* | I2S data out from ESP32-S3 |
| `SD` / `GAIN` | *UNVERIFIED* | Optional shutdown/gain strap |

---

## 3. OLED Display

| Parameter / Signal | Value / GPIO | Notes / Constraints |
| --- | --- | --- |
| **Controller** | *UNVERIFIED* (`SSD1306` / `SH1106`) | Verify module IC |
| **Interface** | *UNVERIFIED* (`I2C` / `SPI`) | — |
| **I2C Address** | *UNVERIFIED* (`0x3C` / `0x3D`) | Scan via `Wire` once connected |
| `SDA` / `SCL` (if I2C) | *UNVERIFIED* / *UNVERIFIED* | `3.3V` pull-ups |
| `VCC` | *UNVERIFIED* (`3.3V` / `5V`) | Check onboard regulator |

---

## 4. Physical Push Buttons

| Button | ESP32-S3 GPIO | Pull Configuration | Active State |
| --- | --- | --- | --- |
| Button 1 | *UNVERIFIED* | *UNVERIFIED* | *UNVERIFIED* |
| Button 2 (if any) | *UNVERIFIED* | *UNVERIFIED* | *UNVERIFIED* |
