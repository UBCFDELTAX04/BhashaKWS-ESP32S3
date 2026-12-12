# Hardware Pin Configuration (Verified from Integrated Firmware)

Extracted directly from `firmware/integrated/s12_peripheral_06_spk_fix/s12_peripheral_06_spk_fix.ino` and confirmed against `testing/integrated_hardware_test_report.md` (zero GPIO conflicts).

## INMP441 I2S MEMS Microphone (`I2S_NUM_0` RX)
> **Warning:** Power INMP441 with **3.3V only**. Connecting 5V can permanently damage the microphone.

| Signal | ESP32-S3 GPIO | Config |
| --- | --- | --- |
| `VDD` | `3.3V` | 3.3V supply only |
| `GND` | `GND` | Common ground |
| `SCK` (BCLK) | `GPIO 4` | `kMicBclk = GPIO_NUM_4` |
| `WS` (LRCK) | `GPIO 5` | `kMicWs = GPIO_NUM_5` |
| `SD` (DOUT) | `GPIO 6` | `kMicDin = GPIO_NUM_6` |
| `L/R` | `GND` | Left channel (`I2S_STD_SLOT_LEFT`) |

## MAX98357A I2S Amplifier + 8 Ω Speaker (`I2S_NUM_1` TX)

| Signal | ESP32-S3 GPIO | Config |
| --- | --- | --- |
| `VIN` | `5V` | 5V supply (higher speaker output; `2.7–5.5V` rated) |
| `GND` | `GND` | Common ground |
| `BCLK` | `GPIO 15` | `kAmpBclk = GPIO_NUM_15` |
| `LRC` | `GPIO 16` | `kAmpLrc = GPIO_NUM_16` |
| `DIN` | `GPIO 17` | `kAmpDin = GPIO_NUM_17` |

## SSD1306 OLED Display (`128×64`, I2C `0x3C`)

| Signal | ESP32-S3 GPIO | Config |
| --- | --- | --- |
| `VCC` | `3.3V` | 3.3V (verify module regulator) |
| `GND` | `GND` | Common ground |
| `SDA` | `GPIO 8` | `kOledSda = 8` (`100 kHz` I2C) |
| `SCL` | `GPIO 9` | `kOledScl = 9` |

## Push Buttons (`INPUT_PULLUP`, Active LOW, `40 ms` debounce)

| Button | ESP32-S3 GPIO | Function |
| --- | --- | --- |
| Button 1 | `GPIO 10` | Cycle volume (`MUTE` / `LOW` / `MED`) |
| Button 2 | `GPIO 11` | Toggle mode (`CONT` / `TRIG`) |
| Button 3 | `GPIO 12` | Toggle OLED display ON/OFF |
